from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from app.application.contracts.assistant_orchestration import AssistantCallBudget
from app.application.ports.assistant_model import (
    AssistantCapabilityResult,
    AssistantImage,
    AssistantMessage,
)
from app.application.use_cases.assistant import AssistantService
from app.domain.entities.project import Project
from app.domain.errors import InvalidAssistantResponseError
from app.infrastructure.persistence.in_memory_assistant_acceptance import (
    InMemoryAssistantAcceptanceRepository,
)
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryAppDataRepository,
    InMemoryProjectRepository,
    InMemoryProjectStore,
)

from tests.assistant_fixtures import design_intent, reference_analysis

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "assistant_design" / "v1"


def _recorded_v1_blueprint() -> str:
    return (_FIXTURES / "task-board.blueprint.json").read_text(encoding="utf-8")


class Phase7Model:
    def __init__(self, invalid_high_fidelity: bool = False) -> None:
        self.invalid_high_fidelity = invalid_high_fidelity
        self.calls: list[dict[str, Any]] = []
        self.v2_payload: dict[str, Any] | None = None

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
        assert all(image is not None for image in (images or []))
        properties = json_schema.get("properties", {})
        stage = (
            "reference-analysis"
            if "referenceSummary" in properties
            else "design-intent"
            if "projectArchetype" in properties
            else "v2-blueprint"
            if "designSystem" in properties
            else "blueprint"
        )
        self.calls.append(
            {"stage": stage, "modelId": model_id, "variation": variation, "images": images}
        )
        if stage == "reference-analysis":
            return json.dumps(reference_analysis(image_count=len(images or [])))
        if stage == "design-intent":
            payload = json.loads(messages[-1].content)
            frames = (payload.get("referenceAnalysis") or {}).get("frames", [])
            return json.dumps(design_intent(frame_keys=[frame["key"] for frame in frames[:1]]))
        if stage == "v2-blueprint":
            if self.v2_payload is None:
                self.v2_payload = json.loads(messages[-1].content)["baseline"]
            return json.dumps({} if self.invalid_high_fidelity else self.v2_payload)
        return _recorded_v1_blueprint()

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        raise AssertionError("Probe is not used.")


def service(model: Phase7Model) -> tuple[AssistantService, Any, InMemoryProjectStore]:
    owner_id = uuid4()
    now = datetime(2026, 11, 25, tzinfo=UTC)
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
            design_stage_timeout_seconds=1,
            design_stage_max_repair_attempts=0,
            assistant_call_budget=AssistantCallBudget(
                max_model_calls=7,
                max_repair_attempts=2,
                stage_timeout_seconds=1,
                total_timeout_seconds=5,
            ),
        ),
        owner_id,
        store,
    )


@pytest.mark.asyncio
async def test_high_fidelity_sequence_has_traceable_stages_and_shared_call_budget() -> None:
    model = Phase7Model()
    assistant, owner_id, _ = service(model)
    proposal = await assistant.generate(
        owner_id,
        project_id="project_tasks",
        prompt="Build a task app",
        provider_id="ollama",
        model_id="vision-model",
        images=[AssistantImage("board.png", "image/png", b"image", width=10, height=10)],
        quality_mode="high-fidelity",
    )

    assert proposal.qualityMode == "high-fidelity"
    assert [call["stage"] for call in model.calls] == [
        "reference-analysis",
        "design-intent",
        "blueprint",
        "v2-blueprint",
    ]
    assert all(call["modelId"] == "vision-model" for call in model.calls)
    assert model.calls[0]["images"] != []
    assert all(call["images"] == [] for call in model.calls[1:])
    assert [item.id for item in proposal.stageTrace] == [
        "reference-analysis",
        "design-intent",
        "feasibility",
        "blueprint",
        "v2-blueprint",
    ]
    assert proposal.stageTrace[2].status == "skipped"
    assert proposal.verification.passed is True
    assert proposal.blueprint.version == 2


@pytest.mark.asyncio
async def test_high_failure_never_falls_back_to_v1() -> None:
    model = Phase7Model(invalid_high_fidelity=True)
    assistant, owner_id, _ = service(model)
    with pytest.raises(InvalidAssistantResponseError) as captured:
        await assistant.generate(
            owner_id,
            project_id="project_tasks",
            prompt="Build a task app",
            quality_mode="high-fidelity",
        )
    assert captured.value.details["stage"] == "v2-blueprint"
    assert sum(call["stage"] == "v2-blueprint" for call in model.calls) == 3
    assert len(model.calls) == 5


@pytest.mark.asyncio
async def test_invalid_v2_derivation_is_a_structured_stage_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken_derivation(*args: Any, **kwargs: Any) -> Any:
        raise ValueError("synthetic contract failure")

    monkeypatch.setattr(
        "app.application.use_cases.assistant.derive_v2_blueprint", broken_derivation
    )
    assistant, owner_id, _ = service(Phase7Model())

    with pytest.raises(InvalidAssistantResponseError) as captured:
        await assistant.generate(
            owner_id,
            project_id="project_tasks",
            prompt="Build a task app",
            quality_mode="high-fidelity",
        )

    assert captured.value.details["stage"] == "v2-blueprint"
    assert captured.value.details["issues"][0]["message"] == "synthetic contract failure"


@pytest.mark.asyncio
async def test_high_fidelity_rejects_repair_ceiling() -> None:
    model = Phase7Model(invalid_high_fidelity=True)
    assistant, owner_id, _ = service(model)
    assistant._assistant_call_budget = AssistantCallBudget(
        max_model_calls=3,
        max_repair_attempts=0,
        stage_timeout_seconds=1,
        total_timeout_seconds=5,
    )
    with pytest.raises(InvalidAssistantResponseError):
        await assistant.generate(
            owner_id,
            project_id="project_tasks",
            prompt="Build a task app",
            quality_mode="high-fidelity",
        )
    assert sum(call["stage"] == "v2-blueprint" for call in model.calls) == 1
