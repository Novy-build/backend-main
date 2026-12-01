"""SQLAlchemy persistence for immutable generated-application versions."""

from __future__ import annotations

from datetime import UTC

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.app_version import AppVersion
from app.infrastructure.persistence.models import AppVersionModel


class SqlAlchemyAppVersionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, app_id: str) -> AppVersion | None:
        model = (
            await self._session.execute(select(AppVersionModel).where(AppVersionModel.id == app_id))
        ).scalar_one_or_none()
        return _to_entity(model) if model else None

    async def create(self, version: AppVersion) -> AppVersion:
        existing = await self.get(version.id)
        if existing is not None:
            return existing
        model = AppVersionModel(
            id=version.id,
            owner_id=version.owner_id,
            project_id=version.project_id,
            manifest=version.manifest,
            data_scope=version.data_scope,
            created_at=version.created_at,
        )
        self._session.add(model)
        await self._session.commit()
        return _to_entity(model)


def _to_entity(model: AppVersionModel) -> AppVersion:
    created_at = model.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    else:
        created_at = created_at.astimezone(UTC)
    return AppVersion(
        id=model.id,
        owner_id=model.owner_id,
        project_id=model.project_id,
        manifest=dict(model.manifest),
        created_at=created_at,
        data_scope=model.data_scope,
    )
