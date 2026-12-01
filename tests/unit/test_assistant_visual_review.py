from __future__ import annotations

import json
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from app.application.assistant.visual_review import (
    CAPTURE_ROLE,
    REFERENCE_ROLE,
    VISUAL_CALL_BUDGET,
    capture_plan,
    ordered_review_images,
    validate_captures,
)
from app.application.contracts.assistant_v2 import AppBlueprintV2
from app.application.contracts.assistant_visual import VisualCritiqueV1
from app.application.ports.assistant_model import (
    AssistantCapabilityResult,
    AssistantImage,
    AssistantMessage,
)
from app.application.use_cases.assistant import AssistantService, _proposal_id
from app.domain.entities.project import Project
from app.domain.errors import (
    AssistantVisualReviewFailedError,
    InvalidAssistantProposalError,
    InvalidAssistantResponseError,
)
from app.infrastructure.persistence.in_memory_assistant_acceptance import (
    InMemoryAssistantAcceptanceRepository,
)
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryAppDataRepository,
    InMemoryProjectRepository,
    InMemoryProjectStore,
)
from PIL import Image

from tests.assistant_fixtures import design_intent

FIXTURES = Path(__file__).parents[1] / "fixtures" / "assistant_design" / "v1"


def png_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (8, 6), "white").save(output, format="PNG")
    return output.getvalue()


def image(role: str, order: int) -> AssistantImage:
    return AssistantImage(
        name=f"{role}_{order}.png",
        mime_type="image/png",
        data=png_bytes(),
        role=role,
        order=order,
        width=8,
        height=6,
    )


def critique_payload(
    status: str = "approximate", issues: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    return {
        "version": 1,
        "status": status,
        "overallScore": 78 if status != "match" else 90,
        "categoryScores": [
            {"category": "layout", "score": 80, "note": "Close overall."},
            {"category": "color", "score": 72, "note": "Palette is near."},
        ],
        "approximations": ["Custom icon set approximated."],
        "issues": issues or [],
        "summary": "The render broadly matches the reference.",
    }


class VisualModel:
    def __init__(self, *, invalid_critique: bool = False, invalid_repair: bool = False) -> None:
        self.invalid_critique = invalid_critique
        self.invalid_repair = invalid_repair
        self.calls: list[dict[str, Any]] = []

    async def complete(
        self,
        messages: list[AssistantMessage],
        *,
        json_mode: bool,
        json_schema: dict[str, Any] | None = None,
        variation: int = 0,
        images: list[AssistantImage] | None = None,
        model_id: str | None = None,
    ) -> str:
        properties = json_schema.get("properties", {}) if json_schema else {}
        stage = "visual-critique" if "categoryScores" in properties else "visual-repair"
        self.calls.append(
            {
                "stage": stage,
                "images": images or [],
                "modelId": model_id,
                "variation": variation,
            }
        )
        if stage == "visual-critique":
            return "{}" if self.invalid_critique else json.dumps(critique_payload())
        if self.invalid_repair:
            return "{}"
        baseline = json.loads(messages[-1].content)["baseline"]
        return json.dumps(baseline)

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        raise AssertionError("Probe is not used.")


class RepairModel(VisualModel):
    async def complete(self, messages: list[AssistantMessage], **kwargs: Any) -> str:
        result = await super().complete(messages, **kwargs)
        payload = json.loads(result)
        if kwargs.get("json_schema", {}).get("properties", {}).get("categoryScores"):
            payload["issues"] = [
                {
                    "code": "spacing-too-tight",
                    "message": "List rows are too tight.",
                    "severity": "minor",
                    "safeAlternative": "Increase row spacing.",
                }
            ]
        return json.dumps(payload)


def service(model: Any) -> tuple[AssistantService, Any, InMemoryProjectStore]:
    owner_id = uuid4()
    now = datetime(2026, 11, 25, tzinfo=UTC)
    store = InMemoryProjectStore()
    store.projects["project_visual"] = Project(
        id="project_visual",
        owner_id=owner_id,
        name="Tasks",
        project_type="app",
        schema_version=14,
        document={
            "schemaVersion": 14,
            "id": "project_visual",
            "name": "Tasks",
            "createdAt": now.isoformat(),
            "updatedAt": now.isoformat(),
            "screens": [{"id": "screen_home", "name": "Home", "path": "/", "nodes": []}],
        },
        revision=1,
        created_at=now,
        updated_at=now,
    )
    return (
        AssistantService(
            model=model,
            projects=InMemoryProjectRepository(store),
            app_data=InMemoryAppDataRepository(store),
            acceptance=InMemoryAssistantAcceptanceRepository(store),
            max_repair_attempts=0,
            design_pipeline_v2=True,
            design_stage_timeout_seconds=1,
            design_stage_max_repair_attempts=0,
        ),
        owner_id,
        store,
    )


def v2_blueprint() -> AppBlueprintV2:
    from app.application.assistant.capability_catalog import build_capability_catalog
    from app.application.assistant.feasibility import evaluate_feasibility
    from app.application.assistant.v2_blueprint import derive_v2_blueprint
    from app.application.contracts.assistant import AppBlueprintV1
    from app.application.contracts.assistant_design import DesignIntentV1

    source = json.loads((FIXTURES / "task-board.blueprint.json").read_text(encoding="utf-8"))
    v1 = AppBlueprintV1.model_validate(source)
    intent = DesignIntentV1.model_validate(design_intent())
    feasibility = evaluate_feasibility(intent, build_capability_catalog(), project_type="app")
    return derive_v2_blueprint(v1, intent=intent, feasibility=feasibility)


def compiled_screen_ids(blueprint: AppBlueprintV2) -> tuple[str, ...]:
    from datetime import UTC, datetime

    from app.application.assistant.v2_blueprint import compile_v2_blueprint

    now = datetime(2026, 11, 25, tzinfo=UTC)
    compiled = compile_v2_blueprint(
        blueprint,
        project_id="project_visual",
        project_name="Tasks",
        project_type="app",
        base_revision=1,
        created_at=now,
        updated_at=now,
    ).compiled
    return tuple(
        str(screen["id"])
        for screen in compiled.document.get("screens", [])
        if isinstance(screen, dict)
    )


def review_inputs(
    blueprint: AppBlueprintV2,
) -> tuple[list[AssistantImage], list[tuple[str, str, AssistantImage]]]:
    references = [image(REFERENCE_ROLE, 0)]
    plan = capture_plan(blueprint, screen_ids=compiled_screen_ids(blueprint))
    captures = [
        (item.screenKey, item.viewport, image(CAPTURE_ROLE, index))
        for index, item in enumerate(plan)
    ]
    return references, captures


def test_review_images_are_ordered_originals_before_renders() -> None:
    references = [image(REFERENCE_ROLE, 0), image(REFERENCE_ROLE, 1)]
    captures = [image(CAPTURE_ROLE, 0)]
    ordered = ordered_review_images(references, captures)
    assert [item.role for item in ordered] == [
        REFERENCE_ROLE,
        REFERENCE_ROLE,
        CAPTURE_ROLE,
    ]
    assert [item.order for item in ordered] == [0, 1, 2]


def test_capture_plan_is_bounded_and_validate_captures_fails_closed() -> None:
    blueprint = v2_blueprint()
    plan = capture_plan(blueprint, screen_ids=compiled_screen_ids(blueprint))
    assert len(plan) == 6
    assert {(item.screenKey, item.viewport) for item in plan}
    _, captures = review_inputs(blueprint)
    validate_captures(captures, plan)
    with pytest.raises(AssistantVisualReviewFailedError):
        validate_captures(captures[:-1], plan)
    with pytest.raises(AssistantVisualReviewFailedError):
        validate_captures([*captures, captures[0]], plan)


def test_visual_critique_contract_rejects_inconsistent_scores() -> None:
    payload = critique_payload(status="match")
    payload["overallScore"] = 40
    with pytest.raises(ValueError):
        VisualCritiqueV1.model_validate(payload)


@pytest.mark.asyncio
async def test_visual_review_reaches_verified_result_without_repair() -> None:
    model = VisualModel()
    assistant, owner_id, _ = service(model)
    blueprint = v2_blueprint()
    proposal_id = _proposal_id("project_visual", 1, blueprint)
    references, captures = review_inputs(blueprint)

    proposal = await assistant.review_visual(
        owner_id,
        project_id="project_visual",
        proposal_id=proposal_id,
        base_revision=1,
        blueprint=blueprint,
        references=references,
        captures=captures,
        provider_id="ollama",
        model_id="vision-model",
        quality_mode="high-fidelity",
    )

    assert proposal.visualReview is not None
    assert proposal.visualReview.status == "reviewed"
    assert proposal.visualReview.qualityStatus == "reviewed"
    assert proposal.visualReview.score == 78
    assert proposal.verification.passed is True
    assert [call["stage"] for call in model.calls] == ["visual-critique"]
    assert [item.role for item in model.calls[0]["images"]] == [
        REFERENCE_ROLE,
        *[CAPTURE_ROLE] * 6,
    ]
    assert all(call["modelId"] == "vision-model" for call in model.calls)


@pytest.mark.asyncio
async def test_visual_repair_ceiling_and_invalid_critique_fail_closed() -> None:
    model = RepairModel()
    assistant, owner_id, _ = service(model)
    blueprint = v2_blueprint()
    proposal_id = _proposal_id("project_visual", 1, blueprint)
    references, captures = review_inputs(blueprint)

    proposal = await assistant.review_visual(
        owner_id,
        project_id="project_visual",
        proposal_id=proposal_id,
        base_revision=1,
        blueprint=blueprint,
        references=references,
        captures=captures,
        provider_id=None,
        model_id=None,
        quality_mode="high-fidelity",
    )
    assert [call["stage"] for call in model.calls] == ["visual-critique", "visual-repair"]
    assert proposal.visualReview is not None
    assert proposal.visualReview.status == "reviewed"

    invalid_model = VisualModel(invalid_critique=True)
    invalid_assistant, invalid_owner, _ = service(invalid_model)
    with pytest.raises((AssistantVisualReviewFailedError, InvalidAssistantResponseError)):
        await invalid_assistant.review_visual(
            invalid_owner,
            project_id="project_visual",
            proposal_id=proposal_id,
            base_revision=1,
            blueprint=blueprint,
            references=references,
            captures=captures,
            provider_id=None,
            model_id=None,
            quality_mode="high-fidelity",
        )
    assert VISUAL_CALL_BUDGET.max_model_calls == 2


@pytest.mark.asyncio
async def test_tampered_proposal_and_stale_revision_are_rejected() -> None:
    model = VisualModel()
    assistant, owner_id, store = service(model)
    blueprint = v2_blueprint()
    references, captures = review_inputs(blueprint)
    proposal_id = _proposal_id("project_visual", 1, blueprint)

    with pytest.raises(InvalidAssistantProposalError):
        await assistant.review_visual(
            owner_id,
            project_id="project_visual",
            proposal_id="proposal_tampered",
            base_revision=1,
            blueprint=blueprint,
            references=references,
            captures=captures,
            provider_id=None,
            model_id=None,
            quality_mode="high-fidelity",
        )
    assert model.calls == []

    original = store.projects["project_visual"]
    store.projects["project_visual"] = Project(
        id=original.id,
        owner_id=original.owner_id,
        name=original.name,
        project_type=original.project_type,
        schema_version=original.schema_version,
        document=original.document,
        revision=2,
        created_at=original.created_at,
        updated_at=original.updated_at,
    )
    with pytest.raises(InvalidAssistantProposalError):
        await assistant.review_visual(
            owner_id,
            project_id="project_visual",
            proposal_id=proposal_id,
            base_revision=1,
            blueprint=blueprint,
            references=references,
            captures=captures,
            provider_id=None,
            model_id=None,
            quality_mode="high-fidelity",
        )
    assert model.calls == []
