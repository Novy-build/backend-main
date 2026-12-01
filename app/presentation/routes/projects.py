"""Authenticated project persistence routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.application.dto.project import (
    CreateProjectCommand,
    ImportProjectCommand,
    RenameProjectCommand,
    SaveProjectDocumentCommand,
)
from app.application.use_cases.projects import ProjectService
from app.domain.entities.project import Project
from app.domain.entities.user import User
from app.domain.errors import PreconditionRequiredError
from app.presentation.content import require_json_content_type
from app.presentation.dependencies import (
    get_current_builder,
    get_project_service,
    get_read_project_service,
    rate_limit,
)
from app.presentation.schemas.projects import (
    CreateProjectRequest,
    ImportProjectRequest,
    ProjectListResponse,
    ProjectResponse,
    ProjectSummaryResponse,
    RenameProjectRequest,
    SaveProjectDocumentRequest,
)

router = APIRouter(prefix="/projects", tags=["projects"])

ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]
ReadProjectServiceDep = Annotated[ProjectService, Depends(get_read_project_service)]
BuilderDep = Annotated[User, Depends(get_current_builder)]
ProjectWriteLimit = Annotated[None, Depends(rate_limit("projects", "project_write_rate_limit"))]


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    user: BuilderDep,
    service: ReadProjectServiceDep,
) -> ProjectListResponse:
    projects = await service.list_projects(user.id)
    return ProjectListResponse(projects=[_summary(project) for project in projects])


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_json_content_type)],
)
async def create_project(
    body: CreateProjectRequest,
    response: Response,
    user: BuilderDep,
    service: ProjectServiceDep,
    _: ProjectWriteLimit,
) -> ProjectResponse:
    project = await service.create_project(
        user.id,
        CreateProjectCommand(name=body.name, template=body.template),
    )
    _set_project_headers(response, project)
    return project_response(project)


@router.post(
    "/import",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_json_content_type)],
)
async def import_project(
    body: ImportProjectRequest,
    response: Response,
    user: BuilderDep,
    service: ProjectServiceDep,
    _: ProjectWriteLimit,
) -> ProjectResponse:
    project = await service.import_project(
        user.id,
        ImportProjectCommand(project=body.project, app_data=body.appData),
    )
    _set_project_headers(response, project)
    return project_response(project)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str,
    response: Response,
    user: BuilderDep,
    service: ReadProjectServiceDep,
) -> ProjectResponse:
    project = await service.get_project(user.id, project_id)
    _set_project_headers(response, project)
    return project_response(project)


@router.put(
    "/{project_id}/document",
    response_model=ProjectResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def save_project_document(
    project_id: str,
    body: SaveProjectDocumentRequest,
    request: Request,
    response: Response,
    user: BuilderDep,
    service: ProjectServiceDep,
    _: ProjectWriteLimit,
) -> ProjectResponse:
    expected_revision = _expected_revision(request)
    project = await service.save_document(
        user.id,
        SaveProjectDocumentCommand(
            project_id=project_id,
            schema_version=body.schemaVersion,
            screens=body.screens,
            expected_revision=expected_revision,
            design_system=(
                body.designSystem.model_dump(mode="json", exclude_none=True)
                if body.designSystem is not None
                else None
            ),
        ),
    )
    _set_project_headers(response, project)
    return project_response(project)


@router.patch(
    "/{project_id}",
    response_model=ProjectResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def rename_project(
    project_id: str,
    body: RenameProjectRequest,
    response: Response,
    user: BuilderDep,
    service: ProjectServiceDep,
    _: ProjectWriteLimit,
) -> ProjectResponse:
    project = await service.rename_project(
        user.id,
        RenameProjectCommand(project_id=project_id, name=body.name),
    )
    _set_project_headers(response, project)
    return project_response(project)


@router.post(
    "/{project_id}/duplicate",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
async def duplicate_project(
    project_id: str,
    response: Response,
    user: BuilderDep,
    service: ProjectServiceDep,
    _: ProjectWriteLimit,
) -> ProjectResponse:
    project = await service.duplicate_project(user.id, project_id)
    _set_project_headers(response, project)
    return project_response(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: str,
    user: BuilderDep,
    service: ProjectServiceDep,
    _: ProjectWriteLimit,
) -> Response:
    await service.delete_project(user.id, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _expected_revision(request: Request) -> int:
    header = request.headers.get("if-match")
    if header is None or not header.strip():
        raise PreconditionRequiredError()
    candidate = header.strip()
    if candidate.startswith("W/"):
        candidate = candidate[2:].strip()
    if candidate.startswith('"') and candidate.endswith('"'):
        candidate = candidate[1:-1]
    if not candidate.isdigit():
        raise PreconditionRequiredError("The If-Match header must contain the project revision.")
    return int(candidate)


def _set_project_headers(response: Response, project: Project) -> None:
    response.headers["ETag"] = f'"{project.revision}"'
    response.headers["Cache-Control"] = "no-store"


def project_response(project: Project) -> ProjectResponse:
    screens = project.document.get("screens")
    design_system = project.document.get("designSystem")
    return ProjectResponse(
        schemaVersion=project.schema_version,
        id=project.id,
        name=project.name,
        projectType=project.project_type,
        createdAt=project.created_at,
        updatedAt=project.updated_at,
        designSystem=design_system,
        screens=screens if isinstance(screens, list) else [],
        revision=project.revision,
    )


def _summary(project: Project) -> ProjectSummaryResponse:
    screens = project.document.get("screens")
    screen_list = screens if isinstance(screens, list) else []
    preview = screen_list[0] if screen_list and isinstance(screen_list[0], dict) else None
    return ProjectSummaryResponse(
        id=project.id,
        name=project.name,
        projectType=project.project_type,
        createdAt=project.created_at,
        updatedAt=project.updated_at,
        screenCount=len(screen_list),
        previewScreen=preview,
        previewDesignSystem=project.document.get("designSystem"),
    )
