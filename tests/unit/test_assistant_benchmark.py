from __future__ import annotations

from pathlib import Path

from app.application.assistant.benchmark import (
    BENCHMARK_CATEGORIES,
    category_ids,
    passes_thresholds,
    thresholds_for,
)
from app.tools.assistant_benchmark import (
    evaluate_category,
    evaluation_summary,
    run_deterministic_evaluation,
)


def test_all_required_benchmark_categories_are_declared() -> None:
    ids = category_ids()
    assert len(ids) == 16
    assert len(set(ids)) == 16
    assert "unsupported-map-3d-animation" in ids
    assert all(category.viewports for category in BENCHMARK_CATEGORIES)
    assert thresholds_for(BENCHMARK_CATEGORIES[0])["overall"] == 85


def test_every_supported_fixture_passes_and_unsupported_fails_transparently() -> None:
    for category in BENCHMARK_CATEGORIES:
        outcome = evaluate_category(category)
        assert outcome.passed is True, category.id
        if category.supported:
            assert outcome.report.label == "verified-high-fidelity"
            assert outcome.report.overallScore >= 85
        else:
            assert outcome.report.label == "unsupported-fidelity"
            assert outcome.report.overallScore == 0


def test_deterministic_evaluation_emits_only_aggregate_results() -> None:
    outcomes = run_deterministic_evaluation()
    summary = evaluation_summary(outcomes)
    assert summary["passed"] == 16
    assert summary["failed"] == 0
    assert summary["budget"]["maxModelCalls"] == 7
    for result in summary["results"]:
        assert len(result["categoryScores"]) == 8
        assert "contentBase64" not in str(result)
        assert "prompt" not in result
        assert result["referenceCount"] == 0


def test_no_fixture_specific_prompt_or_compiler_logic_in_production() -> None:
    root = Path(__file__).parents[2] / "app"
    forbidden = ("task-board", "task_board", "5875484d", "YOUR TASKS", "task-manager")
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if any(token in text for token in forbidden):
            offenders.append(str(path.relative_to(root)))
    assert offenders == []


def test_thresholds_reject_a_major_issue_even_with_high_score() -> None:
    category = BENCHMARK_CATEGORIES[0]
    outcome = evaluate_category(category)
    assert passes_thresholds(category, outcome.report) is True
    weakened = type(
        "Report",
        (),
        {
            "passed": False,
            "overallScore": 95,
            "categoryScores": {key: 95 for key in outcome.report.categoryScores},
            "issues": (),
        },
    )()
    assert passes_thresholds(category, weakened) is False
