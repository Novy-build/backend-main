"""Stable API error envelope and exception mapping."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.errors import AppError, RateLimitedError
from app.infrastructure.request_context import get_request_id
from app.presentation.schemas.common import ErrorBody, ErrorEnvelope

logger = logging.getLogger(__name__)

_STATUS_BY_CODE: dict[str, int] = {
    "validation_error": 422,
    "invalid_credentials": 401,
    "email_already_registered": 409,
    "email_not_confirmed": 403,
    "session_required": 401,
    "invalid_session": 401,
    "auth_not_configured": 503,
    "auth_provider_unavailable": 503,
    "auth_provider_rate_limited": 429,
    "not_found": 404,
    "project_not_found": 404,
    "app_data_not_found": 404,
    "forbidden": 403,
    "conflict": 409,
    "project_already_exists": 409,
    "stale_revision": 409,
    "precondition_required": 428,
    "invalid_project": 422,
    "unsupported_schema_version": 422,
    "invalid_app_data": 422,
    "rate_limited": 429,
    "request_too_large": 413,
    "unsupported_media_type": 415,
    "invalid_manifest": 422,
    "generation_timeout": 504,
    "generation_failed": 500,
    "assistant_not_configured": 503,
    "assistant_provider_unavailable": 503,
    "assistant_provider_timeout": 504,
    "assistant_provider_quota_exceeded": 429,
    "invalid_assistant_response": 502,
    "assistant_feasibility_blocked": 422,
    "invalid_assistant_proposal": 422,
    "assistant_acceptance_failed": 500,
    "assistant_knowledge_unavailable": 503,
    "runtime_app_not_found": 404,
    "runtime_action_not_found": 404,
    "runtime_collection_not_found": 404,
    "invalid_runtime_input": 422,
    "unsupported_capability": 422,
    "runtime_auth_required": 401,
    "runtime_preview_data_too_large": 422,
    "invalid_runtime_code": 401,
    "rag_not_configured": 503,
    "rag_profile_not_found": 422,
    "rag_model_not_allowed": 422,
    "rag_source_not_found": 404,
    "rag_source_fetch_blocked": 422,
    "rag_source_too_large": 413,
    "rag_source_unsupported": 422,
    "rag_embedding_invalid": 502,
    "rag_provider_unavailable": 503,
    "rag_provider_response_invalid": 502,
    "rag_memory_auth_required": 401,
    "vision_challenge_invalid": 422,
    "vision_consent_required": 422,
    "vision_provider_unavailable": 503,
    "email_delivery_unavailable": 503,
    "deployment_not_found": 404,
    "deployment_not_configured": 503,
    "deployment_provider_unavailable": 503,
    "deployment_build_failed": 500,
    "deployment_timeout": 504,
    "project_changed": 409,
    "method_not_allowed": 405,
    "internal_error": 500,
}

_HTTP_CODE_BY_STATUS: dict[int, str] = {
    400: "bad_request",
    401: "session_required",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "request_too_large",
    428: "precondition_required",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limited",
}


def error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: Any | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    envelope = ErrorEnvelope(
        error=ErrorBody(
            code=code,
            message=message,
            details=details,
            requestId=get_request_id(),
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(mode="json"),
        headers=headers,
    )


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        status_code = _STATUS_BY_CODE.get(exc.code, 400)
        headers: dict[str, str] = {}
        if isinstance(exc, RateLimitedError):
            headers["Retry-After"] = str(exc.retry_after_seconds)
        return error_response(
            status_code=status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo submitted values: validation errors can otherwise leak
        # passwords or tokens into responses and logs.
        details = [
            {
                "location": list(error.get("loc", ())),
                "message": error.get("msg", "Invalid value."),
                "type": error.get("type", "value_error"),
            }
            for error in exc.errors()
        ]
        return error_response(
            status_code=422,
            code="validation_error",
            message="The request payload is invalid.",
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODE_BY_STATUS.get(exc.status_code, "http_error")
        message = (
            exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
        )
        return error_response(status_code=exc.status_code, code=code, message=message)

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled application error", exc_info=exc)
        return error_response(
            status_code=500,
            code="internal_error",
            message="An unexpected error occurred.",
        )
