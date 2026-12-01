"""SQLAlchemy deployment persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.deployment import (
    Deployment,
    DeploymentProviderName,
    DeploymentTarget,
)
from app.infrastructure.persistence.models import DeploymentModel, DeploymentTargetModel


class SqlAlchemyDeploymentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for_project(self, owner_id: UUID, project_id: str) -> list[Deployment]:
        models = (
            (
                await self._session.execute(
                    select(DeploymentModel)
                    .where(
                        DeploymentModel.owner_id == owner_id,
                        DeploymentModel.project_id == project_id,
                    )
                    .order_by(DeploymentModel.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_to_deployment(model) for model in models]

    async def list_for_owner(self, owner_id: UUID) -> list[Deployment]:
        """Return one builder's deployment history across all projects.

        ``ix_deployments_owner_project_created`` starts with ``owner_id``, so
        this stays an owner-scoped index range scan rather than a table scan.
        """
        models = (
            (
                await self._session.execute(
                    select(DeploymentModel)
                    .where(DeploymentModel.owner_id == owner_id)
                    .order_by(DeploymentModel.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_to_deployment(model) for model in models]

    async def get(self, owner_id: UUID, project_id: str, deployment_id: str) -> Deployment | None:
        model = (
            await self._session.execute(
                select(DeploymentModel).where(
                    DeploymentModel.id == deployment_id,
                    DeploymentModel.owner_id == owner_id,
                    DeploymentModel.project_id == project_id,
                )
            )
        ).scalar_one_or_none()
        return _to_deployment(model) if model else None

    async def create(self, deployment: Deployment) -> Deployment:
        model = DeploymentModel(**_deployment_values(deployment))
        self._session.add(model)
        await self._session.commit()
        return _to_deployment(model)

    async def update(self, deployment: Deployment) -> Deployment:
        model = (
            await self._session.execute(
                select(DeploymentModel).where(
                    DeploymentModel.id == deployment.id,
                    DeploymentModel.owner_id == deployment.owner_id,
                    DeploymentModel.project_id == deployment.project_id,
                )
            )
        ).scalar_one_or_none()
        if model is None:
            return deployment
        for key, value in _deployment_values(deployment).items():
            setattr(model, key, value)
        await self._session.commit()
        return _to_deployment(model)

    async def get_target(
        self,
        owner_id: UUID,
        project_id: str,
        provider: DeploymentProviderName,
    ) -> DeploymentTarget | None:
        model = (
            await self._session.execute(
                select(DeploymentTargetModel).where(
                    DeploymentTargetModel.owner_id == owner_id,
                    DeploymentTargetModel.project_id == project_id,
                    DeploymentTargetModel.provider == provider,
                )
            )
        ).scalar_one_or_none()
        return _to_target(model) if model else None

    async def save_target(self, target: DeploymentTarget) -> DeploymentTarget:
        model = (
            await self._session.execute(
                select(DeploymentTargetModel).where(
                    DeploymentTargetModel.project_id == target.project_id,
                    DeploymentTargetModel.provider == target.provider,
                )
            )
        ).scalar_one_or_none()
        if model is None:
            model = DeploymentTargetModel(
                project_id=target.project_id,
                provider=target.provider,
                owner_id=target.owner_id,
                provider_target_id=target.provider_target_id,
                created_at=target.created_at,
                updated_at=target.updated_at,
            )
            self._session.add(model)
        else:
            model.owner_id = target.owner_id
            model.provider_target_id = target.provider_target_id
            model.updated_at = target.updated_at
        await self._session.commit()
        return _to_target(model)

    async def list_live_urls(self) -> list[str]:
        """Return the public URLs of successful deployments.

        Only these origins may make credentialed runtime calls such as
        passwordless sign-in and biometric enrollment.
        """
        rows = (
            await self._session.execute(
                select(DeploymentModel.url)
                .where(
                    DeploymentModel.status == "live",
                    DeploymentModel.url.is_not(None),
                )
                .order_by(DeploymentModel.created_at.desc())
                .limit(200)
            )
        ).scalars()
        return [url for url in rows if url]


def _deployment_values(deployment: Deployment) -> dict[str, object]:
    return {
        "id": deployment.id,
        "owner_id": deployment.owner_id,
        "project_id": deployment.project_id,
        "app_version_id": deployment.app_version_id,
        "environment": deployment.environment,
        "provider": deployment.provider,
        "status": deployment.status,
        "provider_deployment_id": deployment.provider_deployment_id,
        "provider_target_id": deployment.provider_target_id,
        "url": deployment.url,
        "error_code": deployment.error_code,
        "error_message": deployment.error_message,
        "created_at": deployment.created_at,
        "updated_at": deployment.updated_at,
        "completed_at": deployment.completed_at,
    }


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _to_deployment(model: DeploymentModel) -> Deployment:
    return Deployment(
        id=model.id,
        owner_id=model.owner_id,
        project_id=model.project_id,
        app_version_id=model.app_version_id,
        environment=model.environment,  # type: ignore[arg-type]
        provider=model.provider,  # type: ignore[arg-type]
        status=model.status,  # type: ignore[arg-type]
        provider_deployment_id=model.provider_deployment_id,
        provider_target_id=model.provider_target_id,
        url=model.url,
        error_code=model.error_code,
        error_message=model.error_message,
        created_at=_utc(model.created_at),
        updated_at=_utc(model.updated_at),
        completed_at=_utc(model.completed_at) if model.completed_at else None,
    )


def _to_target(model: DeploymentTargetModel) -> DeploymentTarget:
    return DeploymentTarget(
        owner_id=model.owner_id,
        project_id=model.project_id,
        provider=model.provider,  # type: ignore[arg-type]
        provider_target_id=model.provider_target_id,
        created_at=_utc(model.created_at),
        updated_at=_utc(model.updated_at),
    )
