"""Authenticated source-export routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.use_cases.export_react import ExportReactProjectUseCase
from app.application.use_cases.runtime_previews import RuntimePreviewService
from app.domain.entities.user import User
from app.domain.errors import UnsupportedMediaTypeError
from app.presentation.dependencies import (
    get_current_builder,
    get_export_react_use_case,
    get_runtime_preview_service,
    rate_limit,
)
from app.presentation.schemas.exports import (
    RuntimePreviewResetRequest,
    RuntimePreviewResetResponse,
    RuntimePreviewResponse,
)

router = APIRouter(prefix="/exports", tags=["exports"])


def require_json_content_type(request: Request) -> None:
    content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if content_type != "application/json":
        raise UnsupportedMediaTypeError("Use Content-Type: application/json.")


@router.post(
    "/runtime-preview",
    response_model=RuntimePreviewResponse,
    dependencies=[
        Depends(require_json_content_type),
        Depends(rate_limit("preview:runtime", "export_react_rate_limit")),
    ],
)
async def prepare_runtime_preview(
    manifest: GeneratedAppManifest,
    service: Annotated[RuntimePreviewService, Depends(get_runtime_preview_service)],
    builder: Annotated[User, Depends(get_current_builder)],
) -> RuntimePreviewResponse:
    app_id = await service.prepare(builder.id, manifest)
    return RuntimePreviewResponse(appId=app_id)


@router.post(
    "/runtime-preview/reset",
    response_model=RuntimePreviewResetResponse,
    dependencies=[
        Depends(require_json_content_type),
        Depends(rate_limit("preview:runtime:reset", "export_react_rate_limit")),
    ],
)
async def reset_runtime_preview_data(
    body: RuntimePreviewResetRequest,
    service: Annotated[RuntimePreviewService, Depends(get_runtime_preview_service)],
    builder: Annotated[User, Depends(get_current_builder)],
) -> RuntimePreviewResetResponse:
    cleared = await service.reset_data(builder.id, body.projectId)
    return RuntimePreviewResetResponse(clearedRecords=cleared)


@router.post(
    "/react",
    response_class=Response,
    responses={
        200: {
            "content": {"application/zip": {}},
            "description": "A buildable React/Vite source archive.",
        },
        401: {"description": "A valid builder session is required."},
        413: {"description": "The manifest exceeds the configured size limit."},
        415: {"description": "The request must use application/json."},
        422: {"description": "The manifest shape or references are invalid."},
        429: {"description": "Too many export attempts."},
        504: {"description": "Project generation timed out."},
    },
    dependencies=[
        Depends(require_json_content_type),
        Depends(rate_limit("export:react", "export_react_rate_limit")),
    ],
)
async def export_react_project(
    manifest: GeneratedAppManifest,
    use_case: Annotated[ExportReactProjectUseCase, Depends(get_export_react_use_case)],
    builder: Annotated[User, Depends(get_current_builder)],
) -> Response:
    result = await use_case.execute(builder.id, manifest)
    return Response(
        content=result.archive.content,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{result.archive.filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
