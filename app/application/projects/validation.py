"""Semantic validation for persisted project documents and app data."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Protocol

from pydantic import ValidationError as PydanticValidationError

from app.application.contracts.generated_app import Project
from app.application.contracts.project import AppDataStoreContract
from app.domain.entities.app_data import (
    DataCollection,
    DataField,
    DataRecord,
    ProjectDatabase,
    RecordIdentifier,
)
from app.domain.errors import (
    InvalidAppDataError,
    InvalidProjectError,
    UnsupportedProjectSchemaError,
)

SUPPORTED_PROJECT_SCHEMA_VERSION = 14
STRICT_PROJECT_SCHEMA_VERSIONS = {13, 14}
OLDEST_LEGACY_PROJECT_SCHEMA_VERSION = 1
MAX_PROJECT_SCREENS = 500
RECORD_IDENTIFIER_KEY_PATTERN = re.compile(r"^[a-z][A-Za-z0-9]*$")
FIELD_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")


class FieldLike(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def key(self) -> str: ...

    @property
    def label(self) -> str: ...

    @property
    def type(self) -> str: ...

    @property
    def required(self) -> bool: ...


class CollectionLike(Protocol):
    @property
    def fields(self) -> Sequence[FieldLike]: ...


class IdentifierLike(Protocol):
    @property
    def key(self) -> str: ...


def validate_project_document(
    document: Mapping[str, Any],
    *,
    project_id: str,
    name: str,
    created_at: datetime,
    updated_at: datetime,
) -> tuple[int, dict[str, Any]]:
    """Validate a versioned project aggregate and return its canonical form.

    Current schema versions are validated strictly. Older documents are kept
    intact after top-level validation so a builder never loses saved nodes that
    the frontend will migrate on its next load. Future versions are rejected
    until an explicit compatibility path exists.
    """

    raw_version = document.get("schemaVersion")
    if not isinstance(raw_version, int) or isinstance(raw_version, bool):
        raise InvalidProjectError(
            "The project document is invalid.",
            details={
                "issues": [{"path": "schemaVersion", "message": "A schema version is required."}]
            },
        )
    if raw_version in STRICT_PROJECT_SCHEMA_VERSIONS:
        return SUPPORTED_PROJECT_SCHEMA_VERSION, _validate_current_project(
            document,
            project_id=project_id,
            name=name,
            created_at=created_at,
            updated_at=updated_at,
        )
    if OLDEST_LEGACY_PROJECT_SCHEMA_VERSION <= raw_version < min(STRICT_PROJECT_SCHEMA_VERSIONS):
        return raw_version, _validate_legacy_project(
            document,
            project_id=project_id,
            name=name,
            created_at=created_at,
            updated_at=updated_at,
        )
    raise UnsupportedProjectSchemaError(
        details={"supportedVersions": [SUPPORTED_PROJECT_SCHEMA_VERSION]},
    )


def _validate_current_project(
    document: Mapping[str, Any],
    *,
    project_id: str,
    name: str,
    created_at: datetime,
    updated_at: datetime,
) -> dict[str, Any]:
    screens = document.get("screens")
    if not isinstance(screens, list):
        raise InvalidProjectError(
            details={"issues": [{"path": "screens", "message": "Screens must be a list."}]}
        )
    if len(screens) > MAX_PROJECT_SCREENS:
        raise InvalidProjectError(
            details={
                "issues": [
                    {
                        "path": "screens",
                        "message": f"Projects may contain at most {MAX_PROJECT_SCREENS} screens.",
                    }
                ]
            }
        )
    payload = {
        **document,
        "schemaVersion": SUPPORTED_PROJECT_SCHEMA_VERSION,
        "id": project_id,
        "name": name,
        "createdAt": created_at,
        "updatedAt": updated_at,
    }
    try:
        project = Project.model_validate(payload)
    except PydanticValidationError as exc:
        raise InvalidProjectError(details={"issues": _issues(exc)}) from exc
    # Frontend responsive overrides are intentionally partial: an omitted
    # field inherits from the previous breakpoint. Keep optional fields absent
    # on the wire instead of expanding them to explicit null values.
    return project.model_dump(mode="json", exclude_none=True)


def _validate_legacy_project(
    document: Mapping[str, Any],
    *,
    project_id: str,
    name: str,
    created_at: datetime,
    updated_at: datetime,
) -> dict[str, Any]:
    screens = document.get("screens")
    if not isinstance(screens, list):
        raise InvalidProjectError(
            details={
                "issues": [{"path": "screens", "message": "Screens must be a list."}],
            }
        )
    if len(screens) > MAX_PROJECT_SCREENS:
        raise InvalidProjectError(
            details={
                "issues": [
                    {
                        "path": "screens",
                        "message": f"Projects may contain at most {MAX_PROJECT_SCREENS} screens.",
                    }
                ]
            }
        )
    seen: set[str] = set()
    for index, screen in enumerate(screens):
        if not isinstance(screen, Mapping):
            raise InvalidProjectError(
                details={
                    "issues": [
                        {"path": f"screens.{index}", "message": "Each screen must be an object."}
                    ]
                }
            )
        screen_id = screen.get("id")
        if not isinstance(screen_id, str) or not screen_id.strip():
            raise InvalidProjectError(
                details={
                    "issues": [
                        {"path": f"screens.{index}.id", "message": "Each screen needs an id."}
                    ]
                }
            )
        if screen_id in seen:
            raise InvalidProjectError(
                details={
                    "issues": [
                        {"path": f"screens.{index}.id", "message": "Screen ids must be unique."}
                    ]
                }
            )
        seen.add(screen_id)
        anchor = screen.get("bottomAnchorNodeId")
        if anchor is not None:
            nodes = screen.get("nodes")
            node_ids = {
                node.get("id")
                for node in (nodes if isinstance(nodes, list) else [])
                if isinstance(node, Mapping)
            }
            if not isinstance(anchor, str) or not anchor or anchor not in node_ids:
                raise InvalidProjectError(
                    details={
                        "issues": [
                            {
                                "path": f"screens.{index}.bottomAnchorNodeId",
                                "message": (
                                    "The bottom anchor must reference a node on this screen."
                                ),
                            }
                        ]
                    }
                )

    return {
        **document,
        "schemaVersion": document.get("schemaVersion"),
        "id": project_id,
        "name": name,
        "createdAt": created_at.isoformat(),
        "updatedAt": updated_at.isoformat(),
        "screens": [dict(screen) for screen in screens],
    }


def validate_fields(fields: Sequence[FieldLike]) -> None:
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    for field in fields:
        if field.id in seen_ids:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {"path": f"fields.{field.id}", "message": "Field ids must be unique."}
                    ]
                }
            )
        seen_ids.add(field.id)
        key = field.key.strip()
        if not FIELD_KEY_PATTERN.fullmatch(key):
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"fields.{field.id}.key",
                            "message": (
                                "Field keys must use lowercase letters, numbers, or underscores."
                            ),
                        }
                    ]
                }
            )
        if key in seen_keys:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {"path": f"fields.{field.id}.key", "message": "Field keys must be unique."}
                    ]
                }
            )
        seen_keys.add(key)


def default_record_identifier_key(collection_name: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", collection_name.strip())
    if not words:
        return "recordId"
    last = words[-1].lower()
    if last.endswith("ies") and len(last) > 3:
        last = f"{last[:-3]}y"
    elif last.endswith("s") and not last.endswith("ss") and len(last) > 1:
        last = last[:-1]
    words[-1] = last
    camel = words[0][:1].lower() + words[0][1:]
    for word in words[1:]:
        camel += word[:1].upper() + word[1:].lower()
    return f"{camel or 'record'}Id"


def validate_record_identifier(
    identifier: IdentifierLike,
    fields: Sequence[FieldLike],
) -> None:
    if not RECORD_IDENTIFIER_KEY_PATTERN.fullmatch(identifier.key):
        raise InvalidAppDataError(
            details={
                "issues": [
                    {
                        "path": "identifier.key",
                        "message": (
                            "Record ID names must start with a lowercase letter and contain "
                            "only letters and numbers."
                        ),
                    }
                ]
            }
        )
    if any(field.key == identifier.key for field in fields):
        raise InvalidAppDataError(
            details={
                "issues": [
                    {
                        "path": "identifier.key",
                        "message": "The record ID name conflicts with a field key.",
                    }
                ]
            }
        )


def validate_record_values(collection: CollectionLike, values: Mapping[str, Any]) -> None:
    field_ids = {field.id for field in collection.fields}
    unknown = sorted(set(values) - field_ids)
    if unknown:
        raise InvalidAppDataError(
            details={
                "issues": [
                    {
                        "path": f"values.{unknown[0]}",
                        "message": "Unknown collection field.",
                    }
                ]
            }
        )
    for field in collection.fields:
        value = values.get(field.id)
        if field.required and (value is None or value == ""):
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {"path": f"values.{field.id}", "message": f"{field.label} is required."}
                    ]
                }
            )
        if value is None or value == "":
            continue
        if field.type == "number" and (
            isinstance(value, bool) or not isinstance(value, int | float)
        ):
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"values.{field.id}",
                            "message": f"{field.label} must be a number.",
                        }
                    ]
                }
            )
        if field.type == "boolean" and not isinstance(value, bool):
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"values.{field.id}",
                            "message": f"{field.label} must be true or false.",
                        }
                    ]
                }
            )
        if field.type in {"text", "date"} and not isinstance(value, str):
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {"path": f"values.{field.id}", "message": f"{field.label} must be text."}
                    ]
                }
            )


def validate_app_data_store(store: AppDataStoreContract, project_id: str) -> None:
    database_ids: set[str] = set()
    for database in store.databases:
        if database.projectId != project_id:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"databases.{database.id}.projectId",
                            "message": "Project data must belong to the target project.",
                        }
                    ]
                }
            )
        if database.id in database_ids:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"databases.{database.id}",
                            "message": "Database ids must be unique.",
                        }
                    ]
                }
            )
        database_ids.add(database.id)

    collection_by_id: dict[str, Any] = {}
    for collection_contract in store.collections:
        if collection_contract.projectId != project_id:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"collections.{collection_contract.id}.projectId",
                            "message": "Project data must belong to the target project.",
                        }
                    ]
                }
            )
        if collection_contract.databaseId not in database_ids:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"collections.{collection_contract.id}.databaseId",
                            "message": "The collection database does not belong to this project.",
                        }
                    ]
                }
            )
        if collection_contract.id in collection_by_id:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"collections.{collection_contract.id}",
                            "message": "Collection ids must be unique.",
                        }
                    ]
                }
            )
        validate_fields(collection_contract.fields)
        identifier = collection_contract.identifier or RecordIdentifier(
            key=default_record_identifier_key(collection_contract.name),
            type="string",
            generation="backend",
        )
        validate_record_identifier(identifier, collection_contract.fields)
        collection_by_id[collection_contract.id] = collection_contract

    record_ids: set[str] = set()
    for record_contract in store.records:
        if record_contract.projectId != project_id:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"records.{record_contract.id}.projectId",
                            "message": "Project data must belong to the target project.",
                        }
                    ]
                }
            )
        collection = collection_by_id.get(record_contract.collectionId)
        if collection is None:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"records.{record_contract.id}.collectionId",
                            "message": "The record collection does not belong to this project.",
                        }
                    ]
                }
            )
        if record_contract.id in record_ids:
            raise InvalidAppDataError(
                details={
                    "issues": [
                        {
                            "path": f"records.{record_contract.id}",
                            "message": "Record ids must be unique.",
                        }
                    ]
                }
            )
        record_ids.add(record_contract.id)
        validate_record_values(collection, record_contract.values)


def build_entities(
    store: AppDataStoreContract,
) -> tuple[
    list[ProjectDatabase],
    list[DataCollection],
    list[DataRecord],
]:
    databases = [
        ProjectDatabase(
            id=database.id,
            project_id=database.projectId,
            name=database.name,
            created_at=database.createdAt,
            updated_at=database.updatedAt,
        )
        for database in store.databases
    ]
    collections = [
        DataCollection(
            id=collection.id,
            project_id=collection.projectId,
            database_id=collection.databaseId,
            name=collection.name,
            fields=tuple(
                DataField(
                    id=field.id,
                    key=field.key,
                    label=field.label,
                    type=field.type,
                    required=field.required,
                )
                for field in collection.fields
            ),
            identifier=(
                RecordIdentifier(
                    key=collection.identifier.key,
                    type=collection.identifier.type,
                    generation=collection.identifier.generation,
                )
                if collection.identifier
                else None
            ),
            created_at=collection.createdAt,
            updated_at=collection.updatedAt,
        )
        for collection in store.collections
    ]
    records = [
        DataRecord(
            id=record.id,
            project_id=record.projectId,
            collection_id=record.collectionId,
            values=dict(record.values),
            created_at=record.createdAt,
            updated_at=record.updatedAt,
        )
        for record in store.records
    ]
    return databases, collections, records


def _issues(error: PydanticValidationError) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    for item in error.errors():
        location = ".".join(str(part) for part in item.get("loc", ()))
        issues.append(
            {
                "path": location or "project",
                "message": str(item.get("msg", "Invalid value.")),
            }
        )
    return issues
