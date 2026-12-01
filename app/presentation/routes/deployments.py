"""Authenticated deployment orchestration routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status

from app.application.use_cases.deployments import DeploymentService
from app.domain.entities.user import User
from app.presentation.dependencies import (
    get_current_builder,
    get_deployment_service,
    get_read_deployment_service,
    rate_limit,
    submit_prepared_deployment,
)
from app.presentation.schemas.deployments import (
    DeploymentListResponse,
    DeploymentProvidersResponse,
    DeploymentResponse,
    PublishDeploymentRequest,
    PublishedApplicationListResponse,
    PublishedApplicationResponse,
)

router = APIRouter(tags=["deployments"])


@router.get("/deployments/providers", response_model=DeploymentProvidersResponse)
async def list_deployment_providers(
    service: Annotated[DeploymentService, Depends(get_deployment_service)],
    _: Annotated[User, Depends(get_current_builder)],
) -> DeploymentProvidersResponse:
    return DeploymentProvidersResponse(providers=service.provider_names)


@router.get(
    "/deployments/published",
    response_model=PublishedApplicationListResponse,
    dependencies=[Depends(rate_limit("deployment:status", "deployment_status_rate_limit"))],
)
async def list_published_applications(
    service: Annotated[DeploymentService, Depends(get_read_deployment_service)],
    builder: Annotated[User, Depends(get_current_builder)],
) -> PublishedApplicationListResponse:
    applications = await service.list_published_applications(builder.id)
    return PublishedApplicationListResponse(
        applications=[PublishedApplicationResponse.from_entity(item) for item in applications]
    )


@router.get(
    "/projects/{project_id}/deployments",
    response_model=DeploymentListResponse,
    dependencies=[
        Depends(
            rate_limit(
                "deployment:status", "deployment_status_rate_limit", path_parameter="project_id"
            )
        )
    ],
)
async def list_deployments(
    project_id: str,
    service: Annotated[DeploymentService, Depends(get_read_deployment_service)],
    builder: Annotated[User, Depends(get_current_builder)],
) -> DeploymentListResponse:
    deployments = await service.list_deployments(builder.id, project_id)
    return DeploymentListResponse(
        deployments=[DeploymentResponse.from_entity(item) for item in deployments]
    )


@router.post(
    "/projects/{project_id}/deployments",
    response_model=DeploymentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("deployment:publish", "deployment_rate_limit"))],
)
async def publish_deployment(
    project_id: str,
    payload: PublishDeploymentRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    service: Annotated[DeploymentService, Depends(get_deployment_service)],
    builder: Annotated[User, Depends(get_current_builder)],
) -> DeploymentResponse:
    deployment, source = await service.prepare_publish(
        builder.id,
        project_id,
        payload.manifest,
        payload.environment,
        payload.provider,
    )
    background_tasks.add_task(submit_prepared_deployment, request, deployment, source)
    return DeploymentResponse.from_entity(deployment)


@router.get(
    "/projects/{project_id}/deployments/{deployment_id}",
    response_model=DeploymentResponse,
    dependencies=[
        Depends(
            rate_limit(
                "deployment:status", "deployment_status_rate_limit", path_parameter="project_id"
            )
        )
    ],
)
async def get_deployment(
    project_id: str,
    deployment_id: str,
    service: Annotated[DeploymentService, Depends(get_read_deployment_service)],
    builder: Annotated[User, Depends(get_current_builder)],
) -> DeploymentResponse:
    deployment = await service.get_deployment(builder.id, project_id, deployment_id)
    return DeploymentResponse.from_entity(deployment)
