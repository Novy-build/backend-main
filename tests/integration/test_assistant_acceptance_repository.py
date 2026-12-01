from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from app.application.assistant.compiler import CompiledCollection
from app.domain.entities.app_data import DataField, RecordIdentifier
from app.domain.errors import AssistantAcceptanceFailedError
from app.infrastructure.config import Settings
from app.infrastructure.database import create_engine
from app.infrastructure.persistence.assistant_acceptance import (
    SqlAlchemyAssistantAcceptanceRepository,
)
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.models import (
    DataCollectionModel,
    DataRecordModel,
    ProjectDatabaseModel,
    ProjectModel,
)
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
OWNER = UUID("11111111-1111-1111-1111-111111111111")
NOW = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not TEST_DATABASE_URL,
        reason="Set TEST_DATABASE_URL to run PostgreSQL integration tests.",
    ),
]


@pytest_asyncio.fixture
async def postgres_session() -> AsyncIterator[AsyncSession]:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=TEST_DATABASE_URL or "",
        supabase_url="https://test.supabase.co",
        supabase_api_key=SecretStr("test-api-key"),
        cors_origins=["http://localhost:5173"],
        cookie_secure=False,
    )
    engine: AsyncEngine = create_engine(settings)
    schema = f"test_assistant_{uuid4().hex}"
    async with engine.connect() as connection:
        await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        await connection.commit()
        await connection.execute(text(f'SET search_path TO "{schema}"'))
        await connection.run_sync(
            lambda sync_connection: Base.metadata.create_all(
                sync_connection,
                tables=[
                    ProjectModel.__table__,
                    ProjectDatabaseModel.__table__,
                    DataCollectionModel.__table__,
                    DataRecordModel.__table__,
                ],
            )
        )
        await connection.commit()
        session = AsyncSession(bind=connection, expire_on_commit=False, autoflush=False)
        try:
            yield session
        finally:
            await session.close()
            if connection.in_transaction():
                await connection.rollback()
            await connection.execute(text("SET search_path TO public"))
            await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            await connection.commit()
    await engine.dispose()


async def _create_project(session: AsyncSession, project_id: str) -> dict[str, object]:
    document: dict[str, object] = {
        "schemaVersion": 13,
        "id": project_id,
        "name": "Assistant project",
        "projectType": "app",
        "createdAt": NOW.isoformat(),
        "updatedAt": NOW.isoformat(),
        "screens": [],
    }
    session.add(
        ProjectModel(
            id=project_id,
            owner_id=OWNER,
            name="Assistant project",
            project_type="app",
            schema_version=13,
            document=document,
            revision=1,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    await session.commit()
    return document


def _collection(*, collection_id: str, name: str = "Notes") -> CompiledCollection:
    return CompiledCollection(
        id=collection_id,
        key="notes",
        name=name,
        fields=(
            DataField(
                id=f"{collection_id}_title",
                key="title",
                label="Title",
                type="text",
                required=True,
            ),
        ),
        identifier=RecordIdentifier(key="noteId"),
    )


async def test_accept_inserts_database_before_collection(
    postgres_session: AsyncSession,
) -> None:
    project_id = "project_assistant_success"
    document = await _create_project(postgres_session, project_id)

    accepted = await SqlAlchemyAssistantAcceptanceRepository(postgres_session).accept(
        project_id=project_id,
        owner_id=OWNER,
        expected_revision=1,
        document={**document, "screens": [{"id": "screen_generated"}]},
        collections=(_collection(collection_id="collection_assistant_success"),),
    )

    database = (
        await postgres_session.execute(
            select(ProjectDatabaseModel).where(ProjectDatabaseModel.project_id == project_id)
        )
    ).scalar_one()
    collection = (
        await postgres_session.execute(
            select(DataCollectionModel).where(DataCollectionModel.project_id == project_id)
        )
    ).scalar_one()
    assert collection.database_id == database.id
    assert accepted.revision == 2
    assert accepted.document["screens"] == [{"id": "screen_generated"}]


async def test_accept_rolls_back_database_and_project_when_collection_fails(
    postgres_session: AsyncSession,
) -> None:
    project_id = "project_assistant_rollback"
    document = await _create_project(postgres_session, project_id)
    repository = SqlAlchemyAssistantAcceptanceRepository(postgres_session)

    with pytest.raises(AssistantAcceptanceFailedError):
        await repository.accept(
            project_id=project_id,
            owner_id=OWNER,
            expected_revision=1,
            document={**document, "screens": [{"id": "must_not_persist"}]},
            collections=(
                _collection(
                    collection_id="collection_assistant_rollback",
                    name="x" * 201,
                ),
            ),
        )

    database_ids = (
        (
            await postgres_session.execute(
                select(ProjectDatabaseModel.id).where(ProjectDatabaseModel.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )
    collection_ids = (
        (
            await postgres_session.execute(
                select(DataCollectionModel.id).where(DataCollectionModel.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )
    project = (
        await postgres_session.execute(select(ProjectModel).where(ProjectModel.id == project_id))
    ).scalar_one()
    assert database_ids == []
    assert collection_ids == []
    assert project.revision == 1
    assert project.document == document


async def test_accept_provisions_seed_records_in_one_transaction(
    postgres_session: AsyncSession,
) -> None:
    project_id = "project_assistant_seed"
    document = await _create_project(postgres_session, project_id)
    collection = _collection(collection_id="collection_assistant_seed")

    accepted = await SqlAlchemyAssistantAcceptanceRepository(postgres_session).accept(
        project_id=project_id,
        owner_id=OWNER,
        expected_revision=1,
        document={**document, "screens": [{"id": "screen_generated"}]},
        collections=(collection,),
        seed_records={"notes": ({"title": "Plan the week"},)},
    )

    record = (
        await postgres_session.execute(
            select(DataRecordModel).where(DataRecordModel.project_id == project_id)
        )
    ).scalar_one()
    assert record.collection_id == collection.id
    assert record.values == {"title": "Plan the week"}
    assert record.id.startswith("assistant_record_")
    assert accepted.revision == 2


async def test_seed_type_mismatch_rolls_back_everything(
    postgres_session: AsyncSession,
) -> None:
    project_id = "project_assistant_seed_rollback"
    document = await _create_project(postgres_session, project_id)
    collection = _collection(collection_id="collection_assistant_seed_rollback")

    with pytest.raises(AssistantAcceptanceFailedError):
        await SqlAlchemyAssistantAcceptanceRepository(postgres_session).accept(
            project_id=project_id,
            owner_id=OWNER,
            expected_revision=1,
            document={**document, "screens": [{"id": "must_not_persist"}]},
            collections=(collection,),
            seed_records={"notes": ({"title": 42},)},
        )

    records = (
        (
            await postgres_session.execute(
                select(DataRecordModel.id).where(DataRecordModel.project_id == project_id)
            )
        )
        .scalars()
        .all()
    )
    project = (
        await postgres_session.execute(select(ProjectModel).where(ProjectModel.id == project_id))
    ).scalar_one()
    assert records == []
    assert project.revision == 1
    assert project.document == document
