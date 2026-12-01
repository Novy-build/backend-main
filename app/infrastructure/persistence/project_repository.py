"""SQLAlchemy project repository."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.project import Project
from app.domain.errors import (
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
    StaleProjectRevisionError,
)
from app.infrastructure.persistence.models import (
    DataCollectionModel,
    DataRecordModel,
    ProjectDatabaseModel,
    ProjectModel,
)


class SqlAlchemyProjectRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_by_owner(self, owner_id: UUID) -> list[Project]:
        statement = (
            select(ProjectModel)
            .where(ProjectModel.owner_id == owner_id, ProjectModel.deleted_at.is_(None))
            .order_by(ProjectModel.updated_at.desc())
        )
        models = (await self._session.execute(statement)).scalars().all()
        return [self._to_entity(model) for model in models]

    async def get(self, project_id: str, owner_id: UUID) -> Project | None:
        statement = select(ProjectModel).where(
            ProjectModel.id == project_id,
            ProjectModel.owner_id == owner_id,
            ProjectModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def exists(self, project_id: str) -> bool:
        statement = select(ProjectModel.id).where(ProjectModel.id == project_id)
        return (await self._session.execute(statement)).scalar_one_or_none() is not None

    async def create(self, project: Project) -> Project:
        model = ProjectModel(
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
        self._session.add(model)
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ProjectAlreadyExistsError() from exc
        return self._to_entity(model)

    async def update_document(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        document: dict[str, Any],
        schema_version: int,
        expected_revision: int,
    ) -> Project:
        now = datetime.now(UTC)
        document = {**document, "updatedAt": now.isoformat()}
        statement = (
            update(ProjectModel)
            .where(
                ProjectModel.id == project_id,
                ProjectModel.owner_id == owner_id,
                ProjectModel.deleted_at.is_(None),
                ProjectModel.revision == expected_revision,
            )
            .values(
                document=document,
                schema_version=schema_version,
                revision=ProjectModel.revision + 1,
                updated_at=now,
            )
        )
        result = await self._session.execute(statement)
        if result.rowcount == 0:  # type: ignore[attr-defined]
            await self._session.rollback()
            await self._raise_missing_or_stale(project_id, owner_id)
        await self._session.commit()
        project = await self.get(project_id, owner_id)
        assert project is not None
        return project

    async def rename(self, project_id: str, owner_id: UUID, name: str) -> Project:
        now = datetime.now(UTC)
        statement = select(ProjectModel).where(
            ProjectModel.id == project_id,
            ProjectModel.owner_id == owner_id,
            ProjectModel.deleted_at.is_(None),
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        if model is None:
            raise ProjectNotFoundError()
        model.name = name
        model.revision += 1
        model.updated_at = now
        document = dict(model.document)
        document["name"] = name
        document["updatedAt"] = now.isoformat()
        model.document = document
        await self._session.commit()
        return self._to_entity(model)

    async def delete(self, project_id: str, owner_id: UUID) -> bool:
        project = await self.get(project_id, owner_id)
        if project is None:
            return False
        await self._session.execute(
            delete(DataRecordModel).where(DataRecordModel.project_id == project_id)
        )
        await self._session.execute(
            delete(DataCollectionModel).where(DataCollectionModel.project_id == project_id)
        )
        await self._session.execute(
            delete(ProjectDatabaseModel).where(ProjectDatabaseModel.project_id == project_id)
        )
        await self._session.execute(
            delete(ProjectModel).where(
                ProjectModel.id == project_id,
                ProjectModel.owner_id == owner_id,
            )
        )
        await self._session.commit()
        return True

    async def _raise_missing_or_stale(self, project_id: str, owner_id: UUID) -> None:
        statement = select(ProjectModel.id).where(
            ProjectModel.id == project_id,
            ProjectModel.owner_id == owner_id,
            ProjectModel.deleted_at.is_(None),
        )
        if (await self._session.execute(statement)).scalar_one_or_none() is None:
            raise ProjectNotFoundError()
        raise StaleProjectRevisionError()

    @staticmethod
    def _to_entity(model: ProjectModel) -> Project:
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


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
