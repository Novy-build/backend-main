"""Provider boundary for asynchronous static-site deployments."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.domain.entities.deployment import DeploymentEnvironment, DeploymentProviderName


@dataclass(frozen=True, slots=True)
class DeploymentSource:
    project_id: str
    project_name: str
    archive: bytes
    runtime_base_url: str
    extra_runtime_headers: str = ""


@dataclass(frozen=True, slots=True)
class ProviderSubmission:
    deployment_id: str
    target_id: str
    url: str | None = None


@dataclass(frozen=True, slots=True)
class ProviderDeploymentStatus:
    status: str
    url: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class DeploymentProvider(Protocol):
    @property
    def name(self) -> DeploymentProviderName: ...

    async def submit(
        self,
        *,
        source: DeploymentSource,
        environment: DeploymentEnvironment,
        target_id: str | None,
    ) -> ProviderSubmission: ...

    async def get_status(
        self,
        *,
        deployment_id: str,
        target_id: str | None,
        environment: DeploymentEnvironment,
    ) -> ProviderDeploymentStatus: ...

    async def aclose(self) -> None: ...
