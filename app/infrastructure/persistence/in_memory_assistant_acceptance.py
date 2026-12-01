"""Atomic in-memory acceptance used by local dummy mode and API tests."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.application.assistant.compiler import CompiledCollection
from app.application.assistant.v2_seed import assistant_record_id, validate_seed_values
from app.domain.entities.app_data import DataCollection, DataRecord, DataValue, ProjectDatabase
from app.domain.entities.project import Project
from app.domain.errors import (
    InvalidAssistantProposalError,
    ProjectNotFoundError,
    StaleProjectRevisionError,
)
from app.infrastructure.persistence.assistant_acceptance import _assistant_database_id
from app.infrastructure.persistence.in_memory_projects import InMemoryProjectStore


class InMemoryAssistantAcceptanceRepository:
    def __init__(self, store: InMemoryProjectStore) -> None:
        self._store = store

    async def accept(
        self,
        *,
        project_id: str,
        owner_id: UUID,
        expected_revision: int,
        document: dict[str, Any],
        collections: tuple[CompiledCollection, ...],
        seed_records: Mapping[str, tuple[Mapping[str, DataValue], ...]] | None = None,
    ) -> Project:
        project = self._store.projects.get(project_id)
        if project is None or project.owner_id != owner_id or project.deleted_at is not None:
            raise ProjectNotFoundError()
        if project.revision != expected_revision:
            raise StaleProjectRevisionError()
        if any(collection.id in self._store.collections for collection in collections):
            raise InvalidAssistantProposalError(
                "This assistant proposal has already been applied. Generate a new proposal."
            )
        collection_by_key = {collection.key: collection for collection in collections}
        for collection_key, values_list in (seed_records or {}).items():
            collection = collection_by_key.get(collection_key)
            if collection is None:
                raise InvalidAssistantProposalError(
                    "Seed records reference a collection that is not part of this proposal."
                )
            field_map = {field.key: field for field in collection.fields}
            for values in values_list:
                if set(values) - set(field_map):
                    raise InvalidAssistantProposalError("Seed records use unknown fields.")
                for key, field in field_map.items():
                    if field.required and key not in values:
                        raise InvalidAssistantProposalError(
                            f"Seed record omits required field {key!r}."
                        )
                try:
                    validate_seed_values(collection_key, dict(values), field_map)
                except ValueError as exc:
                    raise InvalidAssistantProposalError(str(exc)) from exc

        now = datetime.now(UTC)
        databases = sorted(
            (
                database
                for database in self._store.databases.values()
                if database.project_id == project_id
            ),
            key=lambda item: item.created_at,
        )
        database_id = databases[0].id if databases else _assistant_database_id(project_id)
        if collections and not databases:
            self._store.databases[database_id] = ProjectDatabase(
                id=database_id,
                project_id=project_id,
                name="Assistant data",
                created_at=now,
                updated_at=now,
            )
        for collection in collections:
            self._store.collections[collection.id] = DataCollection(
                id=collection.id,
                project_id=project_id,
                database_id=database_id,
                name=collection.name,
                fields=collection.fields,
                identifier=collection.identifier,
                created_at=now,
                updated_at=now,
            )
        for collection_key, values_list in (seed_records or {}).items():
            collection = next(
                (item for item in collections if item.key == collection_key), None
            )
            if collection is None:
                raise InvalidAssistantProposalError(
                    "Seed records reference a collection that is not part of this proposal."
                )
            for index, values in enumerate(values_list):
                record_id = assistant_record_id(
                    project_id, collection.id, index, dict(values)
                )
                self._store.records[record_id] = DataRecord(
                    id=record_id,
                    project_id=project_id,
                    collection_id=collection.id,
                    values=dict(values),
                    created_at=now,
                    updated_at=now,
                )

        updated = Project(
            id=project.id,
            owner_id=project.owner_id,
            name=project.name,
            project_type=project.project_type,
            schema_version=13,
            document={**document, "updatedAt": now.isoformat()},
            revision=project.revision + 1,
            created_at=project.created_at,
            updated_at=now,
            deleted_at=project.deleted_at,
            imported_at=project.imported_at,
        )
        self._store.projects[project_id] = updated
        return updated
