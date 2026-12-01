"""In-memory deployment persistence for development and isolated tests."""

from __future__ import annotations

from uuid import UUID

from app.domain.entities.deployment import Deployment, DeploymentProviderName, DeploymentTarget


class InMemoryDeploymentRepository:
    def __init__(self) -> None:
        self._deployments: dict[str, Deployment] = {}
        self._targets: dict[tuple[str, DeploymentProviderName], DeploymentTarget] = {}

    async def list_for_project(self, owner_id: UUID, project_id: str) -> list[Deployment]:
        deployments = [
            deployment
            for deployment in self._deployments.values()
            if deployment.owner_id == owner_id and deployment.project_id == project_id
        ]
        return sorted(deployments, key=lambda item: item.created_at, reverse=True)

    async def list_for_owner(self, owner_id: UUID) -> list[Deployment]:
        deployments = [
            deployment
            for deployment in self._deployments.values()
            if deployment.owner_id == owner_id
        ]
        return sorted(deployments, key=lambda item: item.created_at, reverse=True)

    async def get(self, owner_id: UUID, project_id: str, deployment_id: str) -> Deployment | None:
        deployment = self._deployments.get(deployment_id)
        if (
            deployment is None
            or deployment.owner_id != owner_id
            or deployment.project_id != project_id
        ):
            return None
        return deployment

    async def create(self, deployment: Deployment) -> Deployment:
        self._deployments[deployment.id] = deployment
        return deployment

    async def update(self, deployment: Deployment) -> Deployment:
        self._deployments[deployment.id] = deployment
        return deployment

    async def get_target(
        self,
        owner_id: UUID,
        project_id: str,
        provider: DeploymentProviderName,
    ) -> DeploymentTarget | None:
        target = self._targets.get((project_id, provider))
        return target if target and target.owner_id == owner_id else None

    async def save_target(self, target: DeploymentTarget) -> DeploymentTarget:
        self._targets[(target.project_id, target.provider)] = target
        return target

    async def list_live_urls(self) -> list[str]:
        return [
            deployment.url
            for deployment in self._deployments.values()
            if deployment.status == "live" and deployment.url
        ]
