from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from app.application.ports.assistant_model import (
    AssistantCapabilityResult,
    AssistantImage,
    AssistantMessage,
)
from app.application.use_cases.assistant import AssistantService
from app.domain.entities.project import Project
from app.domain.errors import (
    AssistantFeasibilityBlockedError,
    AssistantProviderTimeoutError,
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

from tests.assistant_fixtures import (
    design_intent,
    reference_analysis,
    task_app_blueprint_json,
)


class Phase2Model:
    def __init__(
        self,
        *,
        invalid_stage: str | None = None,
        delay: float = 0,
        ungrounded_intent: bool = False,
    ) -> None:
        self.invalid_stage = invalid_stage
        self.delay = delay
        self.ungrounded_intent = ungrounded_intent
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
        assert json_mode is True
        assert json_schema is not None
        await asyncio.sleep(self.delay)
        properties = json_schema["properties"]
        stage = (
            "reference-analysis"
            if "referenceSummary" in properties
            else "design-intent"
            if "projectArchetype" in properties
            else "blueprint"
        )
        self.calls.append(
            {
                "stage": stage,
                "messages": messages,
                "images": images,
                "modelId": model_id,
                "variation": variation,
            }
        )
        if self.invalid_stage == stage:
            return "{}"
        if stage == "reference-analysis":
            return json.dumps(reference_analysis(image_count=len(images or [])))
        if stage == "design-intent":
            payload = json.loads(messages[-1].content)
            analysis = payload.get("referenceAnalysis")
            frames = analysis["frames"] if isinstance(analysis, dict) else []
            return json.dumps(
                design_intent(
                    frame_keys=(
                        []
                        if self.ungrounded_intent
                        else [frame["key"] for frame in frames[:1]]
                    )
                )
            )
        return task_app_blueprint_json()

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        raise AssertionError("Probe is not used by this test.")


def service(model: Phase2Model, *, timeout: float = 1) -> tuple[AssistantService, Any]:
    owner_id = uuid4()
    now = datetime(2026, 11, 24, tzinfo=UTC)
    store = InMemoryProjectStore()
    store.projects["project_tasks"] = Project(
        id="project_tasks",
        owner_id=owner_id,
        name="Tasks",
        project_type="app",
        schema_version=14,
        document={
            "schemaVersion": 14,
            "id": "project_tasks",
            "name": "Tasks",
            "createdAt": now.isoformat(),
            "updatedAt": now.isoformat(),
            "screens": [
                {
                    "id": "screen_home",
                    "name": "Home",
                    "path": "/",
                    "nodes": [],
                    "behaviors": [],
                    "logicGraphs": [],
                }
            ],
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
            design_stage_timeout_seconds=timeout,
            design_stage_max_repair_attempts=0,
        ),
        owner_id,
    )


@pytest.mark.asyncio
async def test_phase2_runs_isolated_stages_with_metadata_and_no_blueprint_media() -> None:
    model = Phase2Model()
    assistant, owner_id = service(model)
    image = AssistantImage(
        name="board.png",
        mime_type="image/png",
        data=b"transient image",
        role="desktop-reference",
        order=0,
        width=1440,
        height=900,
    )

    proposal = await assistant.generate(
        owner_id,
        project_id="project_tasks",
        prompt="",
        provider_id="ollama",
        model_id="vision-model",
        images=[image],
    )

    assert proposal.blueprint.version == 2
    assert [call["stage"] for call in model.calls] == [
        "reference-analysis",
        "design-intent",
        "blueprint",
    ]
    assert model.calls[0]["images"] == [image]
    assert model.calls[1]["images"] == []
    assert model.calls[2]["images"] == []
    assert all(call["modelId"] == "vision-model" for call in model.calls)
    metadata = json.loads(model.calls[0]["messages"][-1].content)[
        "serverDerivedImageMetadata"
    ][0]
    assert metadata == {
        "sourceImageIndex": 0,
        "role": "desktop-reference",
        "order": 0,
        "mediaType": "image/png",
        "width": 1440,
        "height": 900,
    }
    intent_input = json.loads(model.calls[1]["messages"][-1].content)
    assert intent_input["referenceAnalysis"]["frames"][0]["inferredViewport"][
        "viewportClass"
    ] == "mobile"
    blueprint_input = json.loads(model.calls[2]["messages"][-1].content)
    assert blueprint_input["designPipelineV2"] is True
    assert blueprint_input["referenceAnalysis"]["version"] == 1
    assert blueprint_input["designIntent"]["version"] == 1
    assert blueprint_input["capabilityCatalog"]["contracts"] == {
        "projectSchema": 14,
        "manifest": 2,
        "layout": 2,
        "assistantBlueprint": 2,
    }
    assert blueprint_input["feasibility"]["status"] == "approximate"
    assert proposal.feasibility is not None
    assert proposal.feasibility.status == "approximate"
    assert "chain-of-thought" in model.calls[0]["messages"][0].content
    assert "do not provide private reasoning" in model.calls[0]["messages"][0].content.lower()


@pytest.mark.asyncio
async def test_text_only_v2_skips_analysis_but_derives_design_intent() -> None:
    model = Phase2Model()
    assistant, owner_id = service(model)

    await assistant.generate(owner_id, project_id="project_tasks", prompt="Build a task app")

    assert [call["stage"] for call in model.calls] == ["design-intent", "blueprint"]
    intent_input = json.loads(model.calls[0]["messages"][-1].content)
    assert intent_input["referenceAnalysis"] is None


@pytest.mark.asyncio
async def test_invalid_analysis_maps_to_stage_specific_safe_error_without_fallback() -> None:
    selected = Phase2Model(invalid_stage="reference-analysis")
    fallback = Phase2Model()
    assistant, owner_id = service(selected)
    assistant._models["fallback"] = fallback

    with pytest.raises(InvalidAssistantResponseError) as captured:
        await assistant.generate(
            owner_id,
            project_id="project_tasks",
            prompt="Build this",
            images=[AssistantImage("board.png", "image/png", b"image", width=10, height=10)],
        )

    assert captured.value.details["stage"] == "reference-analysis"
    assert fallback.calls == []


@pytest.mark.asyncio
async def test_stage_timeout_identifies_reference_analysis() -> None:
    model = Phase2Model(delay=0.02)
    assistant, owner_id = service(model, timeout=0.001)

    with pytest.raises(AssistantProviderTimeoutError) as captured:
        await assistant.generate(
            owner_id,
            project_id="project_tasks",
            prompt="Build this",
            images=[AssistantImage("board.png", "image/png", b"image", width=10, height=10)],
        )

    assert captured.value.details == {"stage": "reference-analysis"}


@pytest.mark.asyncio
async def test_image_only_intent_cannot_invent_an_unobserved_screen() -> None:
    model = Phase2Model(ungrounded_intent=True)
    assistant, owner_id = service(model)

    with pytest.raises(InvalidAssistantResponseError) as captured:
        await assistant.generate(
            owner_id,
            project_id="project_tasks",
            prompt="",
            images=[AssistantImage("board.png", "image/png", b"image", width=10, height=10)],
        )

    assert captured.value.details["stage"] == "design-intent"
    assert "grounded" in captured.value.details["issues"][0]["message"]


@pytest.mark.asyncio
async def test_blocking_map_intent_stops_before_blueprint_generation() -> None:
    class MapModel(Phase2Model):
        async def complete(self, *args: Any, **kwargs: Any) -> str:
            result = await super().complete(*args, **kwargs)
            schema = kwargs.get("json_schema")
            properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
            if "projectArchetype" not in properties:
                return result
            payload = json.loads(result)
            payload["screens"][0]["regions"][0]["role"] = "primary interactive map"
            return json.dumps(payload)

    model = MapModel()
    assistant, owner_id = service(model)

    with pytest.raises(AssistantFeasibilityBlockedError) as captured:
        await assistant.generate(owner_id, project_id="project_tasks", prompt="Build a store map")

    assert captured.value.details["issues"][0]["requirementId"].endswith("-map")
    assert [call["stage"] for call in model.calls] == ["design-intent"]
