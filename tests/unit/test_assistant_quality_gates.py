from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.application.assistant.compiler import compile_blueprint
from app.application.assistant.quality_gates import (
    CATEGORY_WEIGHTS,
    evaluate_quality_gates,
)
from app.application.assistant.verification import verify_compiled_blueprint
from app.application.contracts.assistant import AppBlueprintV1
from app.domain.entities.project import Project

from tests.assistant_fixtures import task_app_blueprint


def _project() -> Project:
    now = datetime(2026, 11, 25, tzinfo=UTC)
    return Project(
        id="quality_project",
        owner_id=uuid4(),
        name="Quality",
        project_type="app",
        schema_version=14,
        document={
            "schemaVersion": 14,
            "id": "quality_project",
            "name": "Quality",
            "createdAt": now.isoformat(),
            "updatedAt": now.isoformat(),
            "screens": [],
        },
        revision=1,
        created_at=now,
        updated_at=now,
    )


def _evaluate(payload: dict | None = None, **kwargs):
    project = _project()
    blueprint = AppBlueprintV1.model_validate(payload or task_app_blueprint())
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
    return evaluate_quality_gates(compiled, verification=verification, **kwargs)


def test_weights_match_the_approved_rubric() -> None:
    assert CATEGORY_WEIGHTS == {
        "productCompleteness": 0.15,
        "composition": 0.20,
        "alignmentAndSpacing": 0.15,
        "typographyAndHierarchy": 0.15,
        "componentProportionsAndStates": 0.10,
        "colorSurfacesAndIcons": 0.10,
        "responsiveStrategy": 0.10,
        "referenceFidelity": 0.05,
    }


def test_recorded_blueprint_passes_all_universal_gates() -> None:
    report = _evaluate()
    assert report.passed is True
    assert report.label == "verified-responsive"
    assert report.overallScore >= 80
    assert set(report.categoryScores) == set(CATEGORY_WEIGHTS)


def test_accessibility_and_layout_gates_report_bounded_issues() -> None:
    project = _project()
    blueprint = AppBlueprintV1.model_validate(task_app_blueprint())
    compiled = compile_blueprint(
        blueprint,
        project_id=project.id,
        project_name=project.name,
        project_type=project.project_type,
        base_revision=project.revision,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )
    nodes = compiled.document["screens"][0]["nodes"]
    nodes[0]["props"]["fontSize"] = 8
    for node in nodes:
        if node.get("type") == "button":
            node["props"].pop("label", None)
    report = evaluate_quality_gates(
        compiled, verification=verify_compiled_blueprint(compiled)
    )
    codes = {issue.code for issue in report.issues}
    assert "assistant-quality-small-text" in codes
    assert "assistant-quality-unlabelled-action" in codes
    assert report.passed is True  # minor issues reduce score but do not block


def test_low_contrast_and_unsupported_gates_block() -> None:
    project = _project()
    blueprint = AppBlueprintV1.model_validate(task_app_blueprint())
    compiled = compile_blueprint(
        blueprint,
        project_id=project.id,
        project_name=project.name,
        project_type=project.project_type,
        base_revision=project.revision,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )
    compiled.document["designSystem"]["colors"]["text"] = "#777777"
    compiled.document["designSystem"]["colors"]["canvas"] = "#888888"
    verification = verify_compiled_blueprint(compiled)
    report = evaluate_quality_gates(compiled, verification=verification)
    assert report.passed is False
    assert report.label == "failed"
    assert "assistant-quality-low-contrast" in {item.code for item in report.issues}

    unsupported = type("Feasibility", (), {"status": "blocked"})()
    blocked = evaluate_quality_gates(
        compiled, verification=verification, feasibility=unsupported
    )
    assert blocked.label == "unsupported-fidelity"
    assert blocked.passed is False


def test_high_fidelity_label_requires_completed_review() -> None:
    pending = _evaluate(quality_mode="high-fidelity", visual_review_status=None)
    assert pending.label == "review-incomplete"
    assert "assistant-quality-review-incomplete" in {item.code for item in pending.issues}

    reviewed = _evaluate(quality_mode="high-fidelity", visual_review_status="reviewed")
    assert reviewed.label == "review-incomplete"  # no critique supplied
    assert reviewed.passed is False or reviewed.label == "review-incomplete"
