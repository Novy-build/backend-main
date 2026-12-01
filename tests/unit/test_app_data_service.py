from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from app.application.contracts.project import TemplatePayload
from app.application.dto.app_data import (
    CreateCollectionCommand,
    CreateDatabaseCommand,
    RecordValuesCommand,
    RenameDatabaseCommand,
    UpdateCollectionCommand,
)
from app.application.dto.project import CreateProjectCommand
from app.application.use_cases.app_data import AppDataService
from app.application.use_cases.projects import ProjectService
from app.domain.entities.app_data import DataField, RecordIdentifier
from app.domain.errors import (
    AppDataNotFoundError,
    InvalidAppDataError,
    ProjectNotFoundError,
)
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryAppDataRepository,
    InMemoryProjectProvisioner,
    InMemoryProjectRepository,
    InMemoryProjectStore,
)

from tests.project_fixtures import blank_project

OWNER = UUID("11111111-1111-1111-1111-111111111111")
OTHER_OWNER = UUID("22222222-2222-2222-2222-222222222222")
NOW = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


class SequentialIds:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def new_id(self, prefix: str) -> str:
        self._counts[prefix] = self._counts.get(prefix, 0) + 1
        return f"{prefix}_{self._counts[prefix]}"


def build_services() -> tuple[ProjectService, AppDataService, InMemoryProjectStore]:
    store = InMemoryProjectStore()
    projects = InMemoryProjectRepository(store)
    app_data = InMemoryAppDataRepository(store)
    provisioner = InMemoryProjectProvisioner(store, projects, app_data)
    ids = SequentialIds()
    project_service = ProjectService(
        projects=projects,
        provisioner=provisioner,
        ids=ids,
        now=lambda: NOW,
    )
    app_data_service = AppDataService(
        projects=projects,
        app_data=app_data,
        ids=ids,
        now=lambda: NOW,
    )
    return project_service, app_data_service, store


async def _create_project(service: ProjectService) -> str:
    project = await service.create_project(
        OWNER,
        CreateProjectCommand(
            name="Blank",
            template=TemplatePayload.model_validate(
                {
                    "id": "template_blank",
                    "name": "Blank",
                    "description": "Empty",
                    "screens": blank_project()["screens"],
                }
            ),
        ),
    )
    return project.id


@pytest.mark.unit
async def test_database_and_collection_crud() -> None:
    projects, app_data, store = build_services()
    project_id = await _create_project(projects)

    database = await app_data.create_database(
        OWNER, project_id, CreateDatabaseCommand(name="Notes data")
    )
    assert database.id.startswith("database_")
    assert database.name == "Notes data"

    renamed = await app_data.rename_database(
        OWNER,
        project_id,
        database.id,
        RenameDatabaseCommand(name="Renamed data"),
    )
    assert renamed.name == "Renamed data"

    collection = await app_data.create_collection(
        OWNER,
        project_id,
        CreateCollectionCommand(
            name="Notes",
            database_id=database.id,
            fields=[
                DataField(id="field_title", key="title", label="Title", type="text", required=True),
                DataField(
                    id="field_done", key="done", label="Done", type="boolean", required=False
                ),
            ],
            identifier=RecordIdentifier(key="noteId"),
        ),
    )
    assert collection.database_id == database.id
    assert collection.identifier is not None
    assert collection.identifier.key == "noteId"

    listed = await app_data.list_collections(OWNER, project_id, database.id)
    assert [item.id for item in listed] == [collection.id]

    await app_data.delete_database(OWNER, project_id, database.id)
    assert store.collections == {}
    with pytest.raises(AppDataNotFoundError):
        await app_data.get_database(OWNER, project_id, database.id)


@pytest.mark.unit
async def test_records_validate_types_and_required_values() -> None:
    projects, app_data, _ = build_services()
    project_id = await _create_project(projects)
    database = await app_data.create_database(OWNER, project_id, CreateDatabaseCommand(name="Data"))
    collection = await app_data.create_collection(
        OWNER,
        project_id,
        CreateCollectionCommand(
            name="Notes",
            database_id=database.id,
            fields=[
                DataField(id="title", key="title", label="Title", type="text", required=True),
                DataField(id="done", key="done", label="Done", type="boolean", required=False),
                DataField(id="count", key="count", label="Count", type="number", required=False),
            ],
            identifier=RecordIdentifier(key="noteId"),
        ),
    )

    record = await app_data.create_record(
        OWNER,
        project_id,
        collection.id,
        RecordValuesCommand(values={"title": "First", "done": False, "count": 2}),
    )
    assert record.values == {"title": "First", "done": False, "count": 2}

    with pytest.raises(InvalidAppDataError):
        await app_data.create_record(
            OWNER,
            project_id,
            collection.id,
            RecordValuesCommand(values={"title": "First", "unknown": 1}),
        )
    with pytest.raises(InvalidAppDataError):
        await app_data.create_record(
            OWNER,
            project_id,
            collection.id,
            RecordValuesCommand(values={"done": True}),
        )
    with pytest.raises(InvalidAppDataError):
        await app_data.create_record(
            OWNER,
            project_id,
            collection.id,
            RecordValuesCommand(values={"title": "First", "done": "yes"}),
        )
    with pytest.raises(InvalidAppDataError):
        await app_data.create_record(
            OWNER,
            project_id,
            collection.id,
            RecordValuesCommand(values={"title": "First", "count": True}),
        )


@pytest.mark.unit
async def test_update_collection_prunes_removed_field_values() -> None:
    projects, app_data, _ = build_services()
    project_id = await _create_project(projects)
    database = await app_data.create_database(OWNER, project_id, CreateDatabaseCommand(name="Data"))
    collection = await app_data.create_collection(
        OWNER,
        project_id,
        CreateCollectionCommand(
            name="Notes",
            database_id=database.id,
            fields=[
                DataField(id="title", key="title", label="Title", type="text", required=False),
                DataField(id="done", key="done", label="Done", type="boolean", required=False),
            ],
            identifier=RecordIdentifier(key="noteId"),
        ),
    )
    record = await app_data.create_record(
        OWNER,
        project_id,
        collection.id,
        RecordValuesCommand(values={"title": "First", "done": True}),
    )

    await app_data.update_collection(
        OWNER,
        project_id,
        collection.id,
        UpdateCollectionCommand(
            name="Notes",
            fields=[DataField(id="title", key="title", label="Title", type="text", required=False)],
            identifier=RecordIdentifier(key="noteId"),
        ),
    )

    updated = await app_data.get_record(OWNER, project_id, collection.id, record.id)
    assert updated.values == {"title": "First"}


@pytest.mark.unit
async def test_duplicate_field_keys_and_identifier_collisions_are_rejected() -> None:
    projects, app_data, _ = build_services()
    project_id = await _create_project(projects)
    database = await app_data.create_database(OWNER, project_id, CreateDatabaseCommand(name="Data"))

    with pytest.raises(InvalidAppDataError):
        await app_data.create_collection(
            OWNER,
            project_id,
            CreateCollectionCommand(
                name="Notes",
                database_id=database.id,
                fields=[
                    DataField(id="one", key="title", label="Title", type="text", required=False),
                    DataField(id="two", key="title", label="Other", type="text", required=False),
                ],
                identifier=None,
            ),
        )

    with pytest.raises(InvalidAppDataError):
        await app_data.create_collection(
            OWNER,
            project_id,
            CreateCollectionCommand(
                name="Notes",
                database_id=database.id,
                fields=[
                    DataField(id="one", key="noteId", label="Title", type="text", required=False)
                ],
                identifier=RecordIdentifier(key="noteId"),
            ),
        )


@pytest.mark.unit
async def test_app_data_is_owner_scoped() -> None:
    projects, app_data, _ = build_services()
    project_id = await _create_project(projects)

    with pytest.raises(ProjectNotFoundError):
        await app_data.list_databases(OTHER_OWNER, project_id)
    with pytest.raises(ProjectNotFoundError):
        await app_data.create_database(
            OTHER_OWNER, project_id, CreateDatabaseCommand(name="Intrusion")
        )


@pytest.mark.unit
async def test_record_delete_and_collection_delete_cascade() -> None:
    projects, app_data, store = build_services()
    project_id = await _create_project(projects)
    database = await app_data.create_database(OWNER, project_id, CreateDatabaseCommand(name="Data"))
    collection = await app_data.create_collection(
        OWNER,
        project_id,
        CreateCollectionCommand(
            name="Notes",
            database_id=database.id,
            fields=[DataField(id="title", key="title", label="Title", type="text", required=False)],
            identifier=None,
        ),
    )
    first = await app_data.create_record(
        OWNER, project_id, collection.id, RecordValuesCommand(values={"title": "One"})
    )
    second = await app_data.create_record(
        OWNER, project_id, collection.id, RecordValuesCommand(values={"title": "Two"})
    )

    await app_data.delete_record(OWNER, project_id, collection.id, first.id)
    assert set(store.records) == {second.id}

    await app_data.delete_collection(OWNER, project_id, collection.id)
    assert store.records == {}
