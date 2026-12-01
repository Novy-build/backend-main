from __future__ import annotations

from datetime import UTC, datetime

import pytest
from app.application.contracts.project import AppDataStoreContract
from app.application.projects.validation import (
    SUPPORTED_PROJECT_SCHEMA_VERSION,
    validate_app_data_store,
    validate_fields,
    validate_project_document,
    validate_record_values,
)
from app.domain.entities.app_data import DataCollection, DataField, DataRecord, RecordIdentifier
from app.domain.errors import (
    InvalidAppDataError,
    InvalidProjectError,
    UnsupportedProjectSchemaError,
)

from tests.project_fixtures import blank_project, imported_app_data, legacy_project

NOW = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


def _validate(document: dict) -> tuple[int, dict]:
    return validate_project_document(
        document,
        project_id=document["id"],
        name=document["name"],
        created_at=NOW,
        updated_at=NOW,
    )


@pytest.mark.unit
def test_current_project_is_canonicalized() -> None:
    version, canonical = _validate(blank_project())

    assert version == SUPPORTED_PROJECT_SCHEMA_VERSION
    assert canonical["schemaVersion"] == SUPPORTED_PROJECT_SCHEMA_VERSION
    assert canonical["id"] == "project_blank"
    assert canonical["screens"][0]["id"] == "screen_home"


@pytest.mark.unit
def test_current_project_omits_unset_responsive_fields() -> None:
    project = blank_project()
    project["screens"][0]["nodes"] = [
        {
            "id": "responsive_text",
            "type": "text",
            "x": 0,
            "y": 0,
            "w": 200,
            "h": 40,
            "responsive": {"tablet": {"h": 64}},
            "props": {"text": "Responsive", "level": "title"},
        }
    ]

    _, canonical = _validate(project)

    assert canonical["screens"][0]["nodes"][0]["responsive"] == {"tablet": {"h": 64.0}}


@pytest.mark.unit
def test_invalid_current_node_is_rejected() -> None:
    project = blank_project()
    project["screens"][0]["nodes"] = [
        {"id": "bad", "type": "unknown-widget", "x": 0, "y": 0, "w": 10, "h": 10}
    ]

    with pytest.raises(InvalidProjectError) as error:
        _validate(project)

    assert error.value.code == "invalid_project"
    assert error.value.details["issues"]


@pytest.mark.unit
def test_legacy_project_preserves_unknown_saved_nodes() -> None:
    project = legacy_project()

    version, canonical = _validate(project)

    assert version == 6
    assert canonical["screens"][0]["nodes"][0]["type"] == "unknown-legacy-widget"


@pytest.mark.unit
def test_future_schema_version_is_rejected() -> None:
    project = blank_project(schema_version=99)

    with pytest.raises(UnsupportedProjectSchemaError) as error:
        _validate(project)

    assert error.value.code == "unsupported_schema_version"


@pytest.mark.unit
def test_duplicate_legacy_screen_ids_are_rejected() -> None:
    project = legacy_project()
    project["screens"].append(dict(project["screens"][0]))

    with pytest.raises(InvalidProjectError):
        _validate(project)


@pytest.mark.unit
def test_field_validation_rejects_duplicate_keys() -> None:
    fields = [
        DataField(id="one", key="title", label="Title", type="text", required=False),
        DataField(id="two", key="title", label="Other", type="text", required=False),
    ]

    with pytest.raises(InvalidAppDataError) as error:
        validate_fields(fields)

    assert "unique" in error.value.details["issues"][0]["message"]


@pytest.mark.unit
def test_record_validation_rejects_unknown_and_required_fields() -> None:
    collection = DataCollection(
        id="collection",
        project_id="project",
        database_id="database",
        name="Notes",
        fields=(
            DataField(id="title", key="title", label="Title", type="text", required=True),
            DataField(id="done", key="done", label="Done", type="boolean", required=False),
        ),
        identifier=RecordIdentifier(key="noteId"),
        created_at=NOW,
        updated_at=NOW,
    )

    with pytest.raises(InvalidAppDataError):
        validate_record_values(collection, {"unknown": "value"})
    with pytest.raises(InvalidAppDataError):
        validate_record_values(collection, {"done": True})
    with pytest.raises(InvalidAppDataError):
        validate_record_values(collection, {"title": "Note", "done": "yes"})


@pytest.mark.unit
def test_imported_app_data_cross_project_reference_is_rejected() -> None:
    store = AppDataStoreContract.model_validate(imported_app_data("project_other"))

    with pytest.raises(InvalidAppDataError):
        validate_app_data_store(store, "project_target")


@pytest.mark.unit
def test_imported_app_data_accepts_matching_project() -> None:
    store = AppDataStoreContract.model_validate(imported_app_data("project_target"))

    validate_app_data_store(store, "project_target")


@pytest.mark.unit
def test_records_must_reference_known_collection() -> None:
    payload = imported_app_data("project_target")
    payload["records"][0]["collectionId"] = "missing_collection"
    store = AppDataStoreContract.model_validate(payload)

    with pytest.raises(InvalidAppDataError):
        validate_app_data_store(store, "project_target")


@pytest.mark.unit
def test_record_entity_carries_project_scope() -> None:
    record = DataRecord(
        id="record",
        project_id="project",
        collection_id="collection",
        values={},
        created_at=NOW,
        updated_at=NOW,
    )

    assert record.project_id == "project"
