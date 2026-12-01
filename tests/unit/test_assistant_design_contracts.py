from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.application.contracts.assistant_design import DesignIntentV1, ReferenceAnalysisV1
from pydantic import ValidationError

from tests.assistant_fixtures import design_intent, reference_analysis

FIXTURES = Path(__file__).parents[1] / "fixtures" / "assistant_design"


@pytest.mark.unit
def test_recorded_task_board_is_three_screens_with_chrome_and_labels_excluded() -> None:
    analysis = ReferenceAnalysisV1.model_validate_json(
        (FIXTURES / "phase2" / "task-board.reference-analysis.json").read_text("utf-8")
    )

    assert analysis.boardType == "multi-screen"
    assert [frame.screenRole for frame in analysis.frames] == [
        "task-list",
        "task-create",
        "task-detail",
    ]
    assert {frame.inferredViewport.viewportClass for frame in analysis.frames} == {"mobile"}
    assert all(frame.theme == "light" for frame in analysis.frames)
    assert all(frame.deviceChromeRegions for frame in analysis.frames)
    assert {annotation.kind for annotation in analysis.annotations} == {"board-label"}
    assert all(
        region.role not in {"annotation", "status-bar"}
        for frame in analysis.frames
        for region in frame.contentRegions
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda payload: payload.update({"reasoning": "private chain of thought"}), "Extra inputs"),
        (
            lambda payload: payload["frames"][0]["bounds"].update({"x": 900, "width": 200}),
            "must fit",
        ),
        (
            lambda payload: payload["frames"].append(dict(payload["frames"][0])),
            "keys must be unique",
        ),
        (
            lambda payload: payload.update({"boardType": "single-frame"}),
            "exactly one frame",
        ),
    ],
)
def test_reference_analysis_rejects_extra_private_and_invalid_evidence(
    mutate: object,
    message: str,
) -> None:
    payload = reference_analysis(image_count=2)
    mutate(payload)  # type: ignore[operator]

    with pytest.raises(ValidationError, match=message):
        ReferenceAnalysisV1.model_validate(payload)


@pytest.mark.unit
def test_multi_breakpoint_analysis_preserves_tablet_and_desktop_classes() -> None:
    payload = reference_analysis(image_count=2)
    payload["frames"][0]["inferredViewport"].update(
        {"width": 768, "height": 1024, "viewportClass": "tablet", "confidence": 0.94}
    )
    payload["frames"][1]["inferredViewport"].update(
        {"width": 1440, "height": 900, "viewportClass": "desktop", "confidence": 0.98}
    )

    analysis = ReferenceAnalysisV1.model_validate(payload)

    assert analysis.boardType == "multi-breakpoint"
    assert [frame.inferredViewport.viewportClass for frame in analysis.frames] == [
        "tablet",
        "desktop",
    ]
    assert [frame.inferredViewport.width for frame in analysis.frames] == [768, 1440]


@pytest.mark.unit
def test_analysis_records_low_confidence_ambiguity_without_inventing_a_frame() -> None:
    payload = reference_analysis()
    payload["confidence"] = 0.35
    payload["ambiguities"] = [
        {
            "topic": "Secondary navigation",
            "description": "The lower edge is partially obscured.",
            "affectedFrameKeys": ["frame_0"],
            "confidence": 0.25,
        }
    ]

    analysis = ReferenceAnalysisV1.model_validate(payload)

    assert len(analysis.frames) == 1
    assert analysis.ambiguities[0].confidence == 0.25


@pytest.mark.unit
def test_design_intent_is_strict_and_independent_of_blueprint_implementation_fields() -> None:
    payload = design_intent(frame_keys=["frame_0"])
    intent = DesignIntentV1.model_validate(payload)
    schema = json.dumps(DesignIntentV1.model_json_schema())

    assert intent.projectArchetype == "productivity"
    assert "components" not in schema
    assert "workflows" not in schema
    assert "collectionKey" not in schema
    assert "AppBlueprint" not in schema

    payload["screens"][0]["components"] = [{"type": "button"}]
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        DesignIntentV1.model_validate(payload)


@pytest.mark.unit
def test_design_intent_rejects_invalid_navigation_scales_and_region_depth() -> None:
    invalid_navigation = design_intent()
    invalid_navigation["navigation"] = [
        {
            "sourceScreenKey": "tasks",
            "targetScreenKey": "missing",
            "trigger": "Open",
            "intent": "Open a missing screen.",
        }
    ]
    with pytest.raises(ValidationError, match="declared screens"):
        DesignIntentV1.model_validate(invalid_navigation)

    invalid_scale = design_intent()
    invalid_scale["visualSystem"]["spacingScale"] = [4, 16, 8]
    with pytest.raises(ValidationError, match="unique and ascending"):
        DesignIntentV1.model_validate(invalid_scale)

    excessive_depth = design_intent()
    region = excessive_depth["screens"][0]["regions"][0]
    for depth in range(6):
        child = {**region, "key": f"child_{depth}", "children": []}
        region["children"] = [child]
        region = child
    with pytest.raises(ValidationError, match="five nesting levels"):
        DesignIntentV1.model_validate(excessive_depth)
