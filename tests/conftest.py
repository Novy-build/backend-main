"""Shared test fixtures."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from app.factory import create_app
from app.infrastructure.config import Settings
from app.infrastructure.database import create_engine, create_session_factory
from app.infrastructure.persistence.base import Base
from asgi_lifespan import LifespanManager
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from tests.fakes import FakeAuthProvider


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'novy-test.db'}",
        supabase_url="https://test-project.supabase.co",
        supabase_api_key=SecretStr("test-api-key"),
        cors_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://[::1]:5173",
        ],
        cookie_secure=False,
        rate_limit_enabled=False,
        log_level="WARNING",
        deployment_mode="development",
        public_backend_url="https://api.novy.test",
        runtime_auth_secret=SecretStr("test-runtime-auth-secret-at-least-32-characters"),
        vision_mode="development",
        assistant_design_pipeline_v2=False,
    )


@pytest_asyncio.fixture
async def engine(test_settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(test_settings)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(engine)


@pytest.fixture
def fake_auth_provider() -> FakeAuthProvider:
    return FakeAuthProvider()


@pytest.fixture
def app(
    test_settings: Settings,
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
    fake_auth_provider: FakeAuthProvider,
) -> object:
    return create_app(
        settings=test_settings,
        auth_provider=fake_auth_provider,
        engine=engine,
        session_factory=session_factory,
    )


@pytest_asyncio.fixture
async def client(app: object) -> AsyncIterator[httpx.AsyncClient]:
    async with LifespanManager(app):  # type: ignore[arg-type]
        transport = httpx.ASGITransport(app=app)  # type: ignore[arg-type]
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            follow_redirects=False,
        ) as client:
            yield client


def csrf_headers(client: httpx.AsyncClient) -> dict[str, str]:
    token = client.cookies.get("novy_csrf")
    return {"X-CSRF-Token": token} if token else {}
