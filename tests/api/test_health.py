from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest_asyncio
from app.factory import create_app
from app.infrastructure.auth.unavailable import UnavailableAuthProvider
from app.infrastructure.config import Settings
from asgi_lifespan import LifespanManager
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker


async def test_liveness(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["checks"]["application"] == "up"


async def test_readiness_with_database_and_auth(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "up", "auth": "configured"},
    }


@pytest_asyncio.fixture
async def unconfigured_client(
    test_settings: Settings,
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        settings=test_settings,
        auth_provider=UnavailableAuthProvider(),
        engine=engine,
        session_factory=session_factory,
    )
    async with (
        LifespanManager(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        yield client


async def test_readiness_reports_unconfigured_auth(
    unconfigured_client: httpx.AsyncClient,
) -> None:
    response = await unconfigured_client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"]["auth"] == "not_configured"


async def test_auth_endpoints_fail_closed_when_supabase_is_not_configured(
    unconfigured_client: httpx.AsyncClient,
) -> None:
    response = await unconfigured_client.post(
        "/api/v1/auth/login",
        json={"email": "builder@example.com", "password": "Password1"},
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "auth_not_configured"
