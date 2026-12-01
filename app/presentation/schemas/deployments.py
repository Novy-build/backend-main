"""Deployment API request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.application.contracts.generated_app import GeneratedAppManifest
from app.domain.entities.deployment import Deployment, PublishedApplication


class PublishDeploymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest: GeneratedAppManifest
    environment: Literal["preview", "production"]
    provider: Literal["development", "vercel", "netlify"]


class DeploymentResponse(BaseModel):
    id: str
    projectId: str
    appVersionId: str
    environment: Literal["preview", "production"]
    provider: Literal["development", "vercel", "netlify"]
    status: Literal["building", "live", "failed"]
    url: str | None
    errorCode: str | None
    errorMessage: str | None
    createdAt: datetime
    updatedAt: datetime
    completedAt: datetime | None

    @classmethod
    def from_entity(cls, deployment: Deployment) -> DeploymentResponse:
        return cls(
            id=deployment.id,
            projectId=deployment.project_id,
            appVersionId=deployment.app_version_id,
            environment=deployment.environment,
            provider=deployment.provider,
            status=deployment.status,
            url=deployment.url,
            errorCode=deployment.error_code,
            errorMessage=deployment.error_message,
            createdAt=deployment.created_at,
            updatedAt=deployment.updated_at,
            completedAt=deployment.completed_at,
        )


class DeploymentListResponse(BaseModel):
    deployments: list[DeploymentResponse]


class DeploymentProvidersResponse(BaseModel):
    providers: list[Literal["development", "vercel", "netlify"]]


class PublishedApplicationResponse(BaseModel):
    """One owner-scoped project with its derived publishing state."""

    projectId: str
    projectName: str
    active: bool
    status: Literal["building", "live", "failed"]
    url: str | None
    environment: Literal["preview", "production"]
    provider: Literal["development", "vercel", "netlify"]
    lastPublishedAt: datetime
    deploymentCount: int

    @classmethod
    def from_entity(cls, application: PublishedApplication) -> PublishedApplicationResponse:
        return cls(
            projectId=application.project_id,
            projectName=application.project_name,
            active=application.active,
            status=application.status,
            url=application.url,
            environment=application.environment,
            provider=application.provider,
            lastPublishedAt=application.last_published_at,
            deploymentCount=application.deployment_count,
        )


class PublishedApplicationListResponse(BaseModel):
    applications: list[PublishedApplicationResponse]
