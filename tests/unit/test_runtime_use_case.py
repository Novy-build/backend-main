from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from app.application.use_cases.runtime import RuntimeService
from app.domain.entities.app_data import DataField, RecordIdentifier
from app.domain.entities.app_version import AppVersion
from app.domain.entities.project import Project
from app.domain.errors import (
    RagNotConfiguredError,
    RuntimeAuthRequiredError,
    UnsupportedCapabilityError,
)
from app.infrastructure.email.development import DevelopmentEmailDelivery
from app.infrastructure.ids import UuidIdGenerator
from app.infrastructure.persistence.in_memory_app_versions import InMemoryAppVersionRepository
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryAppDataRepository,
    InMemoryProjectRepository,
    InMemoryProjectStore,
)

from tests.manifest_fixtures import runtime_manifest

OWNER_ID = UUID("00000000-0000-0000-0000-000000000040")


async def _service() -> RuntimeService:
    payload = runtime_manifest()
    graph = payload["project"]["screens"][0]["logicGraphs"][0]
    graph["nodes"].extend(
        [
            {
                "kind": "action",
                "id": "action_email",
                "payload": {"type": "send-email", "to": "", "subject": "", "body": ""},
                "inputMappings": {
                    "to": {"source": "literal", "value": ""},
                    "subject": {"source": "literal", "value": ""},
                    "body": {"source": "literal", "value": ""},
                },
            },
            {
                "kind": "action",
                "id": "action_ai",
                "payload": {
                    "type": "ai-agent",
                    "instructions": "Answer",
                    "maxIterations": 3,
                    "returnIntermediateSteps": False,
                },
            },
            {
                "kind": "action",
                "id": "action_legacy_rag",
                "payload": {
                    "type": "rag-index",
                    "knowledgeBaseId": "notes",
                    "documentId": "",
                    "title": "",
                    "content": "",
                },
            },
            {
                "kind": "action",
                "id": "action_session",
                "payload": {"type": "show-message", "message": ""},
                "inputMappings": {"message": {"source": "session", "path": "user.email"}},
            },
            {
                "kind": "action",
                "id": "action_get_records",
                "payload": {"type": "get-records", "collectionId": "collection_runtime"},
            },
            {
                "kind": "action",
                "id": "action_get_record",
                "payload": {
                    "type": "get-record",
                    "collectionId": "collection_runtime",
                    "recordId": "",
                },
                "inputMappings": {"$recordId": {"source": "literal", "value": ""}},
            },
            {
                "kind": "action",
                "id": "action_update",
                "payload": {
                    "type": "update-record",
                    "collectionId": "collection_runtime",
                    "recordId": "",
                    "values": {},
                },
                "inputMappings": {
                    "$recordId": {"source": "literal", "value": ""},
                    "field_title": {"source": "literal", "value": ""},
                },
            },
            {
                "kind": "action",
                "id": "action_delete",
                "payload": {
                    "type": "delete-record",
                    "collectionId": "collection_runtime",
                    "recordId": "",
                },
                "inputMappings": {"$recordId": {"source": "literal", "value": ""}},
            },
        ]
    )
    now = datetime.now(UTC)
    store = InMemoryProjectStore()
    projects = InMemoryProjectRepository(store)
    app_data = InMemoryAppDataRepository(store)
    await projects.create(
        Project(
            id="project_runtime",
            owner_id=OWNER_ID,
            name="Runtime Notes",
            schema_version=13,
            document=payload["project"],
            revision=1,
            created_at=now,
            updated_at=now,
        )
    )
    await app_data.create_database(
        "project_runtime",
        OWNER_ID,
        database_id="database_runtime",
        name="Runtime data",
    )
    await app_data.create_collection(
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
    versions = InMemoryAppVersionRepository()
    await versions.create(
        AppVersion(
            id="app_runtime",
            owner_id=OWNER_ID,
            project_id="project_runtime",
            manifest=payload,
            created_at=now,
        )
    )
    return RuntimeService(
        versions=versions,
        projects=projects,
        app_data=app_data,
        ids=UuidIdGenerator(),
        email=DevelopmentEmailDelivery(),
    )


@pytest.mark.unit
async def test_runtime_email_returns_a_sanitized_delivery_identifier() -> None:
    service = await _service()

    output = await service.execute(
        "app_runtime",
        "action_email",
        inputs={"to": "recipient@example.com", "subject": "Hello", "body": "Message"},
        execution_id="execution_email",
    )

    assert str(output["deliveryId"]).startswith("email_dev_")
    assert "recipient@example.com" not in str(output)


@pytest.mark.unit
async def test_runtime_record_actions_complete_the_canonical_crud_lifecycle() -> None:
    service = await _service()

    inserted = await service.execute(
        "app_runtime",
        "action_insert_note",
        inputs={"field_title": "First title"},
        execution_id="execution_insert",
    )
    record_id = str(inserted["record"]["id"])

    updated = await service.execute(
        "app_runtime",
        "action_update",
        inputs={"$recordId": record_id, "field_title": "Updated title"},
        execution_id="execution_update",
    )
    fetched = await service.execute(
        "app_runtime",
        "action_get_record",
        inputs={"$recordId": record_id},
        execution_id="execution_get",
    )
    listed = await service.execute(
        "app_runtime",
        "action_get_records",
        inputs={},
        execution_id="execution_list",
    )

    assert updated["record"]["id"] == record_id
    assert updated["record"]["values"] == {"field_title": "Updated title"}
    assert fetched["record"] == updated["record"]
    assert listed["records"] == [updated["record"]]

    deleted = await service.execute(
        "app_runtime",
        "action_delete",
        inputs={"$recordId": record_id},
        execution_id="execution_delete",
    )
    empty = await service.execute(
        "app_runtime",
        "action_get_records",
        inputs={},
        execution_id="execution_list_empty",
    )
    assert deleted == {
        "deletedRecordId": record_id,
        "collectionId": "collection_runtime",
    }
    assert empty == {"records": []}


@pytest.mark.unit
async def test_runtime_fails_closed_when_rag_is_not_configured() -> None:
    service = await _service()

    with pytest.raises(RagNotConfiguredError) as raised:
        await service.execute(
            "app_runtime",
            "action_ai",
            inputs={},
            execution_id="execution_ai",
        )

    assert raised.value.code == "rag_not_configured"


@pytest.mark.unit
async def test_runtime_rejects_deprecated_granular_rag_actions() -> None:
    service = await _service()

    with pytest.raises(UnsupportedCapabilityError) as raised:
        await service.execute(
            "app_runtime",
            "action_legacy_rag",
            inputs={},
            execution_id="execution_legacy",
        )

    assert raised.value.code == "unsupported_capability"
    assert raised.value.details["actionType"] == "rag-index"


@pytest.mark.unit
async def test_runtime_never_substitutes_builder_identity_for_session_mappings() -> None:
    service = await _service()

    with pytest.raises(RuntimeAuthRequiredError):
        await service.execute(
            "app_runtime",
            "action_session",
            inputs={"message": "spoofed@example.com"},
            execution_id="execution_session",
        )
