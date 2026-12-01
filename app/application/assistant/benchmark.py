"""Universal benchmark categories, thresholds, and aggregate-only results."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from app.application.assistant.quality_gates import CATEGORY_WEIGHTS, QualityGateReport
from app.application.assistant.versions import BENCHMARK_RESULT_CONTRACT_VERSION
from app.application.contracts.assistant_benchmark import (
    AssistantBenchmarkCategoryScores,
    AssistantDesignBenchmarkResultV1,
)
from app.application.contracts.assistant_orchestration import call_budget_for

BenchmarkCategoryId = Literal[
    "mobile-crud-task-app",
    "mobile-auth-onboarding",
    "tablet-split-view-productivity",
    "desktop-analytics-dashboard",
    "desktop-administration-table",
    "responsive-saas-landing",
    "editorial-portfolio",
    "ecommerce-product-detail",
    "chat-document-workspace",
    "dark-mode-application",
    "mixed-theme-design-board",
    "multi-viewport-same-page",
    "multi-screen-board",
    "rough-wireframe",
    "low-resolution-reference",
    "unsupported-map-3d-animation",
]


@dataclass(frozen=True, slots=True)
class BenchmarkCategory:
    id: BenchmarkCategoryId
    label: str
    viewports: tuple[Literal["mobile", "tablet", "desktop"], ...]
    requires_visual_review: bool
    supported: bool


BENCHMARK_CATEGORIES: tuple[BenchmarkCategory, ...] = (
    BenchmarkCategory(
        "mobile-crud-task-app", "Mobile CRUD/task app", ("mobile",), True, True
    ),
    BenchmarkCategory(
        "mobile-auth-onboarding", "Mobile authentication/onboarding", ("mobile",), True, True
    ),
    BenchmarkCategory(
        "tablet-split-view-productivity", "Tablet split-view productivity", ("tablet",), True, True
    ),
    BenchmarkCategory(
        "desktop-analytics-dashboard", "Desktop analytics dashboard", ("desktop",), True, True
    ),
    BenchmarkCategory(
        "desktop-administration-table", "Dense desktop administration table",
        ("desktop",), True, True,
    ),
    BenchmarkCategory(
        "responsive-saas-landing", "Responsive SaaS landing page",
        ("mobile", "tablet", "desktop"), True, True,
    ),
    BenchmarkCategory(
        "editorial-portfolio", "Editorial portfolio", ("mobile", "desktop"), True, True
    ),
    BenchmarkCategory(
        "ecommerce-product-detail", "E-commerce product/detail flow",
        ("mobile", "desktop"), True, True,
    ),
    BenchmarkCategory(
        "chat-document-workspace", "Chat/document workspace",
        ("tablet", "desktop"), True, True,
    ),
    BenchmarkCategory(
        "dark-mode-application", "Dark-mode application", ("mobile", "desktop"), True, True
    ),
    BenchmarkCategory(
        "mixed-theme-design-board", "Mixed light/dark design board",
        ("mobile", "desktop"), True, True,
    ),
    BenchmarkCategory(
        "multi-viewport-same-page", "Same page at mobile/tablet/desktop",
        ("mobile", "tablet", "desktop"), True, True,
    ),
    BenchmarkCategory(
        "multi-screen-board", "Multi-screen board",
        ("mobile", "tablet", "desktop"), True, True,
    ),
    BenchmarkCategory(
        "rough-wireframe", "Rough wireframe", ("mobile", "desktop"), True, True
    ),
    BenchmarkCategory(
        "low-resolution-reference", "Low-resolution/cropped reference", ("mobile",), True, True
    ),
    BenchmarkCategory(
        "unsupported-map-3d-animation", "Unsupported maps/3D/complex animation",
        ("mobile", "desktop"), False, False,
    ),
)

# Initial approved thresholds. They are intentionally conservative and are
# re-evaluated from recorded fixture failures, never from a single live run.
MIN_OVERALL_SCORE = 80
MIN_CATEGORY_SCORE = 70
MIN_HIGH_FIDELITY_SCORE = 85
SEVERE_ISSUE_LIMIT = 0


def category_ids() -> tuple[BenchmarkCategoryId, ...]:
    return tuple(item.id for item in BENCHMARK_CATEGORIES)


def thresholds_for(category: BenchmarkCategory) -> dict[str, int]:
    return {
        "overall": (
            MIN_HIGH_FIDELITY_SCORE if category.requires_visual_review else MIN_OVERALL_SCORE
        ),
        "category": MIN_CATEGORY_SCORE,
        "severeIssues": SEVERE_ISSUE_LIMIT,
    }


def passes_thresholds(category: BenchmarkCategory, report: QualityGateReport) -> bool:
    """Return whether a deterministic gate report meets the category thresholds."""
    thresholds = thresholds_for(category)
    severe = sum(1 for item in report.issues if item.severity in {"critical", "major"})
    if not report.passed or severe > thresholds["severeIssues"]:
        return not category.supported  # unsupported fixtures must fail transparently
    if report.overallScore < thresholds["overall"]:
        return not category.supported
    return all(
        score >= thresholds["category"] for score in report.categoryScores.values()
    ) or not category.supported


def build_aggregate_result(
    *,
    fixture_id: str,
    category: BenchmarkCategory,
    report: QualityGateReport,
    provider_id: str,
    model_id: str,
    stage_durations_ms: dict[str, int],
    repair_count: int = 0,
    reference_count: int = 0,
    reference_bytes: int = 0,
    reference_pixels: int = 0,
    recorded_at: datetime | None = None,
) -> AssistantDesignBenchmarkResultV1:
    """Build a content-free aggregate result safe for evaluation reports."""
    scores = report.categoryScores
    category_scores = AssistantBenchmarkCategoryScores(
        **{key: float(scores.get(key, 0)) for key in CATEGORY_WEIGHTS}
    )
    issues = report.public_payload()["issueCounts"]
    return AssistantDesignBenchmarkResultV1(
        fixtureId=fixture_id,
        recordedAt=recorded_at or datetime.now(UTC),
        pipelineVersion=BENCHMARK_RESULT_CONTRACT_VERSION,
        projectSchemaVersion=14,
        manifestVersion=2,
        layoutVersion=2,
        providerId=provider_id,
        modelId=model_id,
        status=report.label,
        overallScore=float(report.overallScore),
        categoryScores=category_scores,
        issueCounts={
            "deterministic": issues["total"],
            "severe": issues["critical"] + issues["major"],
            "repairable": 0,
            "unsupported": 0 if category.supported else 1,
        },
        stageDurationsMs={"total": sum(stage_durations_ms.values()), **stage_durations_ms},
        repairCount=repair_count,
        referenceCount=reference_count,
        referenceBytes=reference_bytes,
        referencePixels=reference_pixels,
    )


def evaluation_budget() -> dict[str, Any]:
    """Expose the hard live-evaluation ceilings in a serializable form."""
    budget = call_budget_for("high-fidelity")
    return {
        "maxModelCalls": budget.max_model_calls,
        "maxRepairAttempts": budget.max_repair_attempts,
        "stageTimeoutSeconds": budget.stage_timeout_seconds,
        "totalTimeoutSeconds": budget.total_timeout_seconds,
    }
