"""In-memory project and app-data persistence for dummy/local mode.

The development dummy auth mode must work without PostgreSQL. These
repositories keep the same contracts as the SQLAlchemy implementations so the
presentation layer never knows which one is active.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.domain.entities.app_data import (
    DataCollection,
    DataField,
    DataRecord,
    DataValue,
    ProjectDatabase,
    RecordIdentifier,
)
from app.domain.entities.project import Project
from app.domain.errors import (
    AppDataNotFoundError,
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
    RuntimePreviewDataTooLargeError,
    StaleProjectRevisionError,
)


@dataclass
class InMemoryProjectStore:
    projects: dict[str, Project] = field(default_factory=dict)
    databases: dict[str, ProjectDatabase] = field(default_factory=dict)
    collections: dict[str, DataCollection] = field(default_factory=dict)
    records: dict[str, DataRecord] = field(default_factory=dict)
    record_scopes: dict[str, str] = field(default_factory=dict)


class InMemoryProjectRepository:
    def __init__(self, store: InMemoryProjectStore) -> None:
        self._store = store

    async def list_by_owner(self, owner_id: UUID) -> list[Project]:
        projects = [
            project
            for project in self._store.projects.values()
            if project.owner_id == owner_id and project.deleted_at is None
        ]
        return sorted(projects, key=lambda project: project.updated_at, reverse=True)

    async def get(self, project_id: str, owner_id: UUID) -> Project | None:
        project = self._store.projects.get(project_id)
        if project is None or project.owner_id != owner_id or project.deleted_at is not None:
            return None
        return project

    async def exists(self, project_id: str) -> bool:
        return project_id in self._store.projects

    async def create(self, project: Project) -> Project:
        if project.id in self._store.projects:
            raise ProjectAlreadyExistsError()
        self._store.projects[project.id] = project
        return project

    async def update_document(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        document: dict[str, Any],
        schema_version: int,
        expected_revision: int,
    ) -> Project:
        project = await self.get(project_id, owner_id)
        if project is None:
            raise ProjectNotFoundError()
        if project.revision != expected_revision:
            raise StaleProjectRevisionError()
        now = datetime.now(UTC)
        updated_document = dict(document)
        updated_document["updatedAt"] = now.isoformat()
        updated = Project(
            id=project.id,
            owner_id=project.owner_id,
            name=project.name,
            project_type=project.project_type,
            schema_version=schema_version,
            document=updated_document,
            revision=project.revision + 1,
            created_at=project.created_at,
            updated_at=now,
            imported_at=project.imported_at,
        )
        self._store.projects[project_id] = updated
        return updated

    async def rename(self, project_id: str, owner_id: UUID, name: str) -> Project:
        project = await self.get(project_id, owner_id)
        if project is None:
            raise ProjectNotFoundError()
        now = datetime.now(UTC)
        document = dict(project.document)
        document["name"] = name
        document["updatedAt"] = now.isoformat()
        updated = Project(
            id=project.id,
            owner_id=project.owner_id,
            name=name,
            project_type=project.project_type,
            schema_version=project.schema_version,
            document=document,
            revision=project.revision + 1,
            created_at=project.created_at,
            updated_at=now,
            imported_at=project.imported_at,
        )
        self._store.projects[project_id] = updated
        return updated

    async def delete(self, project_id: str, owner_id: UUID) -> bool:
        project = await self.get(project_id, owner_id)
        if project is None:
            return False
        collection_ids = {
            collection.id
            for collection in self._store.collections.values()
            if collection.project_id == project_id
        }
        for record_id in [
            record.id
            for record in self._store.records.values()
            if record.project_id == project_id or record.collection_id in collection_ids
        ]:
            self._store.records.pop(record_id, None)
        for collection_id in collection_ids:
            self._store.collections.pop(collection_id, None)
        for database_id in [
            database.id
            for database in self._store.databases.values()
            if database.project_id == project_id
        ]:
            self._store.databases.pop(database_id, None)
        self._store.projects.pop(project_id, None)
        return True


class InMemoryAppDataRepository:
    def __init__(self, store: InMemoryProjectStore) -> None:
        self._store = store

    def _owns_project(self, project_id: str, owner_id: UUID) -> bool:
        project = self._store.projects.get(project_id)
        return project is not None and project.owner_id == owner_id and project.deleted_at is None

    async def get_snapshot(
        self, project_id: str, owner_id: UUID
    ) -> tuple[list[ProjectDatabase], list[DataCollection], list[DataRecord]] | None:
        if not self._owns_project(project_id, owner_id):
            return None
        databases = [
            item for item in self._store.databases.values() if item.project_id == project_id
        ]
        collections = [
            item for item in self._store.collections.values() if item.project_id == project_id
        ]
        records = [
            item
            for item in self._store.records.values()
            if item.project_id == project_id and self._scope_of(item.id) == "live"
        ]
        return (
            sorted(databases, key=lambda item: item.created_at),
            sorted(collections, key=lambda item: item.created_at),
            sorted(records, key=lambda item: item.created_at),
        )

    async def list_databases(self, project_id: str, owner_id: UUID) -> list[ProjectDatabase] | None:
        if not self._owns_project(project_id, owner_id):
            return None
        databases = [
            database
            for database in self._store.databases.values()
            if database.project_id == project_id
        ]
        return sorted(databases, key=lambda database: database.created_at)

    async def get_database(
        self, project_id: str, database_id: str, owner_id: UUID
    ) -> ProjectDatabase | None:
        database = self._store.databases.get(database_id)
        if database is None or database.project_id != project_id:
            return None
        return database

    async def create_database(
        self, project_id: str, owner_id: UUID, *, database_id: str, name: str
    ) -> ProjectDatabase:
        now = datetime.now(UTC)
        database = ProjectDatabase(
            id=database_id,
            project_id=project_id,
            name=name,
            created_at=now,
            updated_at=now,
        )
        self._store.databases[database_id] = database
        return database

    async def update_database(
        self, project_id: str, database_id: str, owner_id: UUID, name: str
    ) -> ProjectDatabase:
        database = await self.get_database(project_id, database_id, owner_id)
        if database is None:
            raise AppDataNotFoundError("The database was not found.")
        updated = ProjectDatabase(
            id=database.id,
            project_id=database.project_id,
            name=name,
            created_at=database.created_at,
            updated_at=datetime.now(UTC),
        )
        self._store.databases[database_id] = updated
        return updated

    async def delete_database(self, project_id: str, database_id: str, owner_id: UUID) -> bool:
        database = await self.get_database(project_id, database_id, owner_id)
        if database is None:
            return False
        collection_ids = [
            collection.id
            for collection in self._store.collections.values()
            if collection.project_id == project_id and collection.database_id == database_id
        ]
        for collection_id in collection_ids:
            await self.delete_collection(project_id, collection_id, owner_id)
        self._store.databases.pop(database_id, None)
        return True

    async def list_collections(
        self, project_id: str, owner_id: UUID, database_id: str | None = None
    ) -> list[DataCollection] | None:
        if not self._owns_project(project_id, owner_id):
            return None
        collections = [
            collection
            for collection in self._store.collections.values()
            if collection.project_id == project_id
            and (database_id is None or collection.database_id == database_id)
        ]
        return sorted(collections, key=lambda collection: collection.created_at)

    async def get_collection(
        self, project_id: str, collection_id: str, owner_id: UUID
    ) -> DataCollection | None:
        collection = self._store.collections.get(collection_id)
        if collection is None or collection.project_id != project_id:
            return None
        return collection

    async def create_collection(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        collection_id: str,
        database_id: str | None,
        name: str,
        fields: list[DataField],
        identifier: RecordIdentifier | None,
    ) -> DataCollection:
        resolved_database_id = database_id
        if resolved_database_id is None:
            databases = await self.list_databases(project_id, owner_id)
            resolved_database_id = databases[0].id if databases else None
        if resolved_database_id is None:
            raise AppDataNotFoundError("Create a database before adding collections.")
        database = await self.get_database(project_id, resolved_database_id, owner_id)
        if database is None:
            raise AppDataNotFoundError("The database was not found.")
        now = datetime.now(UTC)
        collection = DataCollection(
            id=collection_id,
            project_id=project_id,
            database_id=resolved_database_id,
            name=name,
            fields=tuple(fields),
            identifier=identifier,
            created_at=now,
            updated_at=now,
        )
        self._store.collections[collection_id] = collection
        return collection

    async def update_collection(
        self,
        project_id: str,
        collection_id: str,
        owner_id: UUID,
        *,
        name: str,
        fields: list[DataField],
        identifier: RecordIdentifier | None,
    ) -> DataCollection:
        collection = await self.get_collection(project_id, collection_id, owner_id)
        if collection is None:
            raise AppDataNotFoundError("The collection was not found.")
        now = datetime.now(UTC)
        updated = DataCollection(
            id=collection.id,
            project_id=collection.project_id,
            database_id=collection.database_id,
            name=name,
            fields=tuple(fields),
            identifier=identifier,
            created_at=collection.created_at,
            updated_at=now,
        )
        self._store.collections[collection_id] = updated
        retained = {field.id for field in fields}
        for record in list(self._store.records.values()):
            if record.project_id != project_id or record.collection_id != collection_id:
                continue
            self._store.records[record.id] = DataRecord(
                id=record.id,
                project_id=record.project_id,
                collection_id=record.collection_id,
                values={
                    field_id: value
                    for field_id, value in record.values.items()
                    if field_id in retained
                },
                created_at=record.created_at,
                updated_at=now,
            )
        return updated

    async def delete_collection(self, project_id: str, collection_id: str, owner_id: UUID) -> bool:
        collection = await self.get_collection(project_id, collection_id, owner_id)
        if collection is None:
            return False
        for record_id in [
            record.id
            for record in self._store.records.values()
            if record.project_id == project_id and record.collection_id == collection_id
        ]:
            self._store.records.pop(record_id, None)
            self._store.record_scopes.pop(record_id, None)
        self._store.collections.pop(collection_id, None)
        return True

    async def list_records(
        self,
        project_id: str,
        collection_id: str,
        owner_id: UUID,
        *,
        scope: str = "live",
    ) -> list[DataRecord]:
        collection = await self.get_collection(project_id, collection_id, owner_id)
        if collection is None:
            raise AppDataNotFoundError("The collection was not found.")
        records = [
            record
            for record in self._store.records.values()
            if record.project_id == project_id
            and record.collection_id == collection_id
            and self._scope_of(record.id) == scope
        ]
        return sorted(records, key=lambda record: record.created_at)

    async def get_record(
        self,
        project_id: str,
        collection_id: str,
        record_id: str,
        owner_id: UUID,
        *,
        scope: str = "live",
    ) -> DataRecord | None:
        record = self._store.records.get(record_id)
        if (
            record is None
            or record.project_id != project_id
            or record.collection_id != collection_id
            or self._scope_of(record.id) != scope
        ):
            return None
        return record

    async def create_record(
        self,
        project_id: str,
        collection_id: str,
        owner_id: UUID,
        *,
        record_id: str,
        values: dict[str, DataValue],
        scope: str = "live",
    ) -> DataRecord:
        collection = await self.get_collection(project_id, collection_id, owner_id)
        if collection is None:
            raise AppDataNotFoundError("The collection was not found.")
        now = datetime.now(UTC)
        record = DataRecord(
            id=record_id,
            project_id=project_id,
            collection_id=collection_id,
            values=dict(values),
            created_at=now,
            updated_at=now,
        )
        self._store.records[record_id] = record
        self._store.record_scopes[record_id] = scope
        return record

    async def update_record(
        self,
        project_id: str,
        collection_id: str,
        record_id: str,
        owner_id: UUID,
        *,
        values: dict[str, DataValue],
        scope: str = "live",
    ) -> DataRecord:
        record = await self.get_record(project_id, collection_id, record_id, owner_id, scope=scope)
        if record is None:
            raise AppDataNotFoundError("The record was not found.")
        updated = DataRecord(
            id=record.id,
            project_id=record.project_id,
            collection_id=record.collection_id,
            values=dict(values),
            created_at=record.created_at,
            updated_at=datetime.now(UTC),
        )
        self._store.records[record_id] = updated
        self._store.record_scopes[record_id] = scope
        return updated

    async def delete_record(
        self,
        project_id: str,
        collection_id: str,
        record_id: str,
        owner_id: UUID,
        *,
        scope: str = "live",
    ) -> bool:
        record = await self.get_record(project_id, collection_id, record_id, owner_id, scope=scope)
        if record is None:
            return False
        self._store.records.pop(record_id, None)
        self._store.record_scopes.pop(record_id, None)
        return True

    async def copy_records_to_scope(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        source_scope: str,
        target_scope: str,
        limit: int,
    ) -> int:
        if not self._owns_project(project_id, owner_id):
            return 0
        existing = [
            record
            for record in self._store.records.values()
            if record.project_id == project_id and self._scope_of(record.id) == target_scope
        ]
        if existing:
            return 0
        source = sorted(
            (
                record
                for record in self._store.records.values()
                if record.project_id == project_id and self._scope_of(record.id) == source_scope
            ),
            key=lambda record: record.created_at,
        )
        if len(source) > limit:
            raise RuntimePreviewDataTooLargeError(details={"limit": limit})
        now = datetime.now(UTC)
        for record in source:
            digest = hashlib.sha256(f"{target_scope}:{record.id}".encode()).hexdigest()[:24]
            copied_id = f"record_preview_{digest}"
            self._store.records[copied_id] = DataRecord(
                id=copied_id,
                project_id=record.project_id,
                collection_id=record.collection_id,
                values=dict(record.values),
                created_at=now,
                updated_at=now,
            )
            self._store.record_scopes[copied_id] = target_scope
        return len(source)

    async def clear_records_scope(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        scope: str,
    ) -> int:
        if scope == "live":
            raise ValueError("Live records cannot be cleared through the preview sandbox.")
        if not self._owns_project(project_id, owner_id):
            return 0
        removed = [
            record_id
            for record_id, record in self._store.records.items()
            if record.project_id == project_id and self._scope_of(record_id) == scope
        ]
        for record_id in removed:
            self._store.records.pop(record_id, None)
            self._store.record_scopes.pop(record_id, None)
        return len(removed)

    def _scope_of(self, record_id: str) -> str:
        return self._store.record_scopes.get(record_id, "live")


class InMemoryProjectProvisioner:
    def __init__(
        self,
        store: InMemoryProjectStore,
        projects: InMemoryProjectRepository,
        app_data: InMemoryAppDataRepository,
    ) -> None:
        self._store = store
        self._projects = projects
        self._app_data = app_data

    async def create(
        self,
        *,
        project: Project,
        databases: list[ProjectDatabase],
        collections: list[DataCollection],
        records: list[DataRecord],
    ) -> Project:
        if project.id in self._store.projects:
            raise ProjectAlreadyExistsError()
        database_ids = {database.id for database in databases}
        collection_ids = {collection.id for collection in collections}
        if database_ids & self._store.databases.keys():
            raise ProjectAlreadyExistsError("A database identifier already exists.")
        if collection_ids & self._store.collections.keys():
            raise ProjectAlreadyExistsError("A collection identifier already exists.")
        if {record.id for record in records} & self._store.records.keys():
            raise ProjectAlreadyExistsError("A record identifier already exists.")

        await self._projects.create(project)
        for database in databases:
            await self._app_data.create_database(
                database.project_id,
                project.owner_id,
                database_id=database.id,
                name=database.name,
            )
            self._store.databases[database.id] = database
        for collection in collections:
            await self._app_data.create_collection(
                collection.project_id,
                project.owner_id,
                collection_id=collection.id,
                database_id=collection.database_id,
                name=collection.name,
                fields=list(collection.fields),
                identifier=collection.identifier,
            )
            self._store.collections[collection.id] = collection
        for record in records:
            await self._app_data.create_record(
                record.project_id,
                record.collection_id,
                project.owner_id,
                record_id=record.id,
                values=dict(record.values),
            )
            self._store.records[record.id] = record
        return project
