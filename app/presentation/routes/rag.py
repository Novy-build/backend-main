"""Builder-owned generated-app RAG configuration and source routes."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status

from app.application.ports.rag import RagProfileRegistry
from app.application.use_cases.rag_sources import RagSourceService
from app.domain.entities.rag import RagFileSource, RagProfile
from app.domain.entities.user import User
from app.domain.errors import RagSourceTooLargeError
from app.infrastructure.config import Settings
from app.presentation.dependencies import (
    get_app_settings,
    get_current_builder,
    get_rag_profile_registry,
    get_rag_source_service,
    rate_limit,
)
from app.presentation.schemas.rag import (
    RagFileSourceListResponse,
    RagFileSourceResponse,
    RagProfileListResponse,
    RagProfileResponse,
)

router = APIRouter(tags=["generated-app RAG"])


@router.get("/runtime-profiles", response_model=RagProfileListResponse)
async def list_rag_profiles(
    user: Annotated[User, Depends(get_current_builder)],
    registry: Annotated[RagProfileRegistry, Depends(get_rag_profile_registry)],
    capability: Annotated[
        Literal["embedding", "chat", "reranking", "vector", "memory"] | None,
        Query(),
    ] = None,
) -> RagProfileListResponse:
    del user
    return RagProfileListResponse(
        profiles=[_profile_response(item) for item in registry.list_profiles(capability)]
    )


@router.post(
    "/projects/{project_id}/rag/files",
    response_model=RagFileSourceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("rag:files", "project_write_rate_limit"))],
)
async def upload_rag_file(
    project_id: str,
    file: Annotated[UploadFile, File()],
    user: Annotated[User, Depends(get_current_builder)],
    service: Annotated[RagSourceService, Depends(get_rag_source_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RagFileSourceResponse:
    content = await file.read(settings.rag_max_file_bytes + 1)
    await file.close()
    if len(content) > settings.rag_max_file_bytes:
        raise RagSourceTooLargeError()
    source = await service.upload(
        owner_id=user.id,
        project_id=project_id,
        filename=file.filename or "source",
        media_type=file.content_type or "application/octet-stream",
        content=content,
    )
    return _file_response(source)


@router.get("/projects/{project_id}/rag/files", response_model=RagFileSourceListResponse)
async def list_rag_files(
    project_id: str,
    user: Annotated[User, Depends(get_current_builder)],
    service: Annotated[RagSourceService, Depends(get_rag_source_service)],
) -> RagFileSourceListResponse:
    return RagFileSourceListResponse(
        files=[
            _file_response(item)
            for item in await service.list(owner_id=user.id, project_id=project_id)
        ]
    )


@router.delete("/projects/{project_id}/rag/files/{source_id}", status_code=204)
async def delete_rag_file(
    project_id: str,
    source_id: str,
    user: Annotated[User, Depends(get_current_builder)],
    service: Annotated[RagSourceService, Depends(get_rag_source_service)],
) -> Response:
    await service.delete(owner_id=user.id, project_id=project_id, source_id=source_id)
    return Response(status_code=204)


def _profile_response(profile: RagProfile) -> RagProfileResponse:
    return RagProfileResponse(
        id=profile.id,
        name=profile.name,
        capability=profile.capability,
        provider=profile.provider,
        models=list(profile.models),
        defaultModel=profile.default_model,
        location=profile.location,
        costWarning=profile.cost_warning,
        usageNote=profile.usage_note,
        available=profile.available,
        embeddingDimensions=profile.embedding_dimensions,
    )


def _file_response(source: RagFileSource) -> RagFileSourceResponse:
    return RagFileSourceResponse(
        id=source.id,
        projectId=source.project_id,
        filename=source.filename,
        mediaType=source.media_type,
        contentHash=source.content_hash,
        createdAt=source.created_at,
    )
