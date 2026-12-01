"""SQLAlchemy profile repository.

The repository owns its own short-lived sessions so it can be shared by every
request. Reads run in autocommit, which costs one round trip to the database
instead of three; writes keep a transaction so a multi-statement update stays
atomic.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.entities.profile import Profile, ProfileStatus
from app.infrastructure.persistence.models import ProfileModel


class SqlAlchemyProfileRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def _read_session(self) -> AsyncIterator[AsyncSession]:
        async with self._session_factory() as session:
            await session.connection(execution_options={"isolation_level": "AUTOCOMMIT"})
            yield session

    async def get_by_user_id(self, user_id: UUID) -> Profile | None:
        async with self._read_session() as session:
            model = await session.get(ProfileModel, user_id)
            return self._to_entity(model) if model else None

    async def upsert(
        self,
        *,
        user_id: UUID,
        display_name: str,
        email: str,
    ) -> Profile:
        async with self._session_factory() as session:
            dialect = session.bind.dialect.name if session.bind else ""
            model: ProfileModel | None
            values = {
                "user_id": user_id,
                "display_name": display_name,
                "email": email,
                "status": ProfileStatus.ACTIVE.value,
            }
            update_values = {
                "display_name": display_name,
                "email": email,
                "updated_at": func.now(),
            }

            if dialect == "postgresql":
                statement = (
                    postgres_insert(ProfileModel)
                    .values(**values)
                    .on_conflict_do_update(
                        index_elements=[ProfileModel.user_id],
                        set_=update_values,
                    )
                    .returning(ProfileModel)
                )
                model = (await session.execute(statement)).scalar_one()
            elif dialect == "sqlite":
                statement = (
                    sqlite_insert(ProfileModel)
                    .values(**values)
                    .on_conflict_do_update(
                        index_elements=[ProfileModel.user_id],
                        set_=update_values,
                    )
                    .returning(ProfileModel)
                )
                model = (await session.execute(statement)).scalar_one()
            else:  # pragma: no cover - defensive for uncommon test databases
                model = await session.get(ProfileModel, user_id)
                if model is None:
                    model = ProfileModel(**values)
                    session.add(model)
                else:
                    model.display_name = display_name
                    model.email = email
                    model.updated_at = datetime.now(UTC)

            assert model is not None
            await session.commit()
            return self._to_entity(model)

    async def update_display_name(self, user_id: UUID, display_name: str) -> Profile | None:
        async with self._session_factory() as session:
            model = await session.get(ProfileModel, user_id)
            if model is None:
                return None
            model.display_name = display_name
            model.updated_at = datetime.now(UTC)
            await session.commit()
            return self._to_entity(model)

    async def get_by_email(self, email: str) -> Profile | None:
        async with self._read_session() as session:
            statement = select(ProfileModel).where(ProfileModel.email == email.strip().lower())
            model = (await session.execute(statement)).scalar_one_or_none()
            return self._to_entity(model) if model else None

    @staticmethod
    def _to_entity(model: ProfileModel) -> Profile:
        return Profile(
            user_id=model.user_id,
            display_name=model.display_name,
            email=model.email,
            status=ProfileStatus(model.status),
            created_at=_as_utc(model.created_at),
            updated_at=_as_utc(model.updated_at),
        )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
