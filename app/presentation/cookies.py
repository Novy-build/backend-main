"""Browser session cookie helpers."""

from __future__ import annotations

import secrets
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Request, Response

from app.application.dto.auth import AuthSession
from app.infrastructure.config import Settings


def apply_session_cookies(
    response: Response,
    settings: Settings,
    session: AuthSession,
) -> str:
    csrf_token = secrets.token_urlsafe(32)
    _set_cookie(
        response,
        settings,
        key=settings.session_cookie_name,
        value=session.access_token,
        max_age=session.expires_in,
        path="/",
        http_only=True,
    )
    _set_cookie(
        response,
        settings,
        key=settings.refresh_cookie_name,
        value=session.refresh_token,
        max_age=settings.refresh_cookie_max_age_seconds,
        path=f"{settings.api_prefix}/auth",
        http_only=True,
    )
    _set_cookie(
        response,
        settings,
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=settings.refresh_cookie_max_age_seconds,
        path="/",
        http_only=False,
    )
    return csrf_token


def ensure_csrf_cookie(response: Response, request: Request, settings: Settings) -> str:
    existing = request.cookies.get(settings.csrf_cookie_name)
    if existing:
        return existing
    csrf_token = secrets.token_urlsafe(32)
    _set_cookie(
        response,
        settings,
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=settings.refresh_cookie_max_age_seconds,
        path="/",
        http_only=False,
    )
    return csrf_token


def clear_session_cookies(response: Response, settings: Settings) -> None:
    _delete_cookie(response, settings, key=settings.session_cookie_name, path="/")
    _delete_cookie(
        response,
        settings,
        key=settings.refresh_cookie_name,
        path=f"{settings.api_prefix}/auth",
    )
    _delete_cookie(response, settings, key=settings.csrf_cookie_name, path="/")


def apply_runtime_session_cookies(
    response: Response,
    settings: Settings,
    *,
    token: str,
    max_age: int,
    same_site: Literal["lax", "strict", "none"] | None = None,
) -> str:
    csrf_token = secrets.token_urlsafe(32)
    _set_cookie(
        response,
        settings,
        key=settings.runtime_session_cookie_name,
        value=token,
        max_age=max_age,
        path=settings.runtime_prefix,
        http_only=True,
        same_site=same_site or settings.runtime_session_cookie_samesite,
    )
    _set_cookie(
        response,
        settings,
        key=settings.runtime_csrf_cookie_name,
        value=csrf_token,
        max_age=max_age,
        path=settings.runtime_prefix,
        http_only=True,
        same_site=same_site or settings.runtime_session_cookie_samesite,
    )
    return csrf_token


def apply_biometric_device_cookie(
    response: Response,
    settings: Settings,
    *,
    token: str,
    same_site: Literal["lax", "strict", "none"] | None = None,
) -> None:
    """Persist an opaque same-device biometric binding outside the short app session."""
    _set_cookie(
        response,
        settings,
        key=settings.runtime_biometric_device_cookie_name,
        value=token,
        max_age=settings.runtime_biometric_device_max_age_seconds,
        path=settings.runtime_prefix,
        http_only=True,
        same_site=same_site or settings.runtime_session_cookie_samesite,
    )


def runtime_cookie_same_site(
    request: Request,
    settings: Settings,
) -> Literal["lax", "strict", "none"]:
    """Choose the runtime cookie policy for this specific browser origin.

    A published app hosted on a different registrable domain calls the runtime
    cross-site, which browsers only accept with ``SameSite=None; Secure``.
    Same-site callers (the editor on localhost) keep the configured default so
    the stricter policy remains in place wherever it works.
    """
    configured = settings.runtime_session_cookie_samesite
    if not settings.runtime_cross_site_cookies:
        return configured
    origin = request.headers.get("origin", "").strip()
    if not origin:
        return configured
    backend = settings.public_backend_url.strip() or str(request.base_url)
    if urlsplit(origin).scheme != "https" or urlsplit(backend).scheme != "https":
        # Cross-site cookies require Secure, which requires HTTPS on both ends.
        return configured
    if _same_site(urlsplit(origin).hostname, urlsplit(backend).hostname):
        return configured
    return "none"


def _same_site(candidate: str | None, backend: str | None) -> bool:
    if not candidate or not backend:
        return False
    return _registrable_site(candidate) == _registrable_site(backend)


def _registrable_site(host: str) -> str:
    """Approximate the registrable domain without shipping a public suffix list.

    Comparing the last two labels keeps ``app.example.com`` and
    ``api.example.com`` in one site, which is the same-site hosting arrangement
    the cross-site policy exists to preserve. An over-broad match can only make
    the cookie stricter (and therefore fail closed) for rare multi-part suffixes.
    """
    labels = host.strip().lower().strip(".").split(".")
    if len(labels) <= 2:
        return ".".join(labels)
    return ".".join(labels[-2:])


def clear_runtime_session_cookies(
    response: Response,
    settings: Settings,
    *,
    same_site: Literal["lax", "strict", "none"] | None = None,
) -> None:
    _delete_cookie(
        response,
        settings,
        key=settings.runtime_session_cookie_name,
        path=settings.runtime_prefix,
        same_site=same_site or settings.runtime_session_cookie_samesite,
    )
    _delete_cookie(
        response,
        settings,
        key=settings.runtime_csrf_cookie_name,
        path=settings.runtime_prefix,
        same_site=same_site or settings.runtime_session_cookie_samesite,
    )


def clear_biometric_device_cookie(
    response: Response,
    settings: Settings,
    *,
    same_site: Literal["lax", "strict", "none"] | None = None,
) -> None:
    _delete_cookie(
        response,
        settings,
        key=settings.runtime_biometric_device_cookie_name,
        path=settings.runtime_prefix,
        same_site=same_site or settings.runtime_session_cookie_samesite,
    )


def _set_cookie(
    response: Response,
    settings: Settings,
    *,
    key: str,
    value: str,
    max_age: int,
    path: str,
    http_only: bool,
    same_site: Literal["lax", "strict", "none"] | None = None,
) -> None:
    resolved_same_site = same_site or settings.session_cookie_samesite
    response.set_cookie(
        key=key,
        value=value,
        max_age=max_age,
        path=path,
        domain=settings.cookie_domain,
        # Browsers reject SameSite=None without Secure, even during local
        # development, so the cross-site policy always forces it.
        secure=settings.effective_cookie_secure or resolved_same_site == "none",
        httponly=http_only,
        samesite=resolved_same_site,
    )


def _delete_cookie(
    response: Response,
    settings: Settings,
    *,
    key: str,
    path: str,
    same_site: Literal["lax", "strict", "none"] | None = None,
) -> None:
    resolved_same_site = same_site or settings.session_cookie_samesite
    response.delete_cookie(
        key=key,
        path=path,
        domain=settings.cookie_domain,
        secure=settings.effective_cookie_secure or resolved_same_site == "none",
        httponly=True,
        samesite=resolved_same_site,
    )
