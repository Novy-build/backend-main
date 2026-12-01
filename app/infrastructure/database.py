"""Async SQLAlchemy engine and session construction."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.infrastructure.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    """Build the async engine with an explicit, latency-aware pool.

    A pre-ping costs one extra round trip per checkout, which is expensive
    against a remote pooler. Recycling connections before the pooler drops
    them keeps the pool healthy without paying that cost on every request.
    """
    kwargs: dict[str, object] = {"pool_pre_ping": settings.database_pool_pre_ping}
    if settings.database_url.startswith("sqlite"):
        # SQLite pools do not accept sizing arguments, and an in-memory
        # database uses a static pool that rejects them entirely.
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs.update(
            {
                "pool_size": settings.database_pool_size,
                "max_overflow": settings.database_max_overflow,
                "pool_timeout": settings.database_pool_timeout_seconds,
                "pool_recycle": settings.database_pool_recycle_seconds,
            }
        )
    engine = create_async_engine(settings.database_url, **kwargs)
    if settings.database_url.startswith("sqlite"):
        _enable_sqlite_foreign_keys(engine)
    return engine


def _enable_sqlite_foreign_keys(engine: AsyncEngine) -> None:
    """Make SQLite enforce foreign keys like PostgreSQL does.

    SQLite ignores foreign keys unless every connection opts in. Without
    this, the test database accepts rows that the configured PostgreSQL
    database rejects, so ordering defects stay invisible until a live
    environment runs them.
    """

    @event.listens_for(engine.sync_engine, "connect")
    def _set_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


async def warm_pool(engine: AsyncEngine, *, connections: int) -> None:
    """Open pooled connections ahead of the first request.

    Establishing a connection to a remote database can take several seconds.
    Doing it during startup keeps the first user request fast and lets the
    readiness check report a genuinely connected database.
    """
    for _ in range(max(1, connections)):
        async with engine.connect() as connection:
            await connection.execute(text("select 1"))


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def session_scope(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session
