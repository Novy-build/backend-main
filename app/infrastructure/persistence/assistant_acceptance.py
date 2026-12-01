"""Atomic SQLAlchemy persistence for accepted assistant proposals."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.assistant.compiler import CompiledCollection
from app.application.assistant.v2_seed import assistant_record_id, validate_seed_values
from app.domain.entities.app_data import DataValue
from app.domain.entities.project import Project
from app.domain.errors import (
    AssistantAcceptanceFailedError,
    InvalidAssistantProposalError,
    ProjectNotFoundError,
    StaleProjectRevisionError,
)
from app.infrastructure.persistence.models import (
    DataCollectionModel,
    DataRecordModel,
    ProjectDatabaseModel,
    ProjectModel,
)

logger = logging.getLogger(__name__)


class SqlAlchemyAssistantAcceptanceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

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
        try:
            return await self._accept(
                project_id=project_id,
                owner_id=owner_id,
                expected_revision=expected_revision,
                document=document,
                collections=collections,
                seed_records=seed_records,
            )
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.error(
                "assistant.acceptance.persistence_failed",
                extra={
                    "ctx_project_id": project_id,
                    "ctx_error_type": type(exc).__name__,
                },
            )
            raise AssistantAcceptanceFailedError() from exc

    async def _accept(
        self,
        *,
        project_id: str,
        owner_id: UUID,
        expected_revision: int,
        document: dict[str, Any],
        collections: tuple[CompiledCollection, ...],
        seed_records: Mapping[str, tuple[Mapping[str, DataValue], ...]] | None = None,
    ) -> Project:
        statement = (
            select(ProjectModel)
            .where(
                ProjectModel.id == project_id,
                ProjectModel.owner_id == owner_id,
                ProjectModel.deleted_at.is_(None),
            )
            .with_for_update()
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        if model is None:
            raise ProjectNotFoundError()
        if model.revision != expected_revision:
            raise StaleProjectRevisionError()

        collection_ids = [collection.id for collection in collections]
        if collection_ids:
            collision = (
                await self._session.execute(
                    select(DataCollectionModel.id)
                    .where(DataCollectionModel.id.in_(collection_ids))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if collision is not None:
                raise InvalidAssistantProposalError(
                    "This assistant proposal has already been applied. Generate a new proposal."
                )

        collection_by_key = {collection.key: collection for collection in collections}
        seed_rows: list[tuple[str, str, dict[str, DataValue]]] = []
        for collection_key, values_list in (seed_records or {}).items():
            collection = collection_by_key.get(collection_key)
            if collection is None:
                raise InvalidAssistantProposalError(
                    "Seed records reference a collection that is not part of this proposal."
                )
            field_map = {field.key: field for field in collection.fields}
            for index, values in enumerate(values_list):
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
                seed_rows.append(
                    (
                        assistant_record_id(project_id, collection.id, index, dict(values)),
                        collection.id,
                        dict(values),
                    )
                )
        if seed_rows:
            record_ids = [record_id for record_id, _, _ in seed_rows]
            collision = (
                await self._session.execute(
                    select(DataRecordModel.id).where(DataRecordModel.id.in_(record_ids)).limit(1)
                )
            ).scalar_one_or_none()
            if collision is not None:
                raise InvalidAssistantProposalError(
                    "This assistant proposal has already been applied. Generate a new proposal."
                )

        now = datetime.now(UTC)
        database_id = await self._database_id(project_id)
        if collections and database_id is None:
            database_id = _assistant_database_id(project_id)
            self._session.add(
                ProjectDatabaseModel(
                    id=database_id,
                    project_id=project_id,
                    name="Assistant data",
                    created_at=now,
                    updated_at=now,
                )
            )
            # These models intentionally expose only foreign-key columns, not
            # ORM relationships. Flush the parent while the transaction remains
            # open so PostgreSQL always sees it before dependent collections.
            await self._session.flush()

        for collection in collections:
            assert database_id is not None
            self._session.add(
                DataCollectionModel(
                    id=collection.id,
                    project_id=project_id,
                    database_id=database_id,
                    name=collection.name,
                    fields=[
                        {
                            "id": field.id,
                            "key": field.key,
                            "label": field.label,
                            "type": field.type,
                            "required": field.required,
                        }
                        for field in collection.fields
                    ],
                    identifier={
                        "key": collection.identifier.key,
                        "type": collection.identifier.type,
                        "generation": collection.identifier.generation,
                    },
                    created_at=now,
                    updated_at=now,
                )
            )

        for record_id, collection_id, values in seed_rows:
            self._session.add(
                DataRecordModel(
                    id=record_id,
                    project_id=project_id,
                    collection_id=collection_id,
                    values=values,
                    scope="live",
                    created_at=now,
                    updated_at=now,
                )
            )

        stored_document = {**document, "updatedAt": now.isoformat()}
        model.document = stored_document
        model.schema_version = 13
        model.revision += 1
        model.updated_at = now
        await self._session.commit()
        return Project(
            id=model.id,
            owner_id=model.owner_id,
            name=model.name,
            project_type=cast(Literal["app", "website"], model.project_type),
            schema_version=model.schema_version,
            document=dict(model.document),
            revision=model.revision,
            created_at=_as_utc(model.created_at),
            updated_at=_as_utc(model.updated_at),
            deleted_at=_as_utc(model.deleted_at) if model.deleted_at else None,
            imported_at=_as_utc(model.imported_at) if model.imported_at else None,
        )

    async def _database_id(self, project_id: str) -> str | None:
        statement = (
            select(ProjectDatabaseModel.id)
            .where(ProjectDatabaseModel.project_id == project_id)
            .order_by(ProjectDatabaseModel.created_at.asc())
            .limit(1)
        )
        return (await self._session.execute(statement)).scalar_one_or_none()


def _assistant_database_id(project_id: str) -> str:
    digest = hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:20]
    return f"assistant_database_{digest}"


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
