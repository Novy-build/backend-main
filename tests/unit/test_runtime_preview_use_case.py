"""Preview data sandbox: seeding, isolation, and reset behaviour."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import ManifestLimits
from app.application.use_cases.app_versions import AppVersionService
from app.application.use_cases.runtime import RuntimeService
from app.application.use_cases.runtime_previews import RuntimePreviewService
from app.domain.entities.app_data import DataField, RecordIdentifier
from app.domain.entities.app_version import AppVersion
from app.domain.entities.project import Project
from app.domain.errors import ProjectNotFoundError, RuntimePreviewDataTooLargeError
from app.infrastructure.email.development import DevelopmentEmailDelivery
from app.infrastructure.ids import UuidIdGenerator
from app.infrastructure.persistence.in_memory_app_versions import InMemoryAppVersionRepository
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryAppDataRepository,
    InMemoryProjectRepository,
    InMemoryProjectStore,
)

from tests.manifest_fixtures import runtime_manifest

OWNER_ID = UUID("00000000-0000-0000-0000-000000000050")
OTHER_OWNER = UUID("00000000-0000-0000-0000-000000000051")

_LIMITS = ManifestLimits(
    max_screens=50,
    max_routes=50,
    max_nodes=5_000,
    max_depth=30,
    max_graphs=500,
    max_logic_nodes=1_000,
    max_edges=2_000,
)


class _Harness:
    def __init__(self) -> None:
        self.payload = runtime_manifest()
        self.store = InMemoryProjectStore()
        self.projects = InMemoryProjectRepository(self.store)
        self.app_data = InMemoryAppDataRepository(self.store)
        self.versions = InMemoryAppVersionRepository()
        self.preview = RuntimePreviewService(
            projects=self.projects,
            app_versions=AppVersionService(self.versions),
            app_data=self.app_data,
            limits=_LIMITS,
            max_seed_records=10,
        )
        self.runtime = RuntimeService(
            versions=self.versions,
            projects=self.projects,
            app_data=self.app_data,
            ids=UuidIdGenerator(),
            email=DevelopmentEmailDelivery(),
        )

    async def prepare(self, owner_id: UUID = OWNER_ID) -> str:
        return await self.preview.prepare(
            owner_id,
            GeneratedAppManifest.model_validate(self.payload),
        )

    async def provision(self) -> None:
        now = datetime.now(UTC)
        await self.projects.create(
            Project(
                id="project_runtime",
                owner_id=OWNER_ID,
                name="Runtime Notes",
                schema_version=13,
                document=self.payload["project"],
                revision=1,
                created_at=now,
                updated_at=now,
            )
        )
        await self.app_data.create_database(
            "project_runtime",
            OWNER_ID,
            database_id="database_runtime",
            name="Runtime data",
        )
        await self.app_data.create_collection(
            "project_runtime",
            OWNER_ID,
            collection_id="collection_runtime",
            database_id="database_runtime",
            name="Notes",
            fields=[
                DataField(
                    id="field_title",
                    key="title",
                    label="Title",
                    type="text",
                    required=True,
                )
            ],
            identifier=RecordIdentifier(key="noteId"),
        )
        await self.app_data.create_record(
            "project_runtime",
            "collection_runtime",
            OWNER_ID,
            record_id="record_live",
            values={"field_title": "Live note"},
        )


@pytest.mark.unit
async def test_prepare_copies_live_records_into_the_preview_scope() -> None:
    harness = _Harness()
    await harness.provision()

    app_id = await harness.prepare()

    assert app_id.startswith("app_")
    live = await harness.app_data.list_records(
        "project_runtime", "collection_runtime", OWNER_ID, scope="live"
    )
    preview = await harness.app_data.list_records(
        "project_runtime", "collection_runtime", OWNER_ID, scope="preview"
    )
    assert [record.id for record in live] == ["record_live"]
    assert len(preview) == 1
    assert preview[0].id != "record_live"
    assert preview[0].values == {"field_title": "Live note"}

    version = await harness.versions.get(app_id)
    assert version is not None
    assert version.data_scope == "preview"


@pytest.mark.unit
async def test_prepare_is_idempotent_and_keeps_sandbox_edits() -> None:
    harness = _Harness()
    await harness.provision()
    await harness.app_data.create_record(
        "project_runtime",
        "collection_runtime",
        OWNER_ID,
        record_id="record_live_second",
        values={"field_title": "Second note"},
    )

    first = await harness.preview.prepare(
        OWNER_ID, GeneratedAppManifest.model_validate(harness.payload)
    )
    sandbox = await harness.app_data.list_records(
        "project_runtime", "collection_runtime", OWNER_ID, scope="preview"
    )
    removed = next(record for record in sandbox if record.values == {"field_title": "Live note"})
    await harness.app_data.delete_record(
        "project_runtime",
        "collection_runtime",
        removed.id,
        OWNER_ID,
        scope="preview",
    )

    second = await harness.preview.prepare(
        OWNER_ID, GeneratedAppManifest.model_validate(harness.payload)
    )

    assert first == second
    preview = await harness.app_data.list_records(
        "project_runtime", "collection_runtime", OWNER_ID, scope="preview"
    )
    # Once the sandbox holds records it is never re-seeded, so a deleted
    # preview record must not come back from the live scope.
    assert [record.values for record in preview] == [{"field_title": "Second note"}]
    live = await harness.app_data.list_records(
        "project_runtime", "collection_runtime", OWNER_ID, scope="live"
    )
    assert [record.id for record in live] == ["record_live", "record_live_second"]


@pytest.mark.unit
async def test_reset_clears_only_preview_records() -> None:
    harness = _Harness()
    await harness.provision()
    await harness.prepare()

    cleared = await harness.preview.reset_data(OWNER_ID, "project_runtime")

    assert cleared == 1
    preview = await harness.app_data.list_records(
        "project_runtime", "collection_runtime", OWNER_ID, scope="preview"
    )
    live = await harness.app_data.list_records(
        "project_runtime", "collection_runtime", OWNER_ID, scope="live"
    )
    assert preview == []
    assert [record.id for record in live] == ["record_live"]


@pytest.mark.unit
async def test_reset_rejects_a_foreign_project() -> None:
    harness = _Harness()
    await harness.provision()

    with pytest.raises(ProjectNotFoundError):
        await harness.preview.reset_data(OTHER_OWNER, "project_runtime")


@pytest.mark.unit
async def test_prepare_fails_closed_when_the_live_dataset_exceeds_the_limit() -> None:
    harness = _Harness()
    await harness.provision()
    for index in range(10):
        await harness.app_data.create_record(
            "project_runtime",
            "collection_runtime",
            OWNER_ID,
            record_id=f"record_extra_{index}",
            values={"field_title": f"Note {index}"},
        )

    with pytest.raises(RuntimePreviewDataTooLargeError):
        await harness.prepare()

    preview = await harness.app_data.list_records(
        "project_runtime", "collection_runtime", OWNER_ID, scope="preview"
    )
    assert preview == []


@pytest.mark.unit
async def test_runtime_versions_read_their_own_data_scope() -> None:
    harness = _Harness()
    await harness.provision()
    harness.payload["project"]["screens"][0]["logicGraphs"][0]["nodes"].extend(
        [
            {
                "kind": "action",
                "id": "action_get_records",
                "payload": {"type": "get-records", "collectionId": "collection_runtime"},
            },
        ]
    )
    now = datetime.now(UTC)
    await harness.versions.create(
        AppVersion(
            id="app_live",
            owner_id=OWNER_ID,
            project_id="project_runtime",
            manifest=harness.payload,
            created_at=now,
            data_scope="live",
        )
    )
    preview_app_id = await harness.prepare()

    inserted = await harness.runtime.execute(
        preview_app_id,
        "action_insert_note",
        inputs={"field_title": "Inserted"},
        execution_id="execution_preview_insert",
    )
    preview_list = await harness.runtime.execute(
        preview_app_id,
        "action_get_records",
        inputs={},
        execution_id="execution_preview_list",
    )
    live_list = await harness.runtime.execute(
        "app_live",
        "action_get_records",
        inputs={},
        execution_id="execution_live_list",
    )

    assert inserted["record"]["values"] == {"field_title": "Inserted"}
    assert len(preview_list["records"]) == 2
    assert [(item["id"], item["values"]) for item in live_list["records"]] == [
        ("record_live", {"field_title": "Live note"})
    ]
