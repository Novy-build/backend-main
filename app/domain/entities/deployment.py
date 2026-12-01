"""Provider-neutral deployment entities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

DeploymentEnvironment = Literal["preview", "production"]
DeploymentProviderName = Literal["development", "vercel", "netlify"]
DeploymentStatus = Literal["building", "live", "failed"]


@dataclass(frozen=True, slots=True)
class Deployment:
    id: str
    owner_id: UUID
    project_id: str
    app_version_id: str
    environment: DeploymentEnvironment
    provider: DeploymentProviderName
    status: DeploymentStatus
    provider_deployment_id: str | None
    provider_target_id: str | None
    url: str | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class DeploymentTarget:
    owner_id: UUID
    project_id: str
    provider: DeploymentProviderName
    provider_target_id: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class PublishedApplication:
    """Builder-facing summary of one project's publishing state.

    ``active`` means the project currently has a successful live deployment.
    It is derived from immutable history; no persisted flag can drift out of
    sync with what the deployment providers actually serve.
    """

    project_id: str
    project_name: str
    active: bool
    status: DeploymentStatus
    url: str | None
    environment: DeploymentEnvironment
    provider: DeploymentProviderName
    last_published_at: datetime
    deployment_count: int
