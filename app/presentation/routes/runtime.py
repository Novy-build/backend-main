"""Public APIs used by immutable generated applications."""

from __future__ import annotations

import json
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile

from app.application.use_cases.runtime import RuntimeService
from app.application.use_cases.runtime_vision import (
    RuntimeVisionService,
    is_anonymous_runtime_user,
)
from app.domain.entities.app_data import DataRecord
from app.domain.entities.vision import RuntimeUser
from app.domain.errors import InvalidRuntimeInputError
from app.infrastructure.config import Settings
from app.presentation.content import require_json_content_type
from app.presentation.cookies import (
    apply_biometric_device_cookie,
    apply_runtime_session_cookies,
    clear_biometric_device_cookie,
    clear_runtime_session_cookies,
    runtime_cookie_same_site,
)
from app.presentation.dependencies import (
    client_identifier,
    get_app_settings,
    get_runtime_service,
    get_runtime_vision_service,
    rate_limit,
)
from app.presentation.schemas.app_data import RecordResponse
from app.presentation.schemas.runtime import (
    ExecuteActionRequest,
    ExecuteActionResponse,
    RuntimeAuthResponse,
    RuntimeCodeRequest,
    RuntimeCodeVerifyRequest,
    RuntimeRecordListResponse,
    RuntimeUserResponse,
    VisionChallengeRequest,
    VisionChallengeResponse,
)

router = APIRouter(prefix="/apps", tags=["generated-app runtime"])


@router.get(
    "/{app_id}/collections/{collection_id}/records",
    response_model=RuntimeRecordListResponse,
    dependencies=[Depends(rate_limit("runtime:read", "runtime_read_rate_limit"))],
)
async def list_runtime_records(
    app_id: str,
    collection_id: str,
    service: Annotated[RuntimeService, Depends(get_runtime_service)],
) -> RuntimeRecordListResponse:
    records = await service.list_records(app_id, collection_id)
    return RuntimeRecordListResponse(records=[_record_response(item) for item in records])


@router.post(
    "/{app_id}/actions/{action_id}/execute",
    response_model=ExecuteActionResponse,
    dependencies=[
        Depends(require_json_content_type),
        Depends(rate_limit("runtime:action", "runtime_action_rate_limit")),
    ],
)
async def execute_runtime_action(
    app_id: str,
    action_id: str,
    body: ExecuteActionRequest,
    request: Request,
    service: Annotated[RuntimeService, Depends(get_runtime_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ExecuteActionResponse:
    output = await service.execute(
        app_id,
        action_id,
        inputs=body.inputs,
        execution_id=body.executionId,
        client_identifier=client_identifier(request, settings),
    )
    return ExecuteActionResponse(output=output)


@router.post(
    "/{app_id}/actions/{action_id}/execute-upload",
    response_model=ExecuteActionResponse,
    dependencies=[
        Depends(
            rate_limit(
                "runtime:rag-upload",
                "runtime_rag_upload_rate_limit",
                path_parameter="app_id",
            )
        )
    ],
)
async def execute_document_upload_action(
    app_id: str,
    action_id: str,
    request: Request,
    execution_id: Annotated[str, Form(alias="executionId", min_length=1, max_length=200)],
    inputs_json: Annotated[str, Form(alias="inputs", max_length=20_000)],
    file: Annotated[UploadFile, File()],
    service: Annotated[RuntimeService, Depends(get_runtime_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ExecuteActionResponse:
    try:
        parsed = json.loads(inputs_json)
    except json.JSONDecodeError as exc:
        raise InvalidRuntimeInputError("Document upload inputs must be a JSON object.") from exc
    if not isinstance(parsed, dict):
        raise InvalidRuntimeInputError("Document upload inputs must be a JSON object.")
    body = ExecuteActionRequest.model_validate({"executionId": execution_id, "inputs": parsed})
    content = await file.read(settings.rag_max_file_bytes + 1)
    await file.close()
    if len(content) > settings.rag_max_file_bytes:
        from app.domain.errors import RagSourceTooLargeError

        raise RagSourceTooLargeError()
    filename = _safe_upload_filename(file.filename)
    output = await service.execute_upload(
        app_id,
        action_id,
        inputs=body.inputs,
        execution_id=body.executionId,
        filename=filename,
        media_type=_document_media_type(filename, file.content_type),
        content=content,
        client_identifier=client_identifier(request, settings),
    )
    return ExecuteActionResponse(output=output)


def _safe_upload_filename(value: str | None) -> str:
    filename = (value or "document").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return (filename or "document")[:255]


def _document_media_type(filename: str, declared: str | None) -> str:
    media_type = (declared or "").partition(";")[0].strip().lower()
    if media_type and media_type != "application/octet-stream":
        return media_type
    extension = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    return {
        "txt": "text/plain",
        "md": "text/markdown",
        "markdown": "text/markdown",
        "html": "text/html",
        "htm": "text/html",
        "pdf": "application/pdf",
    }.get(extension, "application/octet-stream")


@router.post(
    "/{app_id}/auth/code",
    status_code=202,
    dependencies=[
        Depends(require_json_content_type),
        Depends(rate_limit("runtime:auth", "runtime_auth_rate_limit")),
    ],
)
async def request_runtime_code(
    app_id: str,
    body: RuntimeCodeRequest,
    service: Annotated[RuntimeVisionService, Depends(get_runtime_vision_service)],
) -> dict[str, str]:
    await service.request_code(app_id, body.email)
    return {"status": "accepted"}


@router.post(
    "/{app_id}/auth/code/verify",
    response_model=RuntimeAuthResponse,
    dependencies=[
        Depends(require_json_content_type),
        Depends(rate_limit("runtime:auth", "runtime_auth_rate_limit")),
    ],
)
async def verify_runtime_code(
    app_id: str,
    body: RuntimeCodeVerifyRequest,
    request: Request,
    response: Response,
    service: Annotated[RuntimeVisionService, Depends(get_runtime_vision_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RuntimeAuthResponse:
    grant = await service.verify_code(app_id, body.email, body.code)
    csrf_token = apply_runtime_session_cookies(
        response,
        settings,
        token=grant.token,
        max_age=settings.runtime_session_max_age_seconds,
        same_site=runtime_cookie_same_site(request, settings),
    )
    return RuntimeAuthResponse(
        user=_runtime_user_response(grant.user),
        csrfToken=csrf_token,
    )


@router.get("/{app_id}/auth/session", response_model=RuntimeAuthResponse)
async def get_runtime_session(
    app_id: str,
    request: Request,
    service: Annotated[RuntimeVisionService, Depends(get_runtime_vision_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RuntimeAuthResponse:
    user = await service.current_user(
        app_id, request.cookies.get(settings.runtime_session_cookie_name)
    )
    if user is None:
        from app.domain.errors import RuntimeAuthRequiredError

        raise RuntimeAuthRequiredError()
    csrf_token = request.cookies.get(settings.runtime_csrf_cookie_name)
    if not csrf_token:
        from app.domain.errors import RuntimeAuthRequiredError

        raise RuntimeAuthRequiredError()
    return RuntimeAuthResponse(
        user=_runtime_user_response(user),
        csrfToken=csrf_token,
    )


@router.post("/{app_id}/auth/logout", status_code=204)
async def logout_runtime_session(
    app_id: str,
    request: Request,
    response: Response,
    service: Annotated[RuntimeVisionService, Depends(get_runtime_vision_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Response:
    del app_id
    _require_runtime_csrf(request, settings)
    await service.logout(request.cookies.get(settings.runtime_session_cookie_name))
    clear_runtime_session_cookies(
        response,
        settings,
        same_site=runtime_cookie_same_site(request, settings),
    )
    response.status_code = 204
    return response


@router.post(
    "/{app_id}/vision/challenges",
    response_model=VisionChallengeResponse,
    dependencies=[
        Depends(require_json_content_type),
        Depends(rate_limit("runtime:vision", "runtime_vision_rate_limit")),
    ],
)
async def create_vision_challenge(
    app_id: str,
    body: VisionChallengeRequest,
    request: Request,
    service: Annotated[RuntimeVisionService, Depends(get_runtime_vision_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> VisionChallengeResponse:
    session_user = await service.current_user(
        app_id, request.cookies.get(settings.runtime_session_cookie_name)
    )
    if session_user is not None:
        _require_runtime_csrf(request, settings)
    user = session_user or await service.current_device_user(
        app_id, request.cookies.get(settings.runtime_biometric_device_cookie_name)
    )
    challenge = await service.create_challenge(app_id, body.actionId, user, body.inputs)
    return VisionChallengeResponse(
        challengeId=challenge.id,
        expiresAt=challenge.expires_at.isoformat(),
    )


@router.post(
    "/{app_id}/actions/{action_id}/execute-media",
    response_model=ExecuteActionResponse,
    dependencies=[Depends(rate_limit("runtime:vision", "runtime_vision_rate_limit"))],
)
async def execute_vision_action(
    app_id: str,
    action_id: str,
    request: Request,
    response: Response,
    execution_id: Annotated[str, Form(alias="executionId", min_length=1, max_length=200)],
    challenge_id: Annotated[str, Form(alias="challengeId", min_length=1, max_length=200)],
    inputs_json: Annotated[str, Form(alias="inputs", max_length=20_000)],
    media: Annotated[UploadFile, File()],
    service: Annotated[RuntimeVisionService, Depends(get_runtime_vision_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ExecuteActionResponse:
    del execution_id
    try:
        parsed = json.loads(inputs_json)
    except json.JSONDecodeError as exc:
        raise InvalidRuntimeInputError("Vision action inputs must be a JSON object.") from exc
    if not isinstance(parsed, dict):
        raise InvalidRuntimeInputError("Vision action inputs must be a JSON object.")
    session_user = await service.current_user(
        app_id, request.cookies.get(settings.runtime_session_cookie_name)
    )
    if session_user is not None:
        _require_runtime_csrf(request, settings)
    user = session_user or await service.current_device_user(
        app_id, request.cookies.get(settings.runtime_biometric_device_cookie_name)
    )
    content = await media.read(settings.vision_max_media_bytes + 1)
    await media.close()
    result = await service.execute(
        app_id,
        action_id,
        challenge_id=challenge_id,
        inputs=parsed,
        media=content,
        content_type=media.content_type or "application/octet-stream",
        user=user,
    )
    if result.session_grant:
        apply_runtime_session_cookies(
            response,
            settings,
            token=result.session_grant.token,
            max_age=settings.runtime_session_max_age_seconds,
            same_site=runtime_cookie_same_site(request, settings),
        )
    if result.device_grant:
        apply_biometric_device_cookie(
            response,
            settings,
            token=result.device_grant.token,
            same_site=runtime_cookie_same_site(request, settings),
        )
    return ExecuteActionResponse(output=result.output)


@router.delete("/{app_id}/vision/credential", status_code=204)
async def revoke_vision_credential(
    app_id: str,
    request: Request,
    response: Response,
    service: Annotated[RuntimeVisionService, Depends(get_runtime_vision_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Response:
    _require_runtime_csrf(request, settings)
    user = await service.current_user(
        app_id,
        request.cookies.get(settings.runtime_session_cookie_name),
    )
    if user is None:
        from app.domain.errors import RuntimeAuthRequiredError

        raise RuntimeAuthRequiredError()
    await service.revoke_credential(app_id, user)
    clear_biometric_device_cookie(
        response,
        settings,
        same_site=runtime_cookie_same_site(request, settings),
    )
    response.status_code = 204
    return response


def _require_runtime_csrf(request: Request, settings: Settings) -> None:
    expected = request.cookies.get(settings.runtime_csrf_cookie_name)
    supplied = request.headers.get("X-CSRF-Token")
    if not expected or not supplied or not secrets.compare_digest(expected, supplied):
        from app.domain.errors import ForbiddenError

        raise ForbiddenError("The runtime request could not be verified.")


def _runtime_user_response(user: RuntimeUser) -> RuntimeUserResponse:
    return RuntimeUserResponse(
        id=user.id,
        email=user.email,
        isAnonymous=is_anonymous_runtime_user(user),
    )


def _record_response(record: DataRecord) -> RecordResponse:
    return RecordResponse(
        id=record.id,
        projectId=record.project_id,
        collectionId=record.collection_id,
        values=dict(record.values),
        createdAt=record.created_at,
        updatedAt=record.updated_at,
    )
