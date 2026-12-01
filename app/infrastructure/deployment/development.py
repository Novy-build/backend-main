"""Side-effect-free provider for local development."""

from __future__ import annotations

import hashlib
from typing import Literal

from app.application.ports.deployment_provider import (
    DeploymentSource,
    ProviderDeploymentStatus,
    ProviderSubmission,
)
from app.domain.entities.deployment import DeploymentEnvironment


class DevelopmentDeploymentProvider:
    name: Literal["development"] = "development"

    async def submit(
        self,
        *,
        source: DeploymentSource,
        environment: DeploymentEnvironment,
        target_id: str | None,
    ) -> ProviderSubmission:
        digest = hashlib.sha256(source.archive).hexdigest()[:16]
        target = target_id or f"dev-{source.project_id}"
        return ProviderSubmission(
            deployment_id=f"dev-{digest}",
            target_id=target,
            url=f"https://{target}-{environment}.novy.local",
        )

    async def get_status(
        self,
        *,
        deployment_id: str,
        target_id: str | None,
        environment: DeploymentEnvironment,
    ) -> ProviderDeploymentStatus:
        target = target_id or "deployment"
        return ProviderDeploymentStatus(
            status="live", url=f"https://{target}-{environment}.novy.local"
        )

    async def aclose(self) -> None:
        return None
