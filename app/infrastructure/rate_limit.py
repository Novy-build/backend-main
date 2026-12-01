"""In-process sliding-window rate limiting for a single backend instance.

The interface is intentionally small so a shared store can replace it when the
backend scales horizontally. Auth, generation, runtime, and email scopes use
separate keys.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections import defaultdict, deque

_PERIOD_SECONDS = {
    "second": 1.0,
    "minute": 60.0,
    "hour": 3600.0,
}


class RateLimitSpec:
    __slots__ = ("limit", "raw", "window_seconds")

    def __init__(self, raw: str) -> None:
        self.raw = raw
        count_text, separator, period = raw.partition("/")
        if not separator or period not in _PERIOD_SECONDS:
            raise ValueError(f"Invalid rate limit: {raw!r}")
        try:
            self.limit = int(count_text)
        except ValueError:
            raise ValueError(f"Invalid rate limit: {raw!r}") from None
        if self.limit <= 0:
            raise ValueError(f"Invalid rate limit: {raw!r}")
        self.window_seconds = _PERIOD_SECONDS[period]


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def hit(self, *, key: str, spec: RateLimitSpec) -> int | None:
        """Record an attempt. Return retry-after seconds when limited."""
        now = time.monotonic()
        cutoff = now - spec.window_seconds

        async with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()

            if len(events) >= spec.limit:
                retry_after = max(1, math.ceil(events[0] + spec.window_seconds - now))
                return retry_after

            events.append(now)
            if not events:
                self._events.pop(key, None)
            return None

    async def reset(self) -> None:
        async with self._lock:
            self._events.clear()
