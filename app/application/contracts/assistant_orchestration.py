"""Explicit quality modes and traceable stage outcomes for assistant generation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AssistantQualityMode = Literal["standard", "high-fidelity"]
AssistantStageStatus = Literal["passed", "repaired", "skipped", "failed"]
AssistantStageId = Literal[
    "reference-analysis",
    "design-intent",
    "feasibility",
    "blueprint",
    "compile",
    "verification",
    "v2-blueprint",
    "visual-critique",
    "visual-repair",
]


class AssistantCallBudget(BaseModel):
    """Hard per-request ceilings for a selected quality mode."""

    model_config = ConfigDict(extra="forbid")

    max_model_calls: int = Field(ge=1, le=7)
    max_repair_attempts: int = Field(ge=0, le=2)
    stage_timeout_seconds: float = Field(gt=0, le=120)
    total_timeout_seconds: float = Field(gt=0, le=300)


class AssistantStageOutcome(BaseModel):
    """Safe, provider-body-free metadata for one pipeline stage."""

    model_config = ConfigDict(extra="forbid")

    id: AssistantStageId
    status: AssistantStageStatus = "passed"
    attempts: int = Field(default=1, ge=0, le=7)
    repaired: bool = False


STANDARD_CALL_BUDGET = AssistantCallBudget(
    max_model_calls=4,
    max_repair_attempts=1,
    stage_timeout_seconds=120,
    total_timeout_seconds=300,
)
HIGH_FIDELITY_CALL_BUDGET = AssistantCallBudget(
    max_model_calls=7,
    max_repair_attempts=2,
    stage_timeout_seconds=120,
    total_timeout_seconds=300,
)


def call_budget_for(mode: AssistantQualityMode) -> AssistantCallBudget:
    """Return an immutable copy of the ceiling for an explicit quality mode."""
    budget = HIGH_FIDELITY_CALL_BUDGET if mode == "high-fidelity" else STANDARD_CALL_BUDGET
    return budget.model_copy(deep=True)
