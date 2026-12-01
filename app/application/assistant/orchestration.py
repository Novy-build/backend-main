"""Application-layer orchestration primitives for the V2 design pipeline.

Remote model bodies, prompts, and provider details never enter this module. It
only enforces a shared call budget, records safe stage outcomes, and translates
cancellation/timeouts into stable domain errors.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

from app.application.contracts.assistant_orchestration import (
    AssistantCallBudget,
    AssistantStageId,
    AssistantStageOutcome,
)
from app.domain.errors import (
    AssistantOperationCancelledError,
    AssistantProviderTimeoutError,
    AssistantStageBudgetExceededError,
)

T = TypeVar("T")


@dataclass
class AssistantStageLedger:
    """Tracks calls and stage outcomes for one explicitly selected provider."""

    budget: AssistantCallBudget
    expected_model_id: str | None
    outcomes: list[AssistantStageOutcome] = field(default_factory=list)
    model_calls: int = 0

    def begin(self, stage: AssistantStageId, *, repair: bool = False) -> None:
        if self.model_calls >= self.budget.max_model_calls:
            raise AssistantStageBudgetExceededError(
                "The assistant reached its total model-call limit.",
                details={"stage": stage},
            )
        existing = next((item for item in self.outcomes if item.id == stage), None)
        if repair:
            if existing is None:
                self.outcomes.append(
                    AssistantStageOutcome(id=stage, status="repaired", attempts=1, repaired=True)
                )
                return
            stage_repairs = sum(1 for item in self.outcomes if item.repaired)
            if stage_repairs >= self.budget.max_repair_attempts:
                raise AssistantStageBudgetExceededError(
                    "The assistant reached its repair-call limit.",
                    details={"stage": stage},
                )
            existing.attempts += 1
            existing.repaired = True
            existing.status = "repaired"
            return
        if existing is None:
            self.outcomes.append(
                AssistantStageOutcome(id=stage, status="passed", attempts=1, repaired=False)
            )
            return
        existing.attempts += 1

    def record_call(self, *, model_id: str | None) -> None:
        if model_id != self.expected_model_id:
            raise AssistantStageBudgetExceededError(
                "A pipeline stage used a different model than the one selected.",
                details={"stage": "model-selection"},
            )
        self.model_calls += 1

    def skip(self, stage: AssistantStageId) -> None:
        if not any(item.id == stage for item in self.outcomes):
            self.outcomes.append(AssistantStageOutcome(id=stage, status="skipped", attempts=0))

    def fail(self, stage: AssistantStageId) -> None:
        if not any(item.id == stage for item in self.outcomes):
            self.outcomes.append(AssistantStageOutcome(id=stage, status="failed", attempts=0))
        else:
            next(item for item in self.outcomes if item.id == stage).status = "failed"

    def snapshot(self) -> tuple[AssistantStageOutcome, ...]:
        return tuple(item.model_copy(deep=True) for item in self.outcomes)


async def call_model_stage(
    ledger: AssistantStageLedger,
    stage: AssistantStageId,
    call: Callable[[], Awaitable[tuple[str, str | None]]],
    *,
    repair: bool = False,
    timeout_seconds: float | None = None,
) -> str:
    """Run one bounded model call and return only its response body."""
    ledger.begin(stage, repair=repair)
    timeout = timeout_seconds or ledger.budget.stage_timeout_seconds
    try:
        async with asyncio.timeout(timeout):
            content, model_id = await call()
    except TimeoutError as exc:
        ledger.fail(stage)
        raise AssistantProviderTimeoutError(
            f"The selected assistant model timed out during {stage}.",
            details={"stage": stage},
        ) from exc
    except asyncio.CancelledError as exc:
        ledger.fail(stage)
        raise AssistantOperationCancelledError(
            f"The assistant request was cancelled during {stage}.",
            details={"stage": stage},
        ) from exc
    ledger.record_call(model_id=model_id)
    return content


def validate_trace(
    trace: Sequence[AssistantStageOutcome],
    *,
    mode: str,
    call_count: int,
    budget: AssistantCallBudget,
) -> None:
    """Fail closed when a call trace violates its declared limits."""
    if call_count > budget.max_model_calls:
        raise AssistantStageBudgetExceededError(
            "The assistant exceeded its total model-call limit.",
            details={"qualityMode": mode},
        )
    if any(item.attempts > budget.max_model_calls for item in trace):
        raise AssistantStageBudgetExceededError(
            "A pipeline stage exceeded its call limit.",
            details={"qualityMode": mode},
        )
    if any(item.repaired and item.attempts > budget.max_repair_attempts for item in trace):
        raise AssistantStageBudgetExceededError(
            "A pipeline stage exceeded its repair limit.",
            details={"qualityMode": mode},
        )


def safe_stage_payload(stage: AssistantStageId, payload: Any) -> dict[str, Any]:
    """Keep repaired prompts machine-readable but free of model prose."""
    return {"stage": stage, "payload": payload}
