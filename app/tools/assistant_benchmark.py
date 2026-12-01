"""Deterministic and opt-in live evaluation helpers for the assistant pipeline.

CI uses only the deterministic path. Live provider calls require an explicit
environment opt-in and never write prompts, images, or provider responses.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.application.assistant.benchmark import (
    BENCHMARK_CATEGORIES,
    BenchmarkCategory,
    build_aggregate_result,
    evaluation_budget,
    passes_thresholds,
)
from app.application.assistant.capability_catalog import build_capability_catalog
from app.application.assistant.compiler import compile_blueprint
from app.application.assistant.design_pipeline import derive_design_intent
from app.application.assistant.feasibility import evaluate_feasibility
from app.application.assistant.quality_gates import evaluate_quality_gates
from app.application.assistant.v2_blueprint import derive_v2_blueprint
from app.application.assistant.verification import verify_compiled_blueprint
from app.application.contracts.assistant import AppBlueprintV1
from app.domain.entities.project import Project

LIVE_OPT_IN_ENV = "NOVY_ASSISTANT_BENCHMARK_LIVE"
LIVE_PASSWORD_ENV = "NOVY_OPENCODE_PASSWORD"  # noqa: S105 - environment variable name


@dataclass(frozen=True, slots=True)
class EvaluationOutcome:
    fixture_id: str
    category: BenchmarkCategory
    passed: bool
    result: Any
    report: Any


def synthetic_blueprint(category: BenchmarkCategory) -> AppBlueprintV1:
    """Build a generic blueprint from category metadata only.

    No category id, fixture name, or reference content is used to alter compiler
    or prompt behavior; only viewport hints and support metadata are reflected
    in the structural shape.
    """
    multi_screen = len(category.viewports) > 1
    sections = [
        {
            "key": "intro",
            "name": "Overview",
            "path": "/",
            "components": [
                {"key": "heading", "type": "text", "text": "Overview", "level": "display"},
                {"key": "field", "type": "input", "label": "Name", "placeholder": "Name"},
                {"key": "submit", "type": "button", "label": "Continue"},
            ],
            "workflows": (
                [
                    {
                        "key": "continue",
                        "name": "Continue",
                        "triggerComponentKey": "submit",
                        "event": "click",
                        "actions": [{"type": "navigate", "targetScreenKey": "detail"}],
                    }
                ]
                if multi_screen
                else []
            ),
        }
    ]
    if multi_screen:
        sections.append(
            {
                "key": "detail",
                "name": "Detail",
                "path": "/detail",
                "components": [
                    {"key": "detail_heading", "type": "text", "text": "Detail", "level": "display"},
                    {"key": "back", "type": "button", "label": "Back"},
                ],
                "workflows": [
                    {
                        "key": "back_home",
                        "name": "Back",
                        "triggerComponentKey": "back",
                        "event": "click",
                        "actions": [{"type": "navigate", "targetScreenKey": "intro"}],
                    }
                ],
            }
        )
    return AppBlueprintV1.model_validate(
        {
            "version": 1,
            "summary": f"A {category.label.lower()} interface.",
            "screens": sections,
            "collections": [
                {
                    "key": "items",
                    "name": "Items",
                    "fields": [
                        {"key": "title", "label": "Title", "type": "text", "required": True}
                    ],
                }
            ],
            "design": {
                "style": "product",
                "palette": "indigo",
                "typography": "modern-sans",
                "radius": "soft",
                "density": "comfortable",
                "fieldStyle": "outline",
            },
        }
    )


def _project() -> Project:
    now = datetime(2026, 11, 25, tzinfo=UTC)
    return Project(
        id="benchmark_project",
        owner_id="00000000-0000-0000-0000-000000000000",  # type: ignore[arg-type]
        name="Benchmark",
        project_type="app",
        schema_version=14,
        document={
            "schemaVersion": 14,
            "id": "benchmark_project",
            "name": "Benchmark",
            "createdAt": now.isoformat(),
            "updatedAt": now.isoformat(),
            "screens": [],
        },
        revision=1,
        created_at=now,
        updated_at=now,
    )


def evaluate_category(
    category: BenchmarkCategory,
    *,
    provider_id: str = "deterministic",
    model_id: str = "recorded-pipeline",
    quality_mode: str | None = None,
    visual_review_status: str | None = None,
    critique: Any | None = None,
    blocked: bool | None = None,
    recorded_at: datetime | None = None,
) -> EvaluationOutcome:
    """Compile and gate one category using deterministic inputs only."""
    project = _project()
    blueprint = synthetic_blueprint(category)
    effective_quality_mode = quality_mode or (
        "high-fidelity" if category.requires_visual_review else "standard"
    )
    compiled = compile_blueprint(
        blueprint,
        project_id=project.id,
        project_name=project.name,
        project_type=project.project_type,
        base_revision=project.revision,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )
    verification = verify_compiled_blueprint(compiled)
    feasibility = None
    if blocked if blocked is not None else not category.supported:
        feasibility = type("Feasibility", (), {"status": "blocked"})()
    effective_critique = critique
    effective_review_status = visual_review_status
    if (
        effective_critique is None
        and category.requires_visual_review
        and category.supported
        and effective_quality_mode != "standard"
    ):
        # Recorded, content-free critique baseline used only for deterministic CI.
        from app.application.contracts.assistant_visual import VisualCritiqueV1

        effective_critique = VisualCritiqueV1.model_validate(
            {
                "version": 1,
                "status": "approximate",
                "overallScore": 90,
                "categoryScores": [],
                "approximations": [],
                "issues": [],
                "summary": "Recorded deterministic visual baseline.",
            }
        )
        effective_review_status = "reviewed"
    report = evaluate_quality_gates(
        compiled,
        verification=verification,
        blueprint=blueprint,
        feasibility=feasibility,
        critique=effective_critique,
        quality_mode=effective_quality_mode,
        visual_review_status=effective_review_status,
    )
    result = build_aggregate_result(
        fixture_id=category.id,
        category=category,
        report=report,
        provider_id=provider_id,
        model_id=model_id,
        stage_durations_ms={"compilation": 0, "deterministicVerification": 0},
        recorded_at=recorded_at,
    )
    return EvaluationOutcome(
        fixture_id=category.id,
        category=category,
        passed=passes_thresholds(category, report),
        result=result,
        report=report,
    )


def run_deterministic_evaluation() -> list[EvaluationOutcome]:
    """Run every benchmark category without credentials or live providers."""
    return [
        evaluate_category(
            category,
            quality_mode="high-fidelity" if category.requires_visual_review else "standard",
        )
        for category in BENCHMARK_CATEGORIES
    ]


def live_opt_in_enabled() -> bool:
    return os.getenv(LIVE_OPT_IN_ENV, "").strip().lower() in {"1", "true", "yes"}


async def run_live_evaluation(model: Any) -> list[EvaluationOutcome]:
    """Run the selected model's design-intent stage for each category.

    Only aggregate results are returned. Prompts, responses, and media are not
    persisted by this helper.
    """
    outcomes: list[EvaluationOutcome] = []
    catalog = build_capability_catalog(blueprint_version=2)
    for category in BENCHMARK_CATEGORIES:
        blueprint = synthetic_blueprint(category)
        intent = await derive_design_intent(
            model=model,
            model_id=None,
            prompt=f"Design a {category.label.lower()} for {' and '.join(category.viewports)}.",
            project_type="app",
            project_context={"projectType": "app", "screens": [], "collections": []},
            conversation=[],
            analysis=None,
            image_only=False,
            timeout_seconds=60,
            max_repair_attempts=0,
        )
        feasibility = evaluate_feasibility(intent, catalog, project_type="app")
        v2 = derive_v2_blueprint(blueprint, intent=intent, feasibility=feasibility)
        project = _project()
        from app.application.assistant.v2_blueprint import compile_v2_blueprint

        compiled = compile_v2_blueprint(
            v2,
            project_id=project.id,
            project_name=project.name,
            project_type=project.project_type,
            base_revision=project.revision,
            created_at=project.created_at,
            updated_at=project.updated_at,
        ).compiled
        verification = verify_compiled_blueprint(compiled)
        report = evaluate_quality_gates(
            compiled,
            verification=verification,
            blueprint=v2,
            feasibility=feasibility,
            quality_mode="high-fidelity" if category.requires_visual_review else "standard",
            visual_review_status=None,
        )
        result = build_aggregate_result(
            fixture_id=category.id,
            category=category,
            report=report,
            provider_id="opencode",
            model_id="selected-model",
            stage_durations_ms={
                "designIntent": 0,
                "compilation": 0,
                "deterministicVerification": 0,
            },
        )
        outcomes.append(
            EvaluationOutcome(
                fixture_id=category.id,
                category=category,
                passed=passes_thresholds(category, report),
                result=result,
                report=report,
            )
        )
    return outcomes


def evaluation_summary(outcomes: list[EvaluationOutcome]) -> dict[str, Any]:
    return {
        "pipelineVersions": {
            "contract": 1,
            "project": 14,
            "manifest": 2,
            "layout": 2,
        },
        "budget": evaluation_budget(),
        "categories": [outcome.category.id for outcome in outcomes],
        "passed": sum(1 for outcome in outcomes if outcome.passed),
        "failed": sum(1 for outcome in outcomes if not outcome.passed),
        "results": [outcome.result.model_dump(mode="json") for outcome in outcomes],
    }
