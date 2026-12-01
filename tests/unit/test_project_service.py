from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from app.application.contracts.project import AppDataStoreContract, TemplatePayload
from app.application.dto.project import (
    CreateProjectCommand,
    ImportProjectCommand,
    RenameProjectCommand,
    SaveProjectDocumentCommand,
)
from app.application.use_cases.projects import ProjectService
from app.domain.errors import (
    InvalidProjectError,
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
    StaleProjectRevisionError,
)
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryAppDataRepository,
    InMemoryProjectProvisioner,
    InMemoryProjectRepository,
    InMemoryProjectStore,
)

from tests.project_fixtures import blank_project, imported_app_data, legacy_project, notes_template

OWNER = UUID("11111111-1111-1111-1111-111111111111")
OTHER_OWNER = UUID("22222222-2222-2222-2222-222222222222")
NOW = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


class SequentialIds:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def new_id(self, prefix: str) -> str:
        self._counts[prefix] = self._counts.get(prefix, 0) + 1
        return f"{prefix}_{self._counts[prefix]}"


def build_service() -> tuple[ProjectService, InMemoryProjectStore, SequentialIds]:
    store = InMemoryProjectStore()
    projects = InMemoryProjectRepository(store)
    app_data = InMemoryAppDataRepository(store)
    provisioner = InMemoryProjectProvisioner(store, projects, app_data)
    ids = SequentialIds()
    service = ProjectService(
        projects=projects,
        provisioner=provisioner,
        ids=ids,
        now=lambda: NOW,
    )
    return service, store, ids


@pytest.mark.unit
async def test_create_project_provisions_template_data_atomically() -> None:
    service, store, _ = build_service()

    project = await service.create_project(
        OWNER,
        CreateProjectCommand(
            name="Notes",
            template=TemplatePayload.model_validate(notes_template()),
        ),
    )

    assert project.id == "project_1"
    assert project.revision == 1
    assert project.owner_id == OWNER
    assert project.document["screens"][0]["id"] == "screen_1"
    assert (
        project.document["screens"][0]["nodes"][0]["props"]["dataSource"]["collectionId"]
        == "collection_1"
    )

    databases = list(store.databases.values())
    collections = list(store.collections.values())
    records = list(store.records.values())
    assert [database.id for database in databases] == ["database_1"]
    assert databases[0].name == "Notes data"
    assert [collection.id for collection in collections] == ["collection_1"]
    assert collections[0].identifier is not None
    assert collections[0].identifier.key == "noteId"
    assert [record.id for record in records] == ["record_1"]
    assert records[0].values == {"field_title": "First note", "field_done": False}


@pytest.mark.unit
async def test_save_document_uses_optimistic_revision() -> None:
    service, _, _ = build_service()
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

    saved = await service.save_document(
        OWNER,
        SaveProjectDocumentCommand(
            project_id=project.id,
            schema_version=13,
            screens=blank_project()["screens"],
            expected_revision=1,
        ),
    )
    assert saved.revision == 2

    with pytest.raises(StaleProjectRevisionError):
        await service.save_document(
            OWNER,
            SaveProjectDocumentCommand(
                project_id=project.id,
                schema_version=13,
                screens=blank_project()["screens"],
                expected_revision=1,
            ),
        )


@pytest.mark.unit
async def test_invalid_document_does_not_change_revision() -> None:
    service, _, _ = build_service()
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
    bad_screens = blank_project()["screens"]
    bad_screens[0]["nodes"] = [{"id": "bad", "type": "unknown", "x": 0, "y": 0, "w": 1, "h": 1}]

    with pytest.raises(InvalidProjectError):
        await service.save_document(
            OWNER,
            SaveProjectDocumentCommand(
                project_id=project.id,
                schema_version=13,
                screens=bad_screens,
                expected_revision=1,
            ),
        )

    current = await service.get_project(OWNER, project.id)
    assert current.revision == 1


@pytest.mark.unit
async def test_rename_and_duplicate_project() -> None:
    service, _, _ = build_service()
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

    renamed = await service.rename_project(
        OWNER,
        RenameProjectCommand(project_id=project.id, name="Renamed"),
    )
    assert renamed.name == "Renamed"
    assert renamed.revision == 2
    assert renamed.document["name"] == "Renamed"

    copy = await service.duplicate_project(OWNER, project.id)
    assert copy.id != project.id
    assert copy.name == "Renamed (copy)"
    assert copy.revision == 1


@pytest.mark.unit
async def test_owner_scoping_hides_other_projects() -> None:
    service, _, _ = build_service()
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

    with pytest.raises(ProjectNotFoundError):
        await service.get_project(OTHER_OWNER, project.id)
    assert await service.list_projects(OTHER_OWNER) == []


@pytest.mark.unit
async def test_delete_project_cascades_app_data() -> None:
    service, store, _ = build_service()
    project = await service.create_project(
        OWNER,
        CreateProjectCommand(
            name="Notes",
            template=TemplatePayload.model_validate(notes_template()),
        ),
    )

    await service.delete_project(OWNER, project.id)

    assert store.projects == {}
    assert store.databases == {}
    assert store.collections == {}
    assert store.records == {}


@pytest.mark.unit
async def test_import_preserves_ids_and_marks_imported() -> None:
    service, store, _ = build_service()
    project = await service.import_project(
        OWNER,
        ImportProjectCommand(
            project=blank_project(project_id="project_local"),
            app_data=AppDataStoreContract.model_validate(imported_app_data("project_local")),
        ),
    )

    assert project.id == "project_local"
    assert project.imported_at == NOW
    assert project.document["screens"][0]["id"] == "screen_home"
    assert [database.id for database in store.databases.values()] == ["database_local"]
    assert [collection.id for collection in store.collections.values()] == ["collection_local"]
    assert [record.id for record in store.records.values()] == ["record_local"]


@pytest.mark.unit
async def test_import_rejects_duplicate_project_id() -> None:
    service, _, _ = build_service()
    command = ImportProjectCommand(project=blank_project(project_id="project_local"))

    await service.import_project(OWNER, command)

    with pytest.raises(ProjectAlreadyExistsError):
        await service.import_project(OWNER, command)


@pytest.mark.unit
async def test_import_accepts_legacy_schema_and_preserves_nodes() -> None:
    service, _, _ = build_service()

    project = await service.import_project(
        OWNER,
        ImportProjectCommand(project=legacy_project(project_id="project_legacy")),
    )

    assert project.schema_version == 6
    assert project.document["screens"][0]["nodes"][0]["type"] == "unknown-legacy-widget"


@pytest.mark.unit
def test_uuid_id_generator_is_prefixed() -> None:
    from app.infrastructure.ids import UuidIdGenerator

    generated = UuidIdGenerator().new_id("project")

    assert generated.startswith("project_")
    assert UUID(generated.removeprefix("project_"))
