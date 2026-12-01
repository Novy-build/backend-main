"""Persistence boundary for deployments and provider targets."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.domain.entities.deployment import Deployment, DeploymentProviderName, DeploymentTarget


class DeploymentRepository(Protocol):
    async def list_for_project(self, owner_id: UUID, project_id: str) -> list[Deployment]: ...

    async def list_for_owner(self, owner_id: UUID) -> list[Deployment]: ...

    async def get(
        self, owner_id: UUID, project_id: str, deployment_id: str
    ) -> Deployment | None: ...

    async def create(self, deployment: Deployment) -> Deployment: ...

    async def update(self, deployment: Deployment) -> Deployment: ...

    async def get_target(
        self,
        owner_id: UUID,
        project_id: str,
        provider: DeploymentProviderName,
    ) -> DeploymentTarget | None: ...

    async def save_target(self, target: DeploymentTarget) -> DeploymentTarget: ...

    async def list_live_urls(self) -> list[str]: ...
