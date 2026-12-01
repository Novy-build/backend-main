from __future__ import annotations

import os
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
import pytest_asyncio
from app.infrastructure.config import Settings
from app.infrastructure.database import create_engine, create_session_factory
from app.infrastructure.persistence.models import ProfileModel
from app.infrastructure.persistence.profile_repository import SqlAlchemyProfileRepository
from pydantic import SecretStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not TEST_DATABASE_URL,
        reason="Set TEST_DATABASE_URL to run PostgreSQL integration tests.",
    ),
]


@pytest_asyncio.fixture
async def postgres_engine() -> AsyncIterator[AsyncEngine]:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=TEST_DATABASE_URL or "",
        supabase_url="https://test.supabase.co",
        supabase_api_key=SecretStr("test-api-key"),
        cors_origins=["http://localhost:5173"],
        cookie_secure=False,
    )
    engine = create_engine(settings)
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync_connection: ProfileModel.__table__.drop(sync_connection, checkfirst=True)
        )
        await connection.run_sync(
            lambda sync_connection: ProfileModel.__table__.create(sync_connection)
        )
    yield engine
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync_connection: ProfileModel.__table__.drop(sync_connection, checkfirst=True)
        )
    await engine.dispose()


@pytest.fixture
def postgres_session_factory(
    postgres_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(postgres_engine)


async def test_upsert_creates_and_updates_profile(
    postgres_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id = uuid4()
    async with postgres_session_factory() as session:
        repository = SqlAlchemyProfileRepository(session)
        created = await repository.upsert(
            user_id=user_id,
            display_name="Builder",
            email="builder@example.com",
        )
        assert created.user_id == user_id
        assert created.display_name == "Builder"

        updated = await repository.upsert(
            user_id=user_id,
            display_name="Renamed Builder",
            email="renamed@example.com",
        )
        assert updated.display_name == "Renamed Builder"
        assert updated.email == "renamed@example.com"
        assert updated.created_at == created.created_at

        found = await repository.get_by_user_id(user_id)
        assert found is not None
        assert found.display_name == "Renamed Builder"
        assert (await repository.get_by_email("renamed@example.com")) is not None


async def test_email_is_unique_across_users(
    postgres_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with postgres_session_factory() as session:
        repository = SqlAlchemyProfileRepository(session)
        await repository.upsert(
            user_id=uuid4(),
            display_name="First",
            email="shared@example.com",
        )
        with pytest.raises(IntegrityError):
            await repository.upsert(
                user_id=uuid4(),
                display_name="Second",
                email="shared@example.com",
            )
        await session.rollback()
