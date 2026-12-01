"""RAG vector-store persistence integration tests.

These run against the shared SQLite database, which now enforces foreign
keys like PostgreSQL does. That is deliberate: the chunk rows reference their
document row, and the two models have no ORM relationship, so the repository
must write the parent before its children.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from app.domain.entities.rag import RagChunk, RagDocument
from app.infrastructure.persistence.models import (
    AppVersionModel,
    ProjectModel,
    RagChunkModel,
    RagDocumentModel,
    RuntimeActionExecutionModel,
)
from app.infrastructure.persistence.rag_repository import SqlAlchemyRagRepository
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

OWNER = UUID("11111111-1111-1111-1111-111111111111")
PROJECT_ID = "project_rag_sql"
APP_VERSION_ID = "app_version_rag_sql"
NOW = datetime(2026, 11, 17, 9, 0, tzinfo=UTC)


async def _seed(session: AsyncSession) -> None:
    session.add(
        ProjectModel(
            id=PROJECT_ID,
            owner_id=OWNER,
            name="RAG SQL project",
            project_type="app",
            schema_version=13,
            document={"schemaVersion": 13, "id": PROJECT_ID, "screens": []},
            revision=1,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    session.add(
        AppVersionModel(
            id=APP_VERSION_ID,
            owner_id=OWNER,
            project_id=PROJECT_ID,
            manifest={"manifestVersion": 2},
            created_at=NOW,
        )
    )
    await session.commit()


def _document() -> RagDocument:
    return RagDocument(
        id="doc_1",
        title="Handbook",
        text="Alpha handbook content",
        metadata={"sourceId": "rag_file_1"},
    )


def _chunk() -> RagChunk:
    return RagChunk(
        id="rag_chunk_1",
        document_id="doc_1",
        ordinal=0,
        text="Alpha handbook content",
        title="Handbook",
        metadata={},
        embedding=tuple(float(index) for index in range(256)),
    )


@pytest.mark.integration
async def test_replace_document_writes_the_document_before_its_chunks(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _seed(session)
        repository = SqlAlchemyRagRepository(session)

        inserted, updated = await repository.replace_document(
            project_id=PROJECT_ID,
            app_version_id=APP_VERSION_ID,
            action_id="action_store",
            profile_id="postgres-vector",
            index_name="notes",
            namespace="novy-preview-abc",
            embedding_model="embedding-test",
            document=_document(),
            chunks=[_chunk()],
        )

        assert (inserted, updated) == (1, 0)
        documents = (await session.execute(select(RagDocumentModel))).scalars().all()
        chunks = (await session.execute(select(RagChunkModel))).scalars().all()
        assert len(documents) == 1
        assert len(chunks) == 1
        assert chunks[0].document_row_id == documents[0].id


@pytest.mark.integration
async def test_replace_document_replaces_chunks_for_an_existing_document(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _seed(session)
        repository = SqlAlchemyRagRepository(session)

        await repository.replace_document(
            project_id=PROJECT_ID,
            app_version_id=APP_VERSION_ID,
            action_id="action_store",
            profile_id="postgres-vector",
            index_name="notes",
            namespace="novy-preview-abc",
            embedding_model="embedding-test",
            document=_document(),
            chunks=[_chunk()],
        )
        inserted, updated = await repository.replace_document(
            project_id=PROJECT_ID,
            app_version_id=APP_VERSION_ID,
            action_id="action_store",
            profile_id="postgres-vector",
            index_name="notes",
            namespace="novy-preview-abc",
            embedding_model="embedding-test",
            document=_document(),
            chunks=[_chunk()],
        )

        assert (inserted, updated) == (0, 1)
        chunks = (await session.execute(select(RagChunkModel))).scalars().all()
        assert len(chunks) == 1


@pytest.mark.integration
async def test_failed_runtime_execution_is_not_left_running(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _seed(session)
        repository = SqlAlchemyRagRepository(session)
        await repository.begin_execution(
            execution_row_id="runtime_execution_failed",
            app_version_id=APP_VERSION_ID,
            action_id="action_store",
            execution_id="execution_failed",
            request_hash="request-hash",
        )

        await repository.fail_execution(
            app_version_id=APP_VERSION_ID,
            action_id="action_store",
            execution_id="execution_failed",
        )

        execution = await repository.get_execution(
            app_version_id=APP_VERSION_ID,
            action_id="action_store",
            execution_id="execution_failed",
        )
        persisted = await session.get(RuntimeActionExecutionModel, "runtime_execution_failed")
        assert execution == ("request-hash", "failed", None)
        assert persisted is not None
        assert persisted.status == "failed"
        assert persisted.completed_at is not None
