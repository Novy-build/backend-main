from __future__ import annotations

import asyncio
from typing import Any

import pytest
from app.application.assistant.orchestration import (
    AssistantStageLedger,
    call_model_stage,
    validate_trace,
)
from app.application.contracts.assistant_orchestration import (
    AssistantCallBudget,
    AssistantStageOutcome,
    call_budget_for,
)
from app.domain.errors import (
    AssistantOperationCancelledError,
    AssistantProviderQuotaExceededError,
    AssistantProviderTimeoutError,
    AssistantStageBudgetExceededError,
)


def test_budgets_are_explicit_and_bounded() -> None:
    standard = call_budget_for("standard")
    high = call_budget_for("high-fidelity")
    assert standard.max_model_calls == 4
    assert standard.max_repair_attempts == 1
    assert high.max_model_calls == 7
    assert high.max_repair_attempts == 2
    standard.max_model_calls = 99
    assert call_budget_for("standard").max_model_calls == 4


@pytest.mark.asyncio
async def test_shared_ledger_enforces_call_and_repair_ceilings() -> None:
    ledger = AssistantStageLedger(
        budget=AssistantCallBudget(
            max_model_calls=2,
            max_repair_attempts=1,
            stage_timeout_seconds=1,
            total_timeout_seconds=2,
        ),
        expected_model_id="model-a",
    )
    assert await call_model_stage(
        ledger, "design-intent", lambda: _respond("{}", "model-a")
    ) == "{}"
    assert await call_model_stage(
        ledger, "blueprint", lambda: _respond("{}", "model-a"), repair=True
    ) == "{}"
    with pytest.raises(AssistantStageBudgetExceededError):
        await call_model_stage(
            ledger, "verification", lambda: _respond("{}", "model-a")
        )


@pytest.mark.asyncio
async def test_ledger_rejects_a_stage_that_switches_model() -> None:
    ledger = AssistantStageLedger(
        budget=call_budget_for("high-fidelity"), expected_model_id="model-a"
    )
    with pytest.raises(AssistantStageBudgetExceededError) as captured:
        await call_model_stage(
            ledger, "design-intent", lambda: _respond("{}", "model-b")
        )
    assert captured.value.details == {"stage": "model-selection"}


@pytest.mark.asyncio
async def test_ledger_maps_timeout_and_cancellation_to_stable_codes() -> None:
    async def timeout() -> tuple[str, str | None]:
        await asyncio.sleep(0.05)
        return "{}", "model-a"

    async def cancel() -> tuple[str, str | None]:
        raise asyncio.CancelledError

    timeout_ledger = AssistantStageLedger(
        budget=AssistantCallBudget(
            max_model_calls=2,
            max_repair_attempts=0,
            stage_timeout_seconds=0.001,
            total_timeout_seconds=1,
        ),
        expected_model_id="model-a",
    )
    with pytest.raises(AssistantProviderTimeoutError) as captured:
        await call_model_stage(timeout_ledger, "reference-analysis", timeout)
    assert captured.value.details == {"stage": "reference-analysis"}

    cancel_ledger = AssistantStageLedger(
        budget=call_budget_for("high-fidelity"), expected_model_id="model-a"
    )
    with pytest.raises(AssistantOperationCancelledError) as cancelled:
        await call_model_stage(cancel_ledger, "blueprint", cancel)
    assert cancelled.value.code == "assistant_operation_cancelled"


def test_trace_validation_fails_closed_on_excess_calls() -> None:
    budget = call_budget_for("high-fidelity")
    trace = (AssistantStageOutcome(id="blueprint", attempts=3, repaired=True),)
    with pytest.raises(AssistantStageBudgetExceededError):
        validate_trace(trace, mode="high-fidelity", call_count=3, budget=budget)


async def _respond(content: str, model_id: str) -> tuple[str, str | None]:
    await asyncio.sleep(0)
    return content, model_id


@pytest.mark.asyncio
async def test_quota_error_preserves_failing_stage_without_fallback() -> None:
    from tests.unit.test_assistant_design_pipeline import Phase2Model, service

    class QuotaModel(Phase2Model):
        async def complete(self, *args: Any, **kwargs: Any) -> str:
            properties = kwargs.get("json_schema", {}).get("properties", {})
            if "referenceSummary" in properties:
                raise AssistantProviderQuotaExceededError()
            return await super().complete(*args, **kwargs)

    model = QuotaModel()
    assistant, owner_id = service(model)
    with pytest.raises(AssistantProviderQuotaExceededError):
        await assistant.generate(
            owner_id,
            project_id="project_tasks",
            prompt="Build this",
            images=[
                __import__(
                    "app.application.ports.assistant_model", fromlist=["AssistantImage"]
                ).AssistantImage("board.png", "image/png", b"image", width=10, height=10)
            ],
        )
    assert [call["stage"] for call in model.calls] == []
