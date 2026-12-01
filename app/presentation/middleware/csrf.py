"""Double-submit CSRF protection for cookie-authenticated mutations."""

from __future__ import annotations

import secrets

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.presentation.errors import error_response

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_EXEMPT_PREFIXES = ("/runtime/v1/",)


class CsrfMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: object,
        *,
        access_cookie_name: str,
        refresh_cookie_name: str,
        csrf_cookie_name: str,
        api_prefix: str = "/api/v1",
        header_name: str = "X-CSRF-Token",
    ) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._access_cookie_name = access_cookie_name
        self._refresh_cookie_name = refresh_cookie_name
        self._csrf_cookie_name = csrf_cookie_name
        self._exempt_paths = {
            f"{api_prefix}/auth/register",
            f"{api_prefix}/auth/login",
        }
        self._header_name = header_name

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method not in _UNSAFE_METHODS:
            return await call_next(request)
        if request.url.path in self._exempt_paths or request.url.path.startswith(_EXEMPT_PREFIXES):
            return await call_next(request)

        has_session_cookie = bool(
            request.cookies.get(self._access_cookie_name)
            or request.cookies.get(self._refresh_cookie_name)
        )
        if not has_session_cookie:
            return await call_next(request)

        expected = request.cookies.get(self._csrf_cookie_name)
        supplied = request.headers.get(self._header_name)
        if not expected or not supplied or not secrets.compare_digest(expected, supplied):
            return error_response(
                status_code=403,
                code="csrf_failed",
                message="The request could not be verified. Refresh the page and try again.",
            )
        return await call_next(request)
