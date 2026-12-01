"""SQLAlchemy project and app-data repository integration tests.

These run against the in-process SQLite database created by the shared
``engine`` fixture so they exercise the real persistence code without a
PostgreSQL server. PostgreSQL-specific behavior remains covered by the
``TEST_DATABASE_URL`` profile tests.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from app.domain.entities.app_data import (
    DataCollection,
    DataField,
    DataRecord,
    ProjectDatabase,
    RecordIdentifier,
)
from app.domain.entities.project import Project
from app.domain.errors import (
    AppDataNotFoundError,
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
    StaleProjectRevisionError,
)
from app.infrastructure.persistence.app_data_repository import SqlAlchemyAppDataRepository
from app.infrastructure.persistence.project_provisioner import SqlAlchemyProjectProvisioner
from app.infrastructure.persistence.project_repository import SqlAlchemyProjectRepository
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

OWNER = UUID("11111111-1111-1111-1111-111111111111")
OTHER_OWNER = UUID("22222222-2222-2222-2222-222222222222")
NOW = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)
PROJECT_ID = "project_sql"
DATABASE_ID = "database_sql"
COLLECTION_ID = "collection_sql"
RECORD_ID = "record_sql"

FIELDS = (
    DataField(id="field_title", key="title", label="Title", type="text", required=True),
    DataField(id="field_done", key="done", label="Done", type="boolean", required=False),
)


def _project() -> Project:
    return Project(
        id=PROJECT_ID,
        owner_id=OWNER,
        name="SQL project",
        schema_version=13,
        document={
            "schemaVersion": 13,
            "id": PROJECT_ID,
            "name": "SQL project",
            "createdAt": NOW.isoformat(),
            "updatedAt": NOW.isoformat(),
            "screens": [],
        },
        revision=1,
        created_at=NOW,
        updated_at=NOW,
    )


def _app_data() -> tuple[list[ProjectDatabase], list[DataCollection], list[DataRecord]]:
    database = ProjectDatabase(
        id=DATABASE_ID,
        project_id=PROJECT_ID,
        name="Data",
        created_at=NOW,
        updated_at=NOW,
    )
    collection = DataCollection(
        id=COLLECTION_ID,
        project_id=PROJECT_ID,
        database_id=DATABASE_ID,
        name="Notes",
        fields=FIELDS,
        identifier=RecordIdentifier(key="noteId"),
        created_at=NOW,
        updated_at=NOW,
    )
    record = DataRecord(
        id=RECORD_ID,
        project_id=PROJECT_ID,
        collection_id=COLLECTION_ID,
        values={"field_title": "First", "field_done": False},
        created_at=NOW,
        updated_at=NOW,
    )
    return [database], [collection], [record]


async def _provision(session: AsyncSession) -> None:
    databases, collections, records = _app_data()
    await SqlAlchemyProjectProvisioner(session).create(
        project=_project(),
        databases=databases,
        collections=collections,
        records=records,
    )


@pytest.mark.integration
async def test_provisioner_writes_project_and_app_data(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _provision(session)
        projects = SqlAlchemyProjectRepository(session)
        app_data = SqlAlchemyAppDataRepository(session)

        stored = await projects.get(PROJECT_ID, OWNER)
        assert stored is not None
        assert stored.revision == 1
        assert await projects.exists(PROJECT_ID)
        assert [database.id for database in await app_data.list_databases(PROJECT_ID, OWNER)] == [
            DATABASE_ID
        ]
        collection = await app_data.get_collection(PROJECT_ID, COLLECTION_ID, OWNER)
        assert collection is not None
        assert collection.identifier is not None
        assert collection.identifier.key == "noteId"
        records = await app_data.list_records(PROJECT_ID, COLLECTION_ID, OWNER)
        assert [record.values for record in records] == [
            {"field_title": "First", "field_done": False}
        ]


@pytest.mark.integration
async def test_provisioner_writes_starter_rows_in_dependency_order(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Starter rows must be written after the rows they reference.

    The models expose only foreign-key columns, so the unit of work cannot
    infer the order itself. PostgreSQL rejects a child row written before its
    parent, and the test database now enforces the same rule.
    """
    async with session_factory() as session:
        databases, collections, records = _app_data()
        await SqlAlchemyProjectProvisioner(session).create(
            project=_project(),
            databases=databases,
            collections=collections,
            records=records,
        )

        projects = SqlAlchemyProjectRepository(session)
        app_data = SqlAlchemyAppDataRepository(session)
        assert await projects.exists(PROJECT_ID)
        assert await app_data.get_database(PROJECT_ID, DATABASE_ID, OWNER) is not None
        assert await app_data.get_collection(PROJECT_ID, COLLECTION_ID, OWNER) is not None
        assert await app_data.get_record(PROJECT_ID, COLLECTION_ID, RECORD_ID, OWNER) is not None


@pytest.mark.integration
async def test_provisioner_reports_a_duplicate_project_as_a_conflict(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _provision(session)

        with pytest.raises(ProjectAlreadyExistsError):
            await SqlAlchemyProjectProvisioner(session).create(
                project=_project(),
                databases=[],
                collections=[],
                records=[],
            )


@pytest.mark.integration
async def test_repositories_are_owner_scoped(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _provision(session)
        projects = SqlAlchemyProjectRepository(session)
        app_data = SqlAlchemyAppDataRepository(session)

        assert await projects.get(PROJECT_ID, OTHER_OWNER) is None
        assert await projects.list_by_owner(OTHER_OWNER) == []
        assert await projects.delete(PROJECT_ID, OTHER_OWNER) is False
        assert await app_data.get_database(PROJECT_ID, DATABASE_ID, OTHER_OWNER) is None
        # A project the caller does not own reports "not accessible" rather
        # than an empty list, so the two cases stay distinguishable.
        assert await app_data.list_collections(PROJECT_ID, OTHER_OWNER) is None
        assert await app_data.list_databases(PROJECT_ID, OTHER_OWNER) is None
        assert await app_data.get_record(PROJECT_ID, COLLECTION_ID, RECORD_ID, OTHER_OWNER) is None
        with pytest.raises(AppDataNotFoundError):
            await app_data.create_record(
                PROJECT_ID,
                COLLECTION_ID,
                OTHER_OWNER,
                record_id="record_intrusion",
                values={"field_title": "Intrusion"},
            )


@pytest.mark.integration
async def test_update_document_enforces_revision(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _provision(session)
        repository = SqlAlchemyProjectRepository(session)
        document = {
            "schemaVersion": 13,
            "id": PROJECT_ID,
            "name": "SQL project",
            "createdAt": NOW.isoformat(),
            "updatedAt": NOW.isoformat(),
            "screens": [],
        }

        saved = await repository.update_document(
            PROJECT_ID,
            OWNER,
            document=document,
            schema_version=13,
            expected_revision=1,
        )
        assert saved.revision == 2
        assert document["updatedAt"] == NOW.isoformat()  # caller payload is untouched

        with pytest.raises(StaleProjectRevisionError):
            await repository.update_document(
                PROJECT_ID,
                OWNER,
                document=document,
                schema_version=13,
                expected_revision=1,
            )
        with pytest.raises(ProjectNotFoundError):
            await repository.update_document(
                "project_missing",
                OWNER,
                document=document,
                schema_version=13,
                expected_revision=1,
            )


@pytest.mark.integration
async def test_collection_update_prunes_removed_fields(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _provision(session)
        app_data = SqlAlchemyAppDataRepository(session)

        await app_data.update_collection(
            PROJECT_ID,
            COLLECTION_ID,
            OWNER,
            name="Notes",
            fields=[FIELDS[0]],
            identifier=RecordIdentifier(key="noteId"),
        )

        record = await app_data.get_record(PROJECT_ID, COLLECTION_ID, RECORD_ID, OWNER)
        assert record is not None
        assert record.values == {"field_title": "First"}


@pytest.mark.integration
async def test_delete_project_cascades_app_data(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await _provision(session)
        repository = SqlAlchemyProjectRepository(session)
        app_data = SqlAlchemyAppDataRepository(session)

        assert await repository.delete(PROJECT_ID, OWNER) is True

        assert await repository.get(PROJECT_ID, OWNER) is None
        # The project is gone, so its app data is no longer accessible.
        assert await app_data.list_databases(PROJECT_ID, OWNER) is None
        assert await app_data.list_collections(PROJECT_ID, OWNER) is None
