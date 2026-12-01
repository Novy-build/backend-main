"""Measure Novy API latency against the configured database.

The numbers that matter are the database round trips: a request that reads a
remote database pays one round trip per statement, and a transactional read
pays three (BEGIN, the statement, and ROLLBACK).

Run with the real database configured:

    python scripts/benchmark_api_latency.py

It signs in as a benchmark user, exercises the read paths the editor uses,
and prints the round trip count and wall clock time for each one.
"""

from __future__ import annotations

import asyncio
import statistics
import sys
import time
import uuid
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

import httpx  # noqa: E402
from app.factory import create_app  # noqa: E402
from app.infrastructure.config import get_settings  # noqa: E402
from app.infrastructure.database import create_engine, create_session_factory  # noqa: E402
from app.infrastructure.persistence.models import ProfileModel  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402
from sqlalchemy import delete, event  # noqa: E402

BENCHMARK_PASSWORD = "LatencyBenchmark1"  # noqa: S105 - a throwaway local password

READ_PATHS = [
    ("session", "/api/v1/auth/session"),
    ("project list", "/api/v1/projects"),
    ("project document", "/api/v1/projects/{project_id}"),
    ("app data snapshot", "/api/v1/projects/{project_id}/app-data"),
    ("app data databases", "/api/v1/projects/{project_id}/databases"),
    ("app data collections", "/api/v1/projects/{project_id}/collections"),
]


def _install_counter(engine: object) -> list[int]:
    """Count the statements the engine sends."""
    counter = [0]

    @event.listens_for(engine.sync_engine, "before_cursor_execute")  # type: ignore[attr-defined]
    def _count(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        counter[0] += 1

    return counter


async def main() -> int:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    counter = _install_counter(engine)

    from tests.fakes import FakeAuthProvider

    provider = FakeAuthProvider()
    app = create_app(
        settings=settings,
        auth_provider=provider,
        engine=engine,
        session_factory=session_factory,
    )

    transport = httpx.ASGITransport(app=app)
    async with (
        LifespanManager(app, startup_timeout=60),
        httpx.AsyncClient(
            transport=transport,
            base_url="http://benchmark",
            follow_redirects=False,
        ) as client,
    ):
        # A fresh identity per run keeps the benchmark from colliding with
        # an earlier run's profile row.
        benchmark_email = f"latency-benchmark-{uuid.uuid4().hex[:12]}@example.com"
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": benchmark_email,
                "password": BENCHMARK_PASSWORD,
                "displayName": "Latency Benchmark",
            },
        )
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": benchmark_email, "password": BENCHMARK_PASSWORD},
        )
        if response.status_code != 200:
            print(f"Could not sign in: {response.status_code} {response.text}")
            return 1

        csrf = client.cookies.get("novy_csrf")
        headers = {"X-CSRF-Token": csrf} if csrf else {}
        created = await client.post(
            "/api/v1/projects",
            headers=headers,
            json={
                "name": "Latency benchmark",
                "template": {
                    "id": "template_blank",
                    "name": "Blank canvas",
                    "description": "A blank canvas for latency measurements.",
                    "screens": [],
                },
            },
        )
        if created.status_code != 201:
            print(f"Could not create a project: {created.status_code} {created.text}")
            return 1
        project_id = created.json()["id"]

        print(f"database: {settings.database_url.split('@')[-1]}")
        print(f"project:  {project_id}\n")
        print(f"{'path':<24} {'statements':>10} {'median ms':>10} {'min ms':>8}")

        try:
            for label, template in READ_PATHS:
                path = template.format(project_id=project_id)
                samples: list[float] = []
                statements = 0
                for _ in range(3):
                    counter[0] = 0
                    start = time.perf_counter()
                    result = await client.get(path)
                    elapsed = (time.perf_counter() - start) * 1000
                    if result.status_code >= 400:
                        print(f"{label:<24} -> {result.status_code} {result.text[:120]}")
                        break
                    samples.append(elapsed)
                    statements = counter[0]
                if not samples:
                    continue
                print(
                    f"{label:<24} {statements:>10} "
                    f"{statistics.median(samples):>10.0f} {min(samples):>8.0f}"
                )
        finally:
            await client.delete(f"/api/v1/projects/{project_id}", headers=headers)
            async with session_factory() as cleanup_session:
                await cleanup_session.execute(
                    delete(ProfileModel).where(ProfileModel.email == benchmark_email)
                )
                await cleanup_session.commit()

    await engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
