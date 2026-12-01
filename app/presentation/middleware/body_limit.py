"""Reject oversized request bodies before parsing."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.presentation.errors import error_response


class BodyLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: object,
        *,
        max_bytes: int,
        path_limits: dict[str, int] | None = None,
        prefix_limits: dict[str, int] | None = None,
        suffix_limits: dict[str, int] | None = None,
    ) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._max_bytes = max_bytes
        self._path_limits = path_limits or {}
        self._prefix_limits = prefix_limits or {}
        self._suffix_limits = suffix_limits or {}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        max_bytes = self._path_limits.get(request.url.path, self._max_bytes)
        for suffix, limit in self._suffix_limits.items():
            if request.url.path.endswith(suffix):
                max_bytes = limit
                break
        else:
            for prefix, limit in self._prefix_limits.items():
                if request.url.path.startswith(prefix):
                    max_bytes = limit
                    break
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                length = int(content_length)
            except ValueError:
                return error_response(
                    status_code=400,
                    code="bad_request",
                    message="Invalid Content-Length header.",
                )
            if length > max_bytes:
                return error_response(
                    status_code=413,
                    code="request_too_large",
                    message="The request payload is too large.",
                )
        else:
            body = await request.body()
            if len(body) > max_bytes:
                return error_response(
                    status_code=413,
                    code="request_too_large",
                    message="The request payload is too large.",
                )
        return await call_next(request)
