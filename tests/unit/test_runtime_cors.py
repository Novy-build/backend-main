"""Credentialed-origin allowlist and cross-site runtime cookie policy."""

from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest
from app.infrastructure.config import Settings
from app.infrastructure.runtime_origins import RuntimeOriginRegistry, normalize_origin
from app.presentation.cookies import apply_biometric_device_cookie, runtime_cookie_same_site
from app.presentation.middleware.runtime_cors import RuntimeCorsMiddleware
from starlette.requests import Request
from starlette.responses import Response


def _request(origin: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/runtime/v1/apps/app_x/auth/code",
            "scheme": "https",
            "server": ("api.novy.test", 443),
            "query_string": b"",
            "headers": [(b"origin", origin.encode())],
        }
    )


def test_normalize_origin_reduces_deployment_urls_to_browser_origins() -> None:
    assert normalize_origin("https://My-App.Vercel.app/preview") == "https://my-app.vercel.app"
    assert normalize_origin("https://app.example.com:443") == "https://app.example.com"
    assert normalize_origin("http://localhost:5173/") == "http://localhost:5173"
    assert normalize_origin("javascript:alert(1)") is None
    assert normalize_origin("https://user:secret@example.com") is None


@pytest.mark.unit
async def test_origin_registry_caches_and_keeps_last_known_origins() -> None:
    now = [0.0]
    calls = [0]
    fail = [False]

    async def loader() -> list[str]:
        calls[0] += 1
        if fail[0]:
            raise RuntimeError("database unavailable")
        return ["https://preview-one.vercel.app", "not a url"]

    registry = RuntimeOriginRegistry(loader, ttl_seconds=10, clock=lambda: now[0])

    assert await registry.origins() == frozenset({"https://preview-one.vercel.app"})
    assert await registry.origins() == frozenset({"https://preview-one.vercel.app"})
    assert calls[0] == 1

    fail[0] = True
    now[0] = 11
    assert await registry.origins() == frozenset({"https://preview-one.vercel.app"})
    assert calls[0] == 2


@pytest.mark.unit
def test_cross_site_cookie_policy_only_relaxes_for_remote_https_origins() -> None:
    enabled = SimpleNamespace(
        runtime_session_cookie_samesite="lax",
        runtime_cross_site_cookies=True,
        public_backend_url="https://api.novy.test",
    )
    disabled = SimpleNamespace(
        runtime_session_cookie_samesite="lax",
        runtime_cross_site_cookies=False,
        public_backend_url="https://api.novy.test",
    )

    assert runtime_cookie_same_site(_request("https://novy.test"), enabled) == "lax"
    assert runtime_cookie_same_site(_request("https://app.novy.test"), enabled) == "lax"
    assert runtime_cookie_same_site(_request("https://app.vercel.app"), enabled) == "none"
    assert runtime_cookie_same_site(_request("http://app.example.com"), enabled) == "lax"
    assert runtime_cookie_same_site(_request("https://app.vercel.app"), disabled) == "lax"
    assert (
        runtime_cookie_same_site(
            _request("https://app.vercel.app"),
            SimpleNamespace(
                runtime_session_cookie_samesite="lax",
                runtime_cross_site_cookies=True,
                public_backend_url="https://api.example.com",
            ),
        )
        == "none"
    )


@pytest.mark.unit
def test_cross_site_biometric_device_cookie_is_http_only_secure_and_long_lived() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        cookie_secure=False,
        runtime_biometric_device_max_age_seconds=15_552_000,
    )
    response = Response()

    apply_biometric_device_cookie(
        response,
        settings,
        token="opaque-signed-device-binding",
        same_site="none",
    )

    cookie = response.headers["set-cookie"]
    assert cookie.startswith("novy_biometric_device=opaque-signed-device-binding;")
    assert "HttpOnly" in cookie
    assert "Max-Age=15552000" in cookie
    assert "Path=/runtime/v1" in cookie
    assert "SameSite=none" in cookie
    assert "Secure" in cookie


@pytest.mark.unit
async def test_runtime_cors_allows_only_known_origins_for_credentialed_paths() -> None:
    async def inner(scope: object, receive: object, send: object) -> None:
        await Response()(scope, receive, send)  # type: ignore[arg-type]

    async def dynamic() -> frozenset[str]:
        return frozenset({"https://deployed-app.vercel.app"})

    app = RuntimeCorsMiddleware(
        inner,  # type: ignore[arg-type]
        prefix="/runtime/v1",
        credentialed_origins=(),
        dynamic_credentialed_origins=dynamic,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://api.novy.test"
    ) as client:
        allowed = await client.options(
            "/runtime/v1/apps/app_x/auth/code",
            headers={"Origin": "https://deployed-app.vercel.app"},
        )
        denied = await client.options(
            "/runtime/v1/apps/app_x/auth/code",
            headers={"Origin": "https://attacker.vercel.app"},
        )
        public = await client.options(
            "/runtime/v1/apps/app_x/actions/action_x/execute",
            headers={"Origin": "https://attacker.vercel.app"},
        )

    assert allowed.status_code == 204
    assert allowed.headers["access-control-allow-origin"] == "https://deployed-app.vercel.app"
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert denied.status_code == 200
    assert "access-control-allow-origin" not in denied.headers
    assert public.status_code == 204
    assert public.headers["access-control-allow-origin"] == "*"
