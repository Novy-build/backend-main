"""Rate-limit and quota guards for generated-application RAG execution."""

from __future__ import annotations

from app.domain.errors import RateLimitedError
from app.infrastructure.config import Settings
from app.infrastructure.rate_limit import RateLimitSpec, SlidingWindowRateLimiter

_INGEST_SCOPES = frozenset(
    {"document-upload", "document-load", "text-split", "embedding-generate", "vector-store"}
)


class InMemoryRagQuotaGuard:
    """Applies separate ingestion and query budgets per client."""

    def __init__(self, *, limiter: SlidingWindowRateLimiter, settings: Settings) -> None:
        self._limiter = limiter
        self._settings = settings

    async def check(self, *, scope: str, identifier: str) -> None:
        if not self._settings.rate_limit_enabled:
            return
        setting = (
            "runtime_rag_ingest_rate_limit"
            if scope in _INGEST_SCOPES
            else "runtime_rag_query_rate_limit"
        )
        spec = RateLimitSpec(getattr(self._settings, setting))
        retry_after = await self._limiter.hit(key=f"rag:{scope}:{identifier}", spec=spec)
        if retry_after is not None:
            raise RateLimitedError(retry_after_seconds=retry_after)
