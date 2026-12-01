"""CORS policy for public and credentialed generated-app runtime routes."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection, Sequence

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_BASE_ALLOWED_HEADERS = "Content-Type, X-Request-ID"
_CREDENTIAL_PATH_MARKERS = ("/auth/", "/vision/", "/execute-media")


class RuntimeCorsMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        prefix: str,
        extra_allowed_headers: Sequence[str] = (),
        credentialed_origins: Sequence[str] = (),
        dynamic_credentialed_origins: Callable[[], Awaitable[Collection[str]]] | None = None,
    ) -> None:
        self.app = app
        self.prefix = prefix.rstrip("/") + "/"
        allowed = [name for name in extra_allowed_headers if name.strip()]
        self.allowed_headers = ", ".join([_BASE_ALLOWED_HEADERS, *allowed])
        self.credentialed_headers = ", ".join([_BASE_ALLOWED_HEADERS, "X-CSRF-Token", *allowed])
        self.credentialed_origins = frozenset(credentialed_origins)
        self._dynamic_credentialed_origins = dynamic_credentialed_origins

    async def _credentialed(self, origin: str) -> bool:
        if origin in self.credentialed_origins:
            return True
        if self._dynamic_credentialed_origins is None:
            return False
        try:
            origins = await self._dynamic_credentialed_origins()
        except Exception:
            return False
        return origin in origins

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope.get("path", "").startswith(self.prefix):
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        path = scope.get("path", "")
        credentialed = any(marker in path for marker in _CREDENTIAL_PATH_MARKERS)
        origin = headers.get("origin")
        if scope.get("method") == "OPTIONS" and headers.get("origin"):
            if credentialed and origin and not await self._credentialed(origin):
                await self.app(scope, receive, send)
                return
            cors_origin = origin.encode() if credentialed and origin else b"*"
            cors_headers = self.credentialed_headers if credentialed else self.allowed_headers
            response_headers = [
                (b"access-control-allow-origin", cors_origin),
                (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
                (b"access-control-allow-headers", cors_headers.encode()),
                (b"access-control-max-age", b"600"),
            ]
            if credentialed:
                response_headers.extend(
                    [(b"access-control-allow-credentials", b"true"), (b"vary", b"Origin")]
                )
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": response_headers,
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return

        allowed_credentialed_origin = bool(
            credentialed and origin and await self._credentialed(origin)
        )

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                if credentialed:
                    if allowed_credentialed_origin:
                        response_headers["Access-Control-Allow-Origin"] = origin or ""
                        response_headers["Access-Control-Allow-Credentials"] = "true"
                        response_headers.add_vary_header("Origin")
                else:
                    response_headers["Access-Control-Allow-Origin"] = "*"
                    if "access-control-allow-credentials" in response_headers:
                        del response_headers["access-control-allow-credentials"]
            await send(message)

        await self.app(scope, receive, send_with_cors)
