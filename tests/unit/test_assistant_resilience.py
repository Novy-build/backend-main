from __future__ import annotations

import asyncio
from typing import Any

import pytest
from app.application.ports.assistant_model import AssistantImage, AssistantMessage
from app.domain.errors import AssistantOperationCancelledError

from tests.assistant_fixtures import design_intent
from tests.unit.test_assistant_phase7 import Phase7Model, service


class SlowBlueprintModel(Phase7Model):
    def __init__(self) -> None:
        super().__init__()
        self.blueprint_started = asyncio.Event()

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
        if "projectArchetype" in properties:
            return design_intent_json()
        if "designSystem" not in properties and "collections" in properties:
            self.blueprint_started.set()
            await asyncio.sleep(0.2)
        return await super().complete(
            messages,
            json_mode=json_mode,
            json_schema=json_schema,
            variation=variation,
            images=images,
            model_id=model_id,
        )


def design_intent_json() -> str:
    import json

    return json.dumps(design_intent())


@pytest.mark.asyncio
async def test_concurrent_generations_share_no_mutable_request_state() -> None:
    assistant, owner_id, store = service(Phase7Model())
    before = dict(store.projects)

    responses = await asyncio.gather(*[
        assistant.generate(owner_id, project_id="project_tasks", prompt=f"Build app {index}")
        for index in range(4)
    ])

    assert len(responses) == 4
    assert all(not isinstance(item, str) for item in responses)
    assert store.projects == before
    assert all(item.base_revision == 1 for item in responses if hasattr(item, "base_revision"))


@pytest.mark.asyncio
async def test_cancellation_during_bounded_stage_does_not_mutate_project() -> None:
    model = SlowBlueprintModel()
    assistant, owner_id, store = service(model)
    before = dict(store.projects)
    task = asyncio.create_task(
        assistant.generate(
            owner_id,
            project_id="project_tasks",
            prompt="Build a task app",
            quality_mode="high-fidelity",
        )
    )
    await asyncio.wait_for(model.blueprint_started.wait(), timeout=2)
    task.cancel()
    with pytest.raises(AssistantOperationCancelledError):
        await task
    assert store.projects == before
