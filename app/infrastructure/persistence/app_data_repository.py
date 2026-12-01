"""SQLAlchemy project app-data repository.

Every query is scoped through the owning project so a builder can never read
or mutate another builder's databases, collections, or records.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, String, delete, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.app_data import (
    DataCollection,
    DataField,
    DataRecord,
    DataValue,
    ProjectDatabase,
    RecordIdentifier,
)
from app.domain.errors import AppDataNotFoundError, RuntimePreviewDataTooLargeError
from app.infrastructure.persistence.models import (
    DataCollectionModel,
    DataRecordModel,
    JsonType,
    ProjectDatabaseModel,
    ProjectModel,
)


def _owned_projects(owner_id: UUID) -> Select[str]:
    return select(ProjectModel.id).where(
        ProjectModel.owner_id == owner_id,
        ProjectModel.deleted_at.is_(None),
    )


def _owned_project(project_id: str, owner_id: UUID) -> Select[str]:
    """The project id, but only when the caller owns it.

    Used as the driving table of a left join so a read can tell "this
    project has no rows" apart from "this project is not yours" without
    paying for a second round trip.
    """
    return select(ProjectModel.id).where(
        ProjectModel.id == project_id,
        ProjectModel.owner_id == owner_id,
        ProjectModel.deleted_at.is_(None),
    )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class SqlAlchemyAppDataRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_snapshot(
        self, project_id: str, owner_id: UUID
    ) -> tuple[list[ProjectDatabase], list[DataCollection], list[DataRecord]] | None:
        """Load the complete editor data panel with one database statement.

        A tagged UNION avoids a database/collection/record query waterfall.
        The project sentinel both performs the ownership check and preserves
        the distinction between an empty project and an inaccessible one.
        """
        empty_text = literal(None, type_=String)
        empty_json = literal(None, type_=JsonType)
        project_scope = select(
            literal("project").label("kind"),
            ProjectModel.id.label("id"),
            ProjectModel.id.label("project_id"),
            empty_text.label("database_id"),
            empty_text.label("collection_id"),
            ProjectModel.name.label("name"),
            empty_json.label("fields"),
            empty_json.label("identifier"),
            empty_json.label("values"),
            ProjectModel.created_at.label("created_at"),
            ProjectModel.updated_at.label("updated_at"),
        ).where(
            ProjectModel.id == project_id,
            ProjectModel.owner_id == owner_id,
            ProjectModel.deleted_at.is_(None),
        )
        databases = select(
            literal("database"),
            ProjectDatabaseModel.id,
            ProjectDatabaseModel.project_id,
            empty_text,
            empty_text,
            ProjectDatabaseModel.name,
            empty_json,
            empty_json,
            empty_json,
            ProjectDatabaseModel.created_at,
            ProjectDatabaseModel.updated_at,
        ).where(
            ProjectDatabaseModel.project_id == project_id,
            ProjectDatabaseModel.project_id.in_(_owned_projects(owner_id)),
        )
        collections = select(
            literal("collection"),
            DataCollectionModel.id,
            DataCollectionModel.project_id,
            DataCollectionModel.database_id,
            empty_text,
            DataCollectionModel.name,
            DataCollectionModel.fields,
            DataCollectionModel.identifier,
            empty_json,
            DataCollectionModel.created_at,
            DataCollectionModel.updated_at,
        ).where(
            DataCollectionModel.project_id == project_id,
            DataCollectionModel.project_id.in_(_owned_projects(owner_id)),
        )
        records = select(
            literal("record"),
            DataRecordModel.id,
            DataRecordModel.project_id,
            empty_text,
            DataRecordModel.collection_id,
            empty_text,
            empty_json,
            empty_json,
            DataRecordModel.values,
            DataRecordModel.created_at,
            DataRecordModel.updated_at,
        ).where(
            DataRecordModel.project_id == project_id,
            DataRecordModel.project_id.in_(_owned_projects(owner_id)),
            DataRecordModel.scope == "live",
        )

        snapshot_query: Any = union_all(project_scope, databases, collections, records)
        rows = (await self._session.execute(snapshot_query)).mappings().all()
        if not rows:
            return None

        stored_databases: list[ProjectDatabase] = []
        stored_collections: list[DataCollection] = []
        stored_records: list[DataRecord] = []
        for row in rows:
            if row["kind"] == "database":
                stored_databases.append(
                    ProjectDatabase(
                        id=row["id"],
                        project_id=row["project_id"],
                        name=row["name"],
                        created_at=_as_utc(row["created_at"]),
                        updated_at=_as_utc(row["updated_at"]),
                    )
                )
            elif row["kind"] == "collection":
                stored_collections.append(
                    DataCollection(
                        id=row["id"],
                        project_id=row["project_id"],
                        database_id=row["database_id"],
                        name=row["name"],
                        fields=tuple(_field_from_json(item) for item in row["fields"]),
                        identifier=_identifier_from_json(row["identifier"]),
                        created_at=_as_utc(row["created_at"]),
                        updated_at=_as_utc(row["updated_at"]),
                    )
                )
            elif row["kind"] == "record":
                stored_records.append(
                    DataRecord(
                        id=row["id"],
                        project_id=row["project_id"],
                        collection_id=row["collection_id"],
                        values=dict(row["values"]),
                        created_at=_as_utc(row["created_at"]),
                        updated_at=_as_utc(row["updated_at"]),
                    )
                )

        stored_databases.sort(key=lambda item: item.created_at)
        stored_collections.sort(key=lambda item: item.created_at)
        stored_records.sort(key=lambda item: item.created_at)
        return stored_databases, stored_collections, stored_records

    async def list_databases(self, project_id: str, owner_id: UUID) -> list[ProjectDatabase] | None:
        """Return the project's databases, or ``None`` when it is not accessible.

        The ownership check and the rows come from one query: the owned
        project drives a left join, so a caller without access gets no rows
        while the owner of an empty project gets a single empty row.
        """
        owned = _owned_project(project_id, owner_id).subquery()
        statement = (
            select(ProjectDatabaseModel)
            .select_from(
                owned.outerjoin(
                    ProjectDatabaseModel,
                    ProjectDatabaseModel.project_id == owned.c.id,
                )
            )
            .order_by(ProjectDatabaseModel.created_at.asc())
        )
        rows = (await self._session.execute(statement)).all()
        if not rows:
            return None
        models = [row[0] for row in rows if row[0] is not None and row[0].id is not None]
        return [_database_to_entity(model) for model in models]

    async def get_database(
        self, project_id: str, database_id: str, owner_id: UUID
    ) -> ProjectDatabase | None:
        statement = select(ProjectDatabaseModel).where(
            ProjectDatabaseModel.id == database_id,
            ProjectDatabaseModel.project_id == project_id,
            ProjectDatabaseModel.project_id.in_(_owned_projects(owner_id)),
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        return _database_to_entity(model) if model else None

    async def create_database(
        self, project_id: str, owner_id: UUID, *, database_id: str, name: str
    ) -> ProjectDatabase:
        del owner_id
        now = datetime.now(UTC)
        model = ProjectDatabaseModel(
            id=database_id,
            project_id=project_id,
            name=name,
            created_at=now,
            updated_at=now,
        )
        self._session.add(model)
        await self._session.commit()
        return _database_to_entity(model)

    async def update_database(
        self, project_id: str, database_id: str, owner_id: UUID, name: str
    ) -> ProjectDatabase:
        statement = select(ProjectDatabaseModel).where(
            ProjectDatabaseModel.id == database_id,
            ProjectDatabaseModel.project_id == project_id,
            ProjectDatabaseModel.project_id.in_(_owned_projects(owner_id)),
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        if model is None:
            raise AppDataNotFoundError("The database was not found.")
        model.name = name
        model.updated_at = datetime.now(UTC)
        await self._session.commit()
        return _database_to_entity(model)

    async def delete_database(self, project_id: str, database_id: str, owner_id: UUID) -> bool:
        database = await self.get_database(project_id, database_id, owner_id)
        if database is None:
            return False
        collection_ids = select(DataCollectionModel.id).where(
            DataCollectionModel.database_id == database_id,
            DataCollectionModel.project_id == project_id,
        )
        await self._session.execute(
            delete(DataRecordModel).where(
                DataRecordModel.project_id == project_id,
                DataRecordModel.collection_id.in_(collection_ids),
            )
        )
        await self._session.execute(
            delete(DataCollectionModel).where(
                DataCollectionModel.database_id == database_id,
                DataCollectionModel.project_id == project_id,
            )
        )
        await self._session.execute(
            delete(ProjectDatabaseModel).where(
                ProjectDatabaseModel.id == database_id,
                ProjectDatabaseModel.project_id == project_id,
            )
        )
        await self._session.commit()
        return True

    async def list_collections(
        self, project_id: str, owner_id: UUID, database_id: str | None = None
    ) -> list[DataCollection] | None:
        """Return the project's collections, or ``None`` when it is not accessible."""
        owned = _owned_project(project_id, owner_id).subquery()
        statement = (
            select(DataCollectionModel)
            .select_from(
                owned.outerjoin(
                    DataCollectionModel,
                    DataCollectionModel.project_id == owned.c.id,
                )
            )
            .order_by(DataCollectionModel.created_at.asc())
        )
        if database_id is not None:
            statement = statement.where(DataCollectionModel.database_id == database_id)
        rows = (await self._session.execute(statement)).all()
        if not rows:
            return None
        models = [row[0] for row in rows if row[0] is not None and row[0].id is not None]
        return [_collection_to_entity(model) for model in models]

    async def get_collection(
        self, project_id: str, collection_id: str, owner_id: UUID
    ) -> DataCollection | None:
        statement = select(DataCollectionModel).where(
            DataCollectionModel.id == collection_id,
            DataCollectionModel.project_id == project_id,
            DataCollectionModel.project_id.in_(_owned_projects(owner_id)),
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        return _collection_to_entity(model) if model else None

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
            statement = (
                select(ProjectDatabaseModel.id)
                .where(
                    ProjectDatabaseModel.project_id == project_id,
                    ProjectDatabaseModel.project_id.in_(_owned_projects(owner_id)),
                )
                .order_by(ProjectDatabaseModel.created_at.asc())
                .limit(1)
            )
            resolved_database_id = (await self._session.execute(statement)).scalar_one_or_none()
        if resolved_database_id is None:
            raise AppDataNotFoundError("Create a database before adding collections.")
        database = await self.get_database(project_id, resolved_database_id, owner_id)
        if database is None:
            raise AppDataNotFoundError("The database was not found.")

        now = datetime.now(UTC)
        model = DataCollectionModel(
            id=collection_id,
            project_id=project_id,
            database_id=resolved_database_id,
            name=name,
            fields=[_field_to_json(field) for field in fields],
            identifier=_identifier_to_json(identifier),
            created_at=now,
            updated_at=now,
        )
        self._session.add(model)
        await self._session.commit()
        return _collection_to_entity(model)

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
        statement = select(DataCollectionModel).where(DataCollectionModel.id == collection_id)
        model = (await self._session.execute(statement)).scalar_one()
        model.name = name
        model.fields = [_field_to_json(field) for field in fields]
        model.identifier = _identifier_to_json(identifier)
        model.updated_at = datetime.now(UTC)

        retained = {field.id for field in fields}
        record_statement = select(DataRecordModel).where(
            DataRecordModel.project_id == project_id,
            DataRecordModel.collection_id == collection_id,
        )
        records = (await self._session.execute(record_statement)).scalars().all()
        for record in records:
            filtered = {
                field_id: value for field_id, value in record.values.items() if field_id in retained
            }
            if filtered != record.values:
                record.values = filtered
                record.updated_at = model.updated_at

        await self._session.commit()
        return _collection_to_entity(model)

    async def delete_collection(self, project_id: str, collection_id: str, owner_id: UUID) -> bool:
        collection = await self.get_collection(project_id, collection_id, owner_id)
        if collection is None:
            return False
        await self._session.execute(
            delete(DataRecordModel).where(
                DataRecordModel.project_id == project_id,
                DataRecordModel.collection_id == collection_id,
            )
        )
        await self._session.execute(
            delete(DataCollectionModel).where(
                DataCollectionModel.id == collection_id,
                DataCollectionModel.project_id == project_id,
            )
        )
        await self._session.commit()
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
        statement = (
            select(DataRecordModel)
            .where(
                DataRecordModel.project_id == project_id,
                DataRecordModel.collection_id == collection_id,
                DataRecordModel.scope == scope,
            )
            .order_by(DataRecordModel.created_at.asc())
        )
        models = (await self._session.execute(statement)).scalars().all()
        return [_record_to_entity(model) for model in models]

    async def get_record(
        self,
        project_id: str,
        collection_id: str,
        record_id: str,
        owner_id: UUID,
        *,
        scope: str = "live",
    ) -> DataRecord | None:
        statement = select(DataRecordModel).where(
            DataRecordModel.id == record_id,
            DataRecordModel.project_id == project_id,
            DataRecordModel.collection_id == collection_id,
            DataRecordModel.scope == scope,
            DataRecordModel.project_id.in_(_owned_projects(owner_id)),
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        return _record_to_entity(model) if model else None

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
        model = DataRecordModel(
            id=record_id,
            project_id=project_id,
            collection_id=collection_id,
            values=dict(values),
            scope=scope,
            created_at=now,
            updated_at=now,
        )
        self._session.add(model)
        await self._session.commit()
        return _record_to_entity(model)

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
        statement = select(DataRecordModel).where(
            DataRecordModel.id == record_id,
            DataRecordModel.project_id == project_id,
            DataRecordModel.collection_id == collection_id,
            DataRecordModel.scope == scope,
            DataRecordModel.project_id.in_(_owned_projects(owner_id)),
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        if model is None:
            raise AppDataNotFoundError("The record was not found.")
        model.values = dict(values)
        model.updated_at = datetime.now(UTC)
        await self._session.commit()
        return _record_to_entity(model)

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
        await self._session.execute(
            delete(DataRecordModel).where(
                DataRecordModel.id == record_id,
                DataRecordModel.project_id == project_id,
                DataRecordModel.collection_id == collection_id,
                DataRecordModel.scope == scope,
            )
        )
        await self._session.commit()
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
        """Copy live records into an isolated sandbox scope exactly once.

        Preview runs must start from the same data the builder sees without
        mutating it. Copying is idempotent: once the target scope holds any
        record for the project, nothing is copied again so sandbox edits and
        deletions survive a new preview version.
        """
        existing = await self._session.scalar(
            select(func.count())
            .select_from(DataRecordModel)
            .where(
                DataRecordModel.project_id == project_id,
                DataRecordModel.scope == target_scope,
                DataRecordModel.project_id.in_(_owned_projects(owner_id)),
            )
        )
        if existing:
            return 0
        statement = (
            select(DataRecordModel)
            .where(
                DataRecordModel.project_id == project_id,
                DataRecordModel.scope == source_scope,
                DataRecordModel.project_id.in_(_owned_projects(owner_id)),
            )
            .order_by(DataRecordModel.created_at.asc())
            .limit(limit + 1)
        )
        source = (await self._session.execute(statement)).scalars().all()
        if len(source) > limit:
            raise RuntimePreviewDataTooLargeError(details={"limit": limit})
        now = datetime.now(UTC)
        for record in source:
            digest = hashlib.sha256(f"{target_scope}:{record.id}".encode()).hexdigest()[:24]
            self._session.add(
                DataRecordModel(
                    id=f"record_preview_{digest}",
                    project_id=record.project_id,
                    collection_id=record.collection_id,
                    values=dict(record.values),
                    scope=target_scope,
                    created_at=now,
                    updated_at=now,
                )
            )
        if source:
            await self._session.commit()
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
        owned = await self._session.scalar(_owned_project(project_id, owner_id))
        if owned is None:
            return 0
        result = await self._session.execute(
            delete(DataRecordModel).where(
                DataRecordModel.project_id == project_id,
                DataRecordModel.scope == scope,
            )
        )
        await self._session.commit()
        return int(getattr(result, "rowcount", 0) or 0)


def _database_to_entity(model: ProjectDatabaseModel) -> ProjectDatabase:
    return ProjectDatabase(
        id=model.id,
        project_id=model.project_id,
        name=model.name,
        created_at=_as_utc(model.created_at),
        updated_at=_as_utc(model.updated_at),
    )


def _collection_to_entity(model: DataCollectionModel) -> DataCollection:
    return DataCollection(
        id=model.id,
        project_id=model.project_id,
        database_id=model.database_id,
        name=model.name,
        fields=tuple(_field_from_json(item) for item in model.fields),
        identifier=_identifier_from_json(model.identifier),
        created_at=_as_utc(model.created_at),
        updated_at=_as_utc(model.updated_at),
    )


def _record_to_entity(model: DataRecordModel) -> DataRecord:
    return DataRecord(
        id=model.id,
        project_id=model.project_id,
        collection_id=model.collection_id,
        values=dict(model.values),
        created_at=_as_utc(model.created_at),
        updated_at=_as_utc(model.updated_at),
    )


def _field_to_json(field: DataField) -> dict[str, Any]:
    return {
        "id": field.id,
        "key": field.key,
        "label": field.label,
        "type": field.type,
        "required": field.required,
    }


def _field_from_json(payload: dict[str, Any]) -> DataField:
    return DataField(
        id=str(payload["id"]),
        key=str(payload["key"]),
        label=str(payload.get("label", "")),
        type=payload["type"],
        required=bool(payload.get("required", False)),
    )


def _identifier_to_json(identifier: RecordIdentifier | None) -> dict[str, Any] | None:
    if identifier is None:
        return None
    return {
        "key": identifier.key,
        "type": identifier.type,
        "generation": identifier.generation,
    }


def _identifier_from_json(payload: dict[str, Any] | None) -> RecordIdentifier | None:
    if payload is None:
        return None
    return RecordIdentifier(
        key=str(payload["key"]),
        type=payload.get("type", "string"),
        generation=payload.get("generation", "backend"),
    )
