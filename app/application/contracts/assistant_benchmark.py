"""Aggregate-only evaluation records for the assistant design pipeline."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.application.assistant.versions import BENCHMARK_RESULT_CONTRACT_VERSION

Score = Annotated[float, Field(ge=0, le=100)]
Count = Annotated[int, Field(ge=0)]
Duration = Annotated[int, Field(ge=0, le=3_600_000)]


class AggregateModel(BaseModel):
    """Strict base preventing arbitrary content-bearing fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)


class AssistantBenchmarkCategoryScores(AggregateModel):
    productCompleteness: Score
    composition: Score
    alignmentAndSpacing: Score
    typographyAndHierarchy: Score
    componentProportionsAndStates: Score
    colorSurfacesAndIcons: Score
    responsiveStrategy: Score
    referenceFidelity: Score


class AssistantBenchmarkIssueCounts(AggregateModel):
    deterministic: Count = 0
    severe: Count = 0
    repairable: Count = 0
    unsupported: Count = 0


class AssistantBenchmarkStageDurations(AggregateModel):
    referenceAnalysis: Duration = 0
    designIntent: Duration = 0
    feasibility: Duration = 0
    blueprint: Duration = 0
    compilation: Duration = 0
    deterministicVerification: Duration = 0
    visualCritique: Duration = 0
    repair: Duration = 0
    total: Duration


class AssistantDesignBenchmarkResultV1(AggregateModel):
    """One non-content benchmark outcome safe for telemetry or comparison."""

    version: Literal[1] = BENCHMARK_RESULT_CONTRACT_VERSION
    fixtureId: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
    recordedAt: datetime
    pipelineVersion: Annotated[int, Field(ge=1, le=100)]
    projectSchemaVersion: Annotated[int, Field(ge=1, le=10_000)]
    manifestVersion: Annotated[int, Field(ge=1, le=10_000)]
    layoutVersion: Annotated[int, Field(ge=1, le=10_000)]
    providerId: Annotated[str, Field(min_length=1, max_length=100)]
    modelId: Annotated[str, Field(min_length=1, max_length=200)]
    status: Literal[
        "verified-high-fidelity",
        "verified-responsive",
        "review-incomplete",
        "unsupported-fidelity",
        "failed",
    ]
    overallScore: Score
    categoryScores: AssistantBenchmarkCategoryScores
    issueCounts: AssistantBenchmarkIssueCounts
    stageDurationsMs: AssistantBenchmarkStageDurations
    repairCount: Annotated[int, Field(ge=0, le=20)] = 0
    referenceCount: Annotated[int, Field(ge=0, le=100)] = 0
    referenceBytes: Annotated[int, Field(ge=0, le=100_000_000)] = 0
    referencePixels: Annotated[int, Field(ge=0, le=1_000_000_000)] = 0
