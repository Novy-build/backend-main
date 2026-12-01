"""Project app-data use cases.

Ownership is verified through the project aggregate before any database,
collection, or record operation. All identifiers are backend-generated and all
writes are scoped to the authenticated builder.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from app.application.dto.app_data import (
    AppDataSnapshot,
    CreateCollectionCommand,
    CreateDatabaseCommand,
    RecordValuesCommand,
    RenameDatabaseCommand,
    UpdateCollectionCommand,
)
from app.application.ports.id_generator import IdGenerator
from app.application.projects.validation import (
    default_record_identifier_key,
    validate_fields,
    validate_record_identifier,
    validate_record_values,
)
from app.domain.entities.app_data import (
    DataCollection,
    DataField,
    DataRecord,
    ProjectDatabase,
    RecordIdentifier,
)
from app.domain.entities.project import Project
from app.domain.errors import AppDataNotFoundError, InvalidAppDataError, ProjectNotFoundError
from app.domain.repositories.app_data_repository import AppDataRepository
from app.domain.repositories.project_repository import ProjectRepository


class AppDataService:
    def __init__(
        self,
        *,
        projects: ProjectRepository,
        app_data: AppDataRepository,
        ids: IdGenerator,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._projects = projects
        self._app_data = app_data
        self._ids = ids
        self._now = now or (lambda: datetime.now(UTC))

    async def list_databases(self, owner_id: UUID, project_id: str) -> list[ProjectDatabase]:
        """List the project's databases.

        The repository resolves ownership in the same query it uses to read
        the rows, so this costs one database round trip instead of two.
        """
        databases = await self._app_data.list_databases(project_id, owner_id)
        if databases is None:
            raise ProjectNotFoundError()
        return databases

    async def get_database(
        self, owner_id: UUID, project_id: str, database_id: str
    ) -> ProjectDatabase:
        await self._require_project(owner_id, project_id)
        database = await self._app_data.get_database(project_id, database_id, owner_id)
        if database is None:
            raise AppDataNotFoundError("The database was not found.")
        return database

    async def create_database(
        self, owner_id: UUID, project_id: str, command: CreateDatabaseCommand
    ) -> ProjectDatabase:
        await self._require_project(owner_id, project_id)
        name = _normalize_name(command.name)
        return await self._app_data.create_database(
            project_id,
            owner_id,
            database_id=self._ids.new_id("database"),
            name=name,
        )

    async def rename_database(
        self,
        owner_id: UUID,
        project_id: str,
        database_id: str,
        command: RenameDatabaseCommand,
    ) -> ProjectDatabase:
        await self._require_project(owner_id, project_id)
        name = _normalize_name(command.name)
        return await self._app_data.update_database(project_id, database_id, owner_id, name)

    async def delete_database(self, owner_id: UUID, project_id: str, database_id: str) -> None:
        await self._require_project(owner_id, project_id)
        deleted = await self._app_data.delete_database(project_id, database_id, owner_id)
        if not deleted:
            raise AppDataNotFoundError("The database was not found.")

    async def list_collections(
        self,
        owner_id: UUID,
        project_id: str,
        database_id: str | None = None,
    ) -> list[DataCollection]:
        """List the project's collections without a separate ownership query."""
        collections = await self._app_data.list_collections(project_id, owner_id, database_id)
        if collections is None:
            raise ProjectNotFoundError()
        if database_id is not None:
            database = await self._app_data.get_database(project_id, database_id, owner_id)
            if database is None:
                raise AppDataNotFoundError("The database was not found.")
        return collections

    async def get_snapshot(self, owner_id: UUID, project_id: str) -> AppDataSnapshot:
        """Return the project's databases, collections, and records together.

        The editor loads all three when it opens, and asking for them one
        request at a time made every load wait for a chain of round trips.
        """
        stored = await self._app_data.get_snapshot(project_id, owner_id)
        if stored is None:
            raise ProjectNotFoundError()
        databases, collections, records = stored

        records_by_collection: dict[str, list[DataRecord]] = {
            collection.id: [] for collection in collections
        }
        for record in records:
            records_by_collection.setdefault(record.collection_id, []).append(record)

        return AppDataSnapshot(
            databases=databases,
            collections=collections,
            records_by_collection=records_by_collection,
        )

    async def get_collection(
        self, owner_id: UUID, project_id: str, collection_id: str
    ) -> DataCollection:
        await self._require_project(owner_id, project_id)
        collection = await self._app_data.get_collection(project_id, collection_id, owner_id)
        if collection is None:
            raise AppDataNotFoundError("The collection was not found.")
        return collection

    async def create_collection(
        self, owner_id: UUID, project_id: str, command: CreateCollectionCommand
    ) -> DataCollection:
        await self._require_project(owner_id, project_id)
        name = _normalize_name(command.name)
        _validate_schema(command.fields, command.identifier, name)
        if command.database_id is not None:
            database = await self._app_data.get_database(project_id, command.database_id, owner_id)
            if database is None:
                raise AppDataNotFoundError("The database was not found.")
        identifier = command.identifier or RecordIdentifier(key=default_record_identifier_key(name))
        validate_record_identifier(identifier, command.fields)
        return await self._app_data.create_collection(
            project_id,
            owner_id,
            collection_id=self._ids.new_id("collection"),
            database_id=command.database_id,
            name=name,
            fields=list(command.fields),
            identifier=identifier,
        )

    async def update_collection(
        self,
        owner_id: UUID,
        project_id: str,
        collection_id: str,
        command: UpdateCollectionCommand,
    ) -> DataCollection:
        await self._require_project(owner_id, project_id)
        existing = await self._app_data.get_collection(project_id, collection_id, owner_id)
        if existing is None:
            raise AppDataNotFoundError("The collection was not found.")
        name = _normalize_name(command.name)
        _validate_schema(command.fields, command.identifier, name)
        identifier = (
            command.identifier
            or existing.identifier
            or RecordIdentifier(key=default_record_identifier_key(name))
        )
        validate_record_identifier(identifier, command.fields)
        return await self._app_data.update_collection(
            project_id,
            collection_id,
            owner_id,
            name=name,
            fields=list(command.fields),
            identifier=identifier,
        )

    async def delete_collection(self, owner_id: UUID, project_id: str, collection_id: str) -> None:
        await self._require_project(owner_id, project_id)
        deleted = await self._app_data.delete_collection(project_id, collection_id, owner_id)
        if not deleted:
            raise AppDataNotFoundError("The collection was not found.")

    async def list_records(
        self, owner_id: UUID, project_id: str, collection_id: str
    ) -> list[DataRecord]:
        await self._require_project(owner_id, project_id)
        return await self._app_data.list_records(project_id, collection_id, owner_id)

    async def get_record(
        self, owner_id: UUID, project_id: str, collection_id: str, record_id: str
    ) -> DataRecord:
        await self._require_project(owner_id, project_id)
        record = await self._app_data.get_record(project_id, collection_id, record_id, owner_id)
        if record is None:
            raise AppDataNotFoundError("The record was not found.")
        return record

    async def create_record(
        self,
        owner_id: UUID,
        project_id: str,
        collection_id: str,
        command: RecordValuesCommand,
    ) -> DataRecord:
        await self._require_project(owner_id, project_id)
        collection = await self._app_data.get_collection(project_id, collection_id, owner_id)
        if collection is None:
            raise AppDataNotFoundError("The collection was not found.")
        validate_record_values(collection, command.values)
        return await self._app_data.create_record(
            project_id,
            collection_id,
            owner_id,
            record_id=self._ids.new_id("record"),
            values=dict(command.values),
        )

    async def update_record(
        self,
        owner_id: UUID,
        project_id: str,
        collection_id: str,
        record_id: str,
        command: RecordValuesCommand,
    ) -> DataRecord:
        await self._require_project(owner_id, project_id)
        collection = await self._app_data.get_collection(project_id, collection_id, owner_id)
        if collection is None:
            raise AppDataNotFoundError("The collection was not found.")
        validate_record_values(collection, command.values)
        return await self._app_data.update_record(
            project_id,
            collection_id,
            record_id,
            owner_id,
            values=dict(command.values),
        )

    async def delete_record(
        self,
        owner_id: UUID,
        project_id: str,
        collection_id: str,
        record_id: str,
    ) -> None:
        await self._require_project(owner_id, project_id)
        deleted = await self._app_data.delete_record(project_id, collection_id, record_id, owner_id)
        if not deleted:
            raise AppDataNotFoundError("The record was not found.")

    async def _require_project(self, owner_id: UUID, project_id: str) -> Project:
        project = await self._projects.get(project_id, owner_id)
        if project is None:
            raise ProjectNotFoundError()
        return project


def _normalize_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise InvalidAppDataError(
            details={"issues": [{"path": "name", "message": "Enter a name."}]}
        )
    if len(name) > 200:
        raise InvalidAppDataError(
            details={
                "issues": [{"path": "name", "message": "Names must be 200 characters or fewer."}]
            }
        )
    return name


def _validate_schema(
    fields: list[DataField],
    identifier: RecordIdentifier | None,
    name: str,
) -> None:
    if len(fields) > 200:
        raise InvalidAppDataError(
            details={
                "issues": [
                    {
                        "path": "fields",
                        "message": "Collections may contain at most 200 fields.",
                    }
                ]
            }
        )
    validate_fields(fields)
    resolved = identifier or RecordIdentifier(key=default_record_identifier_key(name))
    validate_record_identifier(resolved, fields)
