"""Credentialed-origin allowlist derived from successful deployments.

Generated applications are hosted on provider-assigned origins that the backend
cannot know at configuration time. A published app still needs credentialed
runtime calls (passwordless sign-in, biometric enrollment), so the CORS policy
consults the URLs of deployments that actually reported ``live``.

The allowlist is exact-match only. Wildcards such as ``*.vercel.app`` would let
any site on that host read a visitor's runtime session.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from time import monotonic
from urllib.parse import urlsplit


class RuntimeOriginRegistry:
    def __init__(
        self,
        loader: Callable[[], Awaitable[Sequence[str]]],
        *,
        ttl_seconds: float = 30.0,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._loader = loader
        self._ttl_seconds = max(0.0, ttl_seconds)
        self._clock = clock
        self._lock = asyncio.Lock()
        self._cache: frozenset[str] = frozenset()
        self._loaded_at: float | None = None

    async def origins(self) -> frozenset[str]:
        now = self._clock()
        if self._loaded_at is not None and now - self._loaded_at < self._ttl_seconds:
            return self._cache
        async with self._lock:
            now = self._clock()
            if self._loaded_at is not None and now - self._loaded_at < self._ttl_seconds:
                return self._cache
            try:
                urls = await self._loader()
            except Exception:
                # Keep the last known allowlist and retry after the TTL instead
                # of turning a database hiccup into a CORS outage.
                self._loaded_at = now
                return self._cache
            self._cache = frozenset(
                origin for origin in (normalize_origin(url) for url in urls) if origin
            )
            self._loaded_at = now
            return self._cache


def normalize_origin(url: str) -> str | None:
    """Reduce a deployment URL to the browser origin it serves."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return None
    if parts.username or parts.password:
        return None
    scheme = parts.scheme.lower()
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None
    suffix = f":{port}" if port else ""
    return f"{scheme}://{parts.hostname.lower()}{suffix}"
