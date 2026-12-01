from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from app.application.assistant.compiler import compile_blueprint
from app.application.contracts.assistant import AppBlueprintV1
from app.application.ports.assistant_model import (
    AssistantCapabilityResult,
    AssistantImage,
    AssistantMessage,
)
from app.application.use_cases.assistant import AssistantService
from app.domain.entities.project import Project
from app.domain.errors import (
    AssistantProviderQuotaExceededError,
    AssistantProviderTimeoutError,
    AssistantProviderUnavailableError,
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

from tests.assistant_fixtures import task_app_blueprint, task_app_blueprint_json


def test_compiler_is_deterministic_and_builds_project_v14() -> None:
    blueprint = AppBlueprintV1.model_validate(task_app_blueprint())
    timestamp = datetime(2026, 11, 15, tzinfo=UTC)

    first = compile_blueprint(
        blueprint,
        project_id="project_tasks",
        project_name="Tasks",
        project_type="app",
        base_revision=3,
        created_at=timestamp,
        updated_at=timestamp,
    )
    second = compile_blueprint(
        blueprint,
        project_id="project_tasks",
        project_name="Tasks",
        project_type="app",
        base_revision=3,
        created_at=timestamp,
        updated_at=timestamp,
    )

    assert first == second
    assert first.document["schemaVersion"] == 14
    assert [screen["path"] for screen in first.document["screens"]] == ["/", "/tasks/new"]
    assert len(first.collections) == 1
    insert = first.document["screens"][1]["logicGraphs"][0]["nodes"][2]
    title_field = first.collections[0].fields[0]
    assert insert["payload"]["type"] == "insert-record"
    assert insert["inputMappings"][title_field.id]["source"] == "component"


def test_blueprint_rejects_missing_references() -> None:
    payload = task_app_blueprint()
    payload["screens"][0]["workflows"][0]["actions"][0]["targetScreenKey"] = "missing"

    with pytest.raises(ValueError, match="missing target screen"):
        AppBlueprintV1.model_validate(payload)


class RepairingModel:
    def __init__(self) -> None:
        self.calls = 0
        self.messages: list[AssistantMessage] = []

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
        assert images == []
        assert model_id is None
        self.calls += 1
        self.messages = messages
        assert messages
        assert json_mode
        assert json_schema is not None
        if self.calls == 1:
            invalid = task_app_blueprint()
            invalid["screens"][0]["components"].extend(
                [
                    {"key": "photo_one", "type": "image", "alt": "Task overview"},
                    {"key": "photo_two", "type": "image", "alt": "Task details"},
                    {"key": "photo_three", "type": "image", "alt": "Task progress"},
                    {"key": "photo_four", "type": "image", "alt": "Task completion"},
                ]
            )
            return json.dumps(invalid)
        return task_app_blueprint_json()

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        raise AssertionError("Probe is not used by this test.")


def _empty_assistant_project(owner_id: Any, now: datetime) -> Project:
    return Project(
        id="project_tasks",
        owner_id=owner_id,
        name="Tasks",
        project_type="app",
        schema_version=13,
        document={
            "schemaVersion": 13,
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


@pytest.mark.asyncio
async def test_service_repairs_one_invalid_model_response() -> None:
    owner_id = uuid4()
    now = datetime(2026, 11, 15, tzinfo=UTC)
    store = InMemoryProjectStore()
    store.projects["project_tasks"] = _empty_assistant_project(owner_id, now)
    model = RepairingModel()
    service = AssistantService(
        model=model,
        projects=InMemoryProjectRepository(store),
        app_data=InMemoryAppDataRepository(store),
        acceptance=InMemoryAssistantAcceptanceRepository(store),
        max_repair_attempts=1,
    )

    proposal = await service.generate(owner_id, project_id="project_tasks", prompt="Build tasks")

    assert model.calls == 2
    assert proposal.blueprint.version == 1
    assert len(proposal.compiled.document["screens"]) == 2
    assert proposal.verification.passed is True
    assert proposal.verification.repair_attempts == 1
    assert all(viewport.passed for viewport in proposal.verification.viewports)
    assert "components outside the mobile viewport" in model.messages[-1].content
    assert "split the flow across additional screens" in model.messages[-1].content
    request_context = json.loads(model.messages[1].content)
    assert request_context["builderSkills"]["selectedRecipes"][0]["id"] == "collection-browser"
    assert request_context["designSkills"]["selectedSkills"][0]["id"] == "interface-foundation"
    assert proposal.compiled.document["designSystem"]["colors"]["primary"].startswith("#")


@pytest.mark.asyncio
async def test_service_groups_repeated_verification_failures_in_error_details() -> None:
    owner_id = uuid4()
    now = datetime(2026, 11, 15, tzinfo=UTC)
    store = InMemoryProjectStore()
    store.projects["project_tasks"] = _empty_assistant_project(owner_id, now)
    service = AssistantService(
        model=RepairingModel(),
        projects=InMemoryProjectRepository(store),
        app_data=InMemoryAppDataRepository(store),
        acceptance=InMemoryAssistantAcceptanceRepository(store),
        max_repair_attempts=0,
    )

    with pytest.raises(InvalidAssistantResponseError) as caught:
        await service.generate(owner_id, project_id="project_tasks", prompt="Build tasks")

    details = caught.value.details
    assert isinstance(details, dict)
    issues = details["issues"]
    messages = [issue["message"] for issue in issues]
    assert messages == list(dict.fromkeys(messages))
    assert len(messages) <= 8
    assert details["issueCount"] >= len(messages)
    assert any("components outside the mobile viewport" in message for message in messages)
    assert all("Component extends outside" not in message for message in messages)


class _HealthyProbeModel:
    async def complete(self, *args: Any, **kwargs: Any) -> str:
        raise AssertionError("complete is not used by capabilities")

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        return AssistantCapabilityResult(
            provider="ollama",
            model="qwen3",
            model_available=True,
            structured_output=True if test_structured_output else None,
        )


class _FailingProbeModel:
    def __init__(self, error: Exception) -> None:
        self._error = error

    async def complete(self, *args: Any, **kwargs: Any) -> str:
        raise AssertionError("complete is not used by capabilities")

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        del test_structured_output
        raise self._error


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        AssistantProviderTimeoutError(),
        AssistantProviderUnavailableError(),
        AssistantProviderQuotaExceededError(),
    ],
)
async def test_capabilities_fails_closed_for_one_broken_provider(failure: Exception) -> None:
    store = InMemoryProjectStore()
    service = AssistantService(
        model=_HealthyProbeModel(),
        projects=InMemoryProjectRepository(store),
        app_data=InMemoryAppDataRepository(store),
        acceptance=InMemoryAssistantAcceptanceRepository(store),
        max_repair_attempts=0,
        models={"opencode": _FailingProbeModel(failure), "ollama": _HealthyProbeModel()},
    )

    results = await service.capabilities(test_structured_output=False)

    assert [result.provider for result in results] == ["opencode", "ollama"]
    assert results[0].model_available is False
    assert results[0].structured_output is None
    assert results[0].location == "remote"
    assert results[1].model_available is True
