"""Atomic SQLAlchemy project provisioning.

The project row and every starter database, collection, and record are written
through one session and committed exactly once. A failure leaves no partial
project behind.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.app_data import DataCollection, DataRecord, ProjectDatabase
from app.domain.entities.project import Project
from app.domain.errors import ProjectAlreadyExistsError
from app.infrastructure.persistence.app_data_repository import (
    _field_to_json,
    _identifier_to_json,
)
from app.infrastructure.persistence.models import (
    DataCollectionModel,
    DataRecordModel,
    ProjectDatabaseModel,
    ProjectModel,
)


class SqlAlchemyProjectProvisioner:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        project: Project,
        databases: list[ProjectDatabase],
        collections: list[DataCollection],
        records: list[DataRecord],
    ) -> Project:
        try:
            await self._write(project, databases, collections, records)
        except IntegrityError as exc:
            await self._session.rollback()
            # Only a duplicated project identifier is a conflict. Any other
            # integrity failure is a real defect and must not be reported as
            # "already exists".
            existing = await self._session.execute(
                select(ProjectModel.id).where(ProjectModel.id == project.id)
            )
            if existing.scalar_one_or_none() is None:
                raise
            raise ProjectAlreadyExistsError() from exc
        return project

    async def _write(
        self,
        project: Project,
        databases: list[ProjectDatabase],
        collections: list[DataCollection],
        records: list[DataRecord],
    ) -> None:
        self._session.add(
            ProjectModel(
                id=project.id,
                owner_id=project.owner_id,
                name=project.name,
                project_type=project.project_type,
                schema_version=project.schema_version,
                document=project.document,
                revision=project.revision,
                created_at=project.created_at,
                updated_at=project.updated_at,
                deleted_at=project.deleted_at,
                imported_at=project.imported_at,
            )
        )
        # The project, database, collection, and record models have no ORM
        # relationships, so the unit of work cannot infer that a child row
        # depends on its parent. It may therefore flush a record before the
        # collection it references, which PostgreSQL rejects with a foreign
        # key violation. Flushing each level explicitly keeps the write order
        # correct on every database.
        await self._session.flush()
        for database in databases:
            self._session.add(
                ProjectDatabaseModel(
                    id=database.id,
                    project_id=database.project_id,
                    name=database.name,
                    created_at=database.created_at,
                    updated_at=database.updated_at,
                )
            )
        await self._session.flush()
        for collection in collections:
            self._session.add(
                DataCollectionModel(
                    id=collection.id,
                    project_id=collection.project_id,
                    database_id=collection.database_id,
                    name=collection.name,
                    fields=[_field_to_json(field) for field in collection.fields],
                    identifier=_identifier_to_json(collection.identifier),
                    created_at=collection.created_at,
                    updated_at=collection.updated_at,
                )
            )
        await self._session.flush()
        for record in records:
            self._session.add(
                DataRecordModel(
                    id=record.id,
                    project_id=record.project_id,
                    collection_id=record.collection_id,
                    values=dict(record.values),
                    created_at=record.created_at,
                    updated_at=record.updated_at,
                )
            )
        await self._session.commit()
