"""In-memory aggregate operations metrics for the builder assistant.

This registry deliberately accepts counts, durations, stable codes, and selected
provider/model identifiers only. Prompts, OCR, filenames, blueprints, images,
captures, provider responses, records, tokens, and cookies have no fields here.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

AssistantOperation = Literal["generate", "visual-review", "accept"]


@dataclass(frozen=True, slots=True)
class AssistantOperationMetric:
    operation: AssistantOperation
    success: bool
    duration_ms: int
    provider_id: str
    model_id: str
    quality_mode: str
    error_code: str
    reference_count: int = 0
    reference_bytes: int = 0
    reference_pixels: int = 0
    repair_count: int = 0
    deterministic_issue_count: int = 0
    visual_score: int | None = None


@dataclass(frozen=True, slots=True)
class AssistantOperationsSnapshot:
    total: int
    succeeded: int
    failed: int
    average_duration_ms: int
    p95_duration_ms: int
    by_operation: dict[str, int]
    by_error_code: dict[str, int]
    alerts: tuple[str, ...]

    def public_payload(self) -> dict[str, object]:
        return {
            "total": self.total,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "averageDurationMs": self.average_duration_ms,
            "p95DurationMs": self.p95_duration_ms,
            "byOperation": dict(self.by_operation),
            "byErrorCode": dict(self.by_error_code),
            "alerts": list(self.alerts),
            "contentFieldsRecorded": False,
        }


@dataclass
class AssistantOperationsRegistry:
    """Bounded process-local metrics suitable for health/operations scraping."""

    max_samples: int = 1_000
    failure_rate_alert: float = 0.25
    p95_latency_alert_ms: int = 240_000
    _samples: list[AssistantOperationMetric] = field(default_factory=list)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def record(self, metric: AssistantOperationMetric) -> None:
        async with self._lock:
            self._samples.append(metric)
            if len(self._samples) > self.max_samples:
                del self._samples[: len(self._samples) - self.max_samples]

    async def snapshot(self) -> AssistantOperationsSnapshot:
        async with self._lock:
            samples = tuple(self._samples)
        total = len(samples)
        succeeded = sum(1 for item in samples if item.success)
        failed = total - succeeded
        durations = sorted(item.duration_ms for item in samples)
        average = round(sum(durations) / total) if total else 0
        p95_index = max(0, round(0.95 * total) - 1)
        p95 = durations[p95_index] if durations else 0
        alerts: list[str] = []
        if total >= 10 and failed / total >= self.failure_rate_alert:
            alerts.append("assistant-failure-rate-high")
        if total >= 5 and p95 >= self.p95_latency_alert_ms:
            alerts.append("assistant-p95-latency-high")
        if any(item.error_code == "assistant_stage_budget_exceeded" for item in samples):
            alerts.append("assistant-stage-budget-exceeded")
        return AssistantOperationsSnapshot(
            total=total,
            succeeded=succeeded,
            failed=failed,
            average_duration_ms=average,
            p95_duration_ms=p95,
            by_operation=dict(Counter(item.operation for item in samples)),
            by_error_code=dict(
                Counter(item.error_code for item in samples if item.error_code)
            ),
            alerts=tuple(alerts),
        )
