from __future__ import annotations

import pytest
from app.infrastructure.assistant.operations import (
    AssistantOperationMetric,
    AssistantOperationsRegistry,
)


def metric(
    *,
    success: bool = True,
    duration_ms: int = 100,
    error_code: str = "",
) -> AssistantOperationMetric:
    return AssistantOperationMetric(
        operation="generate",
        success=success,
        duration_ms=duration_ms,
        provider_id="opencode",
        model_id="gpt-6.1-terra",
        quality_mode="high-fidelity",
        error_code=error_code,
        reference_count=2,
        reference_bytes=2_048,
        reference_pixels=2_000_000,
    )


@pytest.mark.asyncio
async def test_operations_snapshot_is_aggregate_only_and_bounded() -> None:
    registry = AssistantOperationsRegistry(max_samples=100)
    for index in range(120):
        await registry.record(metric(duration_ms=index))

    snapshot = await registry.snapshot()
    payload = snapshot.public_payload()
    assert snapshot.total == 100
    assert payload["contentFieldsRecorded"] is False
    assert set(payload) == {
        "total",
        "succeeded",
        "failed",
        "averageDurationMs",
        "p95DurationMs",
        "byOperation",
        "byErrorCode",
        "alerts",
        "contentFieldsRecorded",
    }
    serialized = str(payload).lower()
    assert "prompt" not in serialized
    assert "base64" not in serialized
    assert "blueprint" not in serialized


@pytest.mark.asyncio
async def test_operations_alert_on_failure_latency_and_budget() -> None:
    registry = AssistantOperationsRegistry(
        failure_rate_alert=0.25,
        p95_latency_alert_ms=1_000,
    )
    for index in range(10):
        await registry.record(
            metric(
                success=index >= 4,
                duration_ms=2_000 if index == 9 else 100,
                error_code=(
                    "assistant_stage_budget_exceeded" if index == 0 else "provider_error"
                ),
            )
        )
    alerts = (await registry.snapshot()).alerts
    assert alerts == (
        "assistant-failure-rate-high",
        "assistant-p95-latency-high",
        "assistant-stage-budget-exceeded",
    )
