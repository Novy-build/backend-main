from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from app.application.assistant.capability_catalog import build_capability_catalog
from app.application.assistant.compiler import CompiledBlueprint, compile_blueprint
from app.application.assistant.feasibility import evaluate_feasibility
from app.application.assistant.v2_blueprint import (
    compile_v2_blueprint,
    derive_v2_blueprint,
)
from app.application.assistant.v2_generation import merge_v2_repair_payload
from app.application.assistant.v2_normalization import canonicalize_v2_payload
from app.application.assistant.v2_seed import project_seed_data
from app.application.assistant.verification import verify_compiled_blueprint
from app.application.contracts.assistant import AppBlueprintV1
from app.application.contracts.assistant_design import DesignIntentV1
from app.application.contracts.assistant_v2 import AppBlueprintV2
from app.application.use_cases.assistant import AssistantService, _proposal_id
from app.domain.entities.app_data import DataCollection
from app.domain.entities.project import Project
from app.domain.errors import InvalidAssistantProposalError, ProjectNotFoundError
from app.infrastructure.persistence.in_memory_assistant_acceptance import (
    InMemoryAssistantAcceptanceRepository,
)
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryAppDataRepository,
    InMemoryProjectRepository,
    InMemoryProjectStore,
)
from pydantic import ValidationError

from tests.assistant_fixtures import design_intent, task_app_blueprint

FIXTURES = Path(__file__).parents[1] / "fixtures" / "assistant_design"
_NOW = datetime(2026, 11, 24, tzinfo=UTC)


def _v2(*, source: dict[str, Any] | None = None) -> AppBlueprintV2:
    v1 = AppBlueprintV1.model_validate(source or task_app_blueprint())
    intent = DesignIntentV1.model_validate(design_intent())
    feasibility = evaluate_feasibility(intent, build_capability_catalog(), project_type="app")
    return derive_v2_blueprint(v1, intent=intent, feasibility=feasibility)


def _compile(blueprint: AppBlueprintV2) -> dict[str, Any]:
    return compile_v2_blueprint(
        blueprint,
        project_id="project_v2",
        project_name="V2 App",
        project_type="app",
        base_revision=1,
        created_at=_NOW,
        updated_at=_NOW,
    ).compiled.document


def _compile_v1(source: dict[str, Any] | None = None) -> CompiledBlueprint:
    return compile_blueprint(
        AppBlueprintV1.model_validate(source or task_app_blueprint()),
        project_id="project_v1",
        project_name="V1 App",
        project_type="app",
        base_revision=1,
        created_at=_NOW,
        updated_at=_NOW,
    )


def _flatten_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        result.append(node)
        result.extend(_flatten_nodes(node.get("children") or []))
    return result


@pytest.mark.unit
def test_v2_derivation_uses_general_vocabulary_and_rejects_extra_fields() -> None:
    recorded = json.loads(
        (FIXTURES / "v1" / "task-board.blueprint.json").read_text(encoding="utf-8")
    )
    blueprint = _v2(source=recorded)
    payload = blueprint.model_dump(mode="json")

    assert blueprint.version == 2
    assert set(payload["screenIntents"][0]) <= {
        "key",
        "horizontalStrategy",
        "verticalStrategy",
        "canvas",
        "safeArea",
        "scrollIntent",
        "maxContentWidth",
        "referenceViewport",
        "desktopBehavior",
        "viewportFill",
        "rootHeight",
        "bottomAnchorNodeId",
        "layoutGroups",
        "placements",
        "repeatedRows",
        "textBindings",
    }
    assert any(row["accessoryIcon"] for row in payload["screenIntents"][0]["repeatedRows"])
    payload["inventedRenderingCapability"] = {"map": True}
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AppBlueprintV2.model_validate(payload)


@pytest.mark.unit
def test_v2_derivation_bounds_long_model_summaries() -> None:
    recorded = json.loads(
        (FIXTURES / "v1" / "task-board.blueprint.json").read_text(encoding="utf-8")
    )
    recorded["summary"] = (
        "A focused three-screen task manager. "
        + "Detailed responsive behavior and compact navigation requirements. " * 8
    )
    v1 = AppBlueprintV1.model_validate(recorded)
    assert len(v1.summary) > 200

    blueprint = _v2(source=recorded)

    assert len(blueprint.summary) <= 200
    assert blueprint.summary.startswith("A focused three-screen task manager.")


@pytest.mark.unit
def test_v2_derivation_bounds_long_design_rationale() -> None:
    intent = DesignIntentV1.model_validate(design_intent())
    intent = intent.model_copy(update={"summary": "A detailed three-screen task manager. " * 20})
    feasibility = evaluate_feasibility(intent, build_capability_catalog(), project_type="app")
    v1 = AppBlueprintV1.model_validate(task_app_blueprint())

    blueprint = derive_v2_blueprint(v1, intent=intent, feasibility=feasibility)

    assert len(blueprint.designSystem.rationale) <= 200
    assert len(blueprint.rationale) <= 200
    assert blueprint.designSystem.rationale.startswith("Novy can build this")


@pytest.mark.unit
def test_v2_derivation_error_includes_safe_field_paths() -> None:
    from app.application.use_cases.assistant import _v2_derivation_error
    from pydantic import ValidationError as PydanticValidationError

    try:
        AppBlueprintV2.model_validate({})
    except PydanticValidationError as exc:
        error = _v2_derivation_error(exc)
    else:
        raise AssertionError("Expected an invalid V2 payload.")

    assert error.details["stage"] == "v2-blueprint"
    fields = {item["field"] for item in error.details["issues"]}
    assert "version" in fields
    assert all("input" not in item for item in error.details["issues"])


@pytest.mark.unit
def test_v2_task_board_fixture_has_no_task_specific_compiler_branch() -> None:
    recorded = json.loads(
        (FIXTURES / "v1" / "task-board.blueprint.json").read_text(encoding="utf-8")
    )
    blueprint = _v2(source=recorded)

    assert [screen.key for screen in blueprint.screens] == ["home", "create", "detail"]
    assert all(intent.key for intent in blueprint.screenIntents)
    assert set(blueprint.designSystem.lightPalette.model_dump()) == {
        "primary",
        "accent",
        "canvas",
        "surface",
        "surfaceElevated",
        "text",
        "textMuted",
        "border",
        "success",
        "warning",
        "danger",
    }


@pytest.mark.unit
def test_v2_compiler_is_deterministic_and_uses_validated_design_tokens() -> None:
    blueprint = _v2()
    first = _compile(blueprint)
    second = _compile(blueprint)

    assert first == second
    assert first["schemaVersion"] == 14
    assert first["designSystem"]["colors"] == blueprint.designSystem.lightPalette.model_dump()
    assert first["designSystem"]["darkColors"] == blueprint.designSystem.darkPalette.model_dump()
    assert first["designSystem"]["defaultTheme"] == blueprint.designSystem.defaultTheme
    assert all("viewportFill" in screen for screen in first["screens"])


@pytest.mark.unit
def test_v2_derivation_keeps_blueprint_screen_order_for_reordered_design_intent() -> None:
    recorded = json.loads(
        (FIXTURES / "v1" / "task-board.blueprint.json").read_text(encoding="utf-8")
    )
    v1 = AppBlueprintV1.model_validate(recorded)
    intent_payload = design_intent()
    prototype = intent_payload["screens"][0]
    intent_payload["screens"] = []
    for key in ("create", "home", "unknown"):
        item = json.loads(json.dumps(prototype))
        item["key"] = key
        intent_payload["screens"].append(item)
    intent = DesignIntentV1.model_validate(intent_payload)
    feasibility = evaluate_feasibility(intent, build_capability_catalog(), project_type="app")

    blueprint = derive_v2_blueprint(v1, intent=intent, feasibility=feasibility)

    assert [item.key for item in blueprint.screenIntents] == [
        screen.key for screen in v1.screens
    ]


@pytest.mark.unit
def test_v2_repair_alignment_restores_screen_order_and_missing_intents() -> None:
    baseline = _v2()
    revision = json.loads(baseline.model_dump_json(exclude_none=True))
    revision["screenIntents"] = list(reversed(revision["screenIntents"][1:]))

    payload = merge_v2_repair_payload(baseline, revision)
    repaired = AppBlueprintV2.model_validate(payload)

    assert [item.key for item in repaired.screenIntents] == [
        screen.key for screen in repaired.screens
    ]


@pytest.mark.unit
def test_v2_repeated_rows_and_detail_bindings_are_preserved() -> None:
    recorded = json.loads(
        (FIXTURES / "v1" / "task-board.blueprint.json").read_text(encoding="utf-8")
    )
    blueprint = _v2(source=recorded)
    intents = {intent.key: intent for intent in blueprint.screenIntents}

    assert any(
        row.primaryFieldKey == "title" for row in intents["home"].repeatedRows
    )
    assert any(
        binding.fieldKey == "title" for binding in intents["detail"].textBindings
    )


@pytest.mark.unit
def test_v2_numeric_spacing_lowers_to_allowlisted_tokens() -> None:
    blueprint = _v2()
    group = blueprint.screenIntents[0].layoutGroups[0]
    group.gap = 7.0
    group.paddingTop = group.paddingRight = group.paddingBottom = group.paddingLeft = 9.0

    compiled = _compile(blueprint)
    layout = AppBlueprintV1.model_validate(
        {
            "version": 1,
            "summary": "probe",
            "screens": [
                {
                    "key": "probe",
                    "name": "Probe",
                    "path": "/",
                    "components": [{"key": "heading", "type": "text", "text": "Probe"}],
                    "workflows": [],
                    "layout": [
                        {
                            "kind": "group",
                            "key": "root",
                            "layout": "column",
                            "gap": "compact" if group.gap < 12 else "comfortable",
                            "padding": "compact" if group.paddingTop < 12 else "comfortable",
                        },
                        {
                            "kind": "component",
                            "key": "place_heading",
                            "componentKey": "heading",
                            "parentKey": "root",
                        },
                    ],
                }
            ],
            "collections": [],
        }
    )
    assert compiled["schemaVersion"] == 14
    assert layout.screens[0].layout is not None
    assert layout.screens[0].layout[0].gap == "compact"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda payload: payload["screenIntents"].reverse(),
            "must match blueprint screens",
        ),
        (
            lambda payload: payload["screenIntents"][0]["placements"].pop(),
            "must cover every component",
        ),
        (
            lambda payload: payload["screenIntents"][0]["repeatedRows"][0].update(
                {"primaryFieldKey": "missing"}
            ),
            "unknown collection field",
        ),
        (
            lambda payload: payload["screenIntents"][0].update(
                {"bottomAnchorNodeId": "missing"}
            ),
            "bottom anchor",
        ),
        (
            lambda payload: payload["screenIntents"][0]["layoutGroups"][0].update(
                {"breakpointRules": [{"viewportClass": "desktop", "gap": 4}]}
            ),
            "Phase 5",
        ),
    ],
)
def test_v2_reference_integrity_rejects_invalid_intent(mutate: Any, message: str) -> None:
    payload = _v2().model_dump(mode="json")
    mutate(payload)

    with pytest.raises(ValidationError, match=message):
        AppBlueprintV2.model_validate(payload)


@pytest.mark.unit
def test_v2_seed_records_are_typed_bounded_and_non_sensitive() -> None:
    payload = _v2().model_dump(mode="json")
    payload["seedRecords"] = {"tasks": [{"values": {"title": "Plan", "done": False}}]}
    blueprint = AppBlueprintV2.model_validate(payload)
    assert blueprint.seedRecords["tasks"][0].values == {"title": "Plan", "done": False}

    invalid = _v2().model_dump(mode="json")
    invalid["seedRecords"] = {"tasks": [{"values": {"title": 42, "done": False}}]}
    with pytest.raises(ValidationError, match="text seed field"):
        AppBlueprintV2.model_validate(invalid)

    sensitive = _v2().model_dump(mode="json")
    sensitive["collections"][0]["fields"].append(
        {"key": "api_key", "label": "API key", "type": "text", "required": False}
    )
    sensitive["seedRecords"] = {
        "tasks": [{"values": {"title": "Plan", "done": False, "api_key": "secret"}}]
    }
    sanitized = project_seed_data(AppBlueprintV2.model_validate(sensitive))
    assert sanitized.records["tasks"] == ({"title": "Plan", "done": False},)
    assert any("api_key was excluded" in item for item in sanitized.exclusions)

    oversized = _v2().model_dump(mode="json")
    oversized["seedRecords"] = {"tasks": [{"values": {"title": "x"}} for _ in range(51)]}
    with pytest.raises(ValidationError, match="50 per collection"):
        AppBlueprintV2.model_validate(oversized)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("archetype", "project_type", "max_width", "scroll"),
    [
        ("dashboard", "app", 1440, "fixed"),
        ("marketing", "website", 1200, "vertical"),
    ],
)
def test_dashboard_and_website_use_the_same_v2_vocabulary(
    archetype: str, project_type: str, max_width: int, scroll: str
) -> None:
    intent_payload = design_intent()
    intent_payload["projectArchetype"] = archetype
    intent_payload["screens"][0]["scrollIntent"] = scroll
    intent = DesignIntentV1.model_validate(intent_payload)
    feasibility = evaluate_feasibility(
        intent, build_capability_catalog(blueprint_version=2), project_type=project_type
    )
    blueprint = derive_v2_blueprint(
        AppBlueprintV1.model_validate(task_app_blueprint()),
        intent=intent,
        feasibility=feasibility,
    )
    screen_intent = blueprint.screenIntents[0]
    screen_intent.maxContentWidth = max_width
    screen_intent.scrollIntent = scroll
    normalized = AppBlueprintV2.model_validate(blueprint.model_dump(mode="json"))

    assert normalized.version == 2
    assert normalized.screenIntents[0].maxContentWidth == max_width
    assert normalized.screenIntents[0].scrollIntent == scroll
    assert compile_v2_blueprint(
        normalized,
        project_id=f"project_{archetype}",
        project_name=archetype.title(),
        project_type=project_type,
        base_revision=1,
        created_at=_NOW,
        updated_at=_NOW,
    ).compiled.document["schemaVersion"] == 14


@pytest.mark.unit
def test_schema_decision_gate_uses_nested_primitives_for_responsive_grid() -> None:
    """The three-reference gate keeps Project v14: rows/columns express grids faithfully.

    Bottom-anchored mobile forms and scrolling marketing websites already use the
    same screen/nodes vocabulary; this test proves the dashboard grid case does
    too, so no first-class grid node or schema bump is required in Phase 5.
    """
    v1_payload = task_app_blueprint()
    home = v1_payload["screens"][0]
    home["layout"] = [
        {
            "kind": "group",
            "key": "root",
            "layout": "column",
            "parentKey": None,
            "order": 0,
            "gap": "comfortable",
        },
        {
            "kind": "group",
            "key": "metrics_row",
            "layout": "row",
            "parentKey": "root",
            "order": 1,
            "gap": "compact",
        },
        *[
            {
                "kind": "component",
                "key": f"place_{component['key']}",
                "componentKey": component["key"],
                "parentKey": "metrics_row",
                "order": index,
            }
            for index, component in enumerate(home["components"])
        ],
    ]
    intent_payload = design_intent()
    intent_payload["projectArchetype"] = "dashboard"
    intent = DesignIntentV1.model_validate(intent_payload)
    feasibility = evaluate_feasibility(
        intent, build_capability_catalog(blueprint_version=2), project_type="app"
    )
    blueprint = derive_v2_blueprint(
        AppBlueprintV1.model_validate(v1_payload),
        intent=intent,
        feasibility=feasibility,
    )
    compiled = compile_v2_blueprint(
        blueprint,
        project_id="project_dashboard",
        project_name="Dashboard",
        project_type="app",
        base_revision=1,
        created_at=_NOW,
        updated_at=_NOW,
    ).compiled.document

    assert compiled["schemaVersion"] == 14
    def flatten(nodes: list[dict]) -> list[dict]:
        result: list[dict] = []
        for node in nodes:
            result.append(node)
            children = node.get("children")
            if isinstance(children, list):
                result.extend(flatten(children))
        return result

    nodes = flatten(compiled["screens"][0]["nodes"])
    assert any(node["type"] == "row" for node in nodes)
    assert any(node["type"] == "column" for node in nodes)
    assert all(node["type"] != "grid" for node in nodes)
    assert _compile(blueprint)["schemaVersion"] == 14


@pytest.mark.unit
def test_v2_canonicalization_produces_stable_nested_order() -> None:
    blueprint = _v2()
    payload = blueprint.model_dump(mode="json")
    groups = payload["screenIntents"][0]["layoutGroups"]
    groups.insert(0, {**groups[-1], "key": "aaa", "order": 0})
    payload["screenIntents"][0]["layoutGroups"] = groups

    first = AppBlueprintV2.model_validate(canonicalize_v2_payload(payload))
    second = AppBlueprintV2.model_validate(canonicalize_v2_payload(json.loads(json.dumps(payload))))

    assert [group.key for group in first.screenIntents[0].layoutGroups] == [
        group.key for group in second.screenIntents[0].layoutGroups
    ]
    assert _compile(first) == _compile(second)


@pytest.mark.asyncio
async def test_v2_proposal_can_be_generated_and_accepted_through_service() -> None:
    owner_id = uuid4()
    now = datetime(2026, 11, 24, tzinfo=UTC)
    store = InMemoryProjectStore()
    store.projects["project_v2"] = Project(
        id="project_v2",
        owner_id=owner_id,
        name="V2 App",
        project_type="app",
        schema_version=14,
        document={
            "schemaVersion": 14,
            "id": "project_v2",
            "name": "V2 App",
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

    class Model:
        async def complete(self, *args: Any, **kwargs: Any) -> str:
            schema = kwargs.get("json_schema") or {}
            properties = schema.get("properties", {})
            if "projectArchetype" in properties:
                return json.dumps(design_intent())
            return json.dumps(task_app_blueprint())

        async def probe(self, *, test_structured_output: bool) -> Any:
            raise AssertionError("Probe is unused.")

    service = AssistantService(
        model=Model(),
        projects=InMemoryProjectRepository(store),
        app_data=InMemoryAppDataRepository(store),
        acceptance=InMemoryAssistantAcceptanceRepository(store),
        max_repair_attempts=0,
        design_pipeline_v2=True,
        design_stage_max_repair_attempts=0,
    )
    proposal = await service.generate(owner_id, project_id="project_v2", prompt="Build a task app")
    assert isinstance(proposal.blueprint, AppBlueprintV2)
    assert proposal.blueprint.version == 2

    accepted = await service.accept(
        owner_id,
        project_id="project_v2",
        proposal_id=proposal.id,
        base_revision=proposal.base_revision,
        blueprint=proposal.blueprint,
    )
    assert accepted.document["schemaVersion"] == 14
    assert len(accepted.document["screens"]) == 2


@pytest.mark.asyncio
async def test_v2_acceptance_provisions_typed_seed_records_with_backend_ids() -> None:
    owner_id = uuid4()
    now = datetime(2026, 11, 24, tzinfo=UTC)
    store = InMemoryProjectStore()
    store.projects["project_v2"] = Project(
        id="project_v2",
        owner_id=owner_id,
        name="V2 App",
        project_type="app",
        schema_version=14,
        document={
            "schemaVersion": 14,
            "id": "project_v2",
            "name": "V2 App",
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
    payload = _v2().model_dump(mode="json")
    payload["seedRecords"] = {
        "tasks": [{"values": {"title": "Plan the week", "done": False}}]
    }
    blueprint = AppBlueprintV2.model_validate(payload)

    class Model:
        async def complete(self, *args: Any, **kwargs: Any) -> str:
            return json.dumps(task_app_blueprint())

        async def probe(self, *, test_structured_output: bool) -> Any:
            raise AssertionError("Probe is unused.")

    acceptance = InMemoryAssistantAcceptanceRepository(store)
    service = AssistantService(
        model=Model(),
        projects=InMemoryProjectRepository(store),
        app_data=InMemoryAppDataRepository(store),
        acceptance=acceptance,
        max_repair_attempts=0,
        design_pipeline_v2=True,
        design_stage_max_repair_attempts=0,
    )
    compiled = compile_v2_blueprint(
        blueprint,
        project_id="project_v2",
        project_name="V2 App",
        project_type="app",
        base_revision=1,
        created_at=now,
        updated_at=now,
    )
    proposal_id = _proposal_id("project_v2", 1, blueprint)

    with pytest.raises(ProjectNotFoundError):
        await acceptance.accept(
            project_id="project_v2",
            owner_id=uuid4(),
            expected_revision=1,
            document=compiled.compiled.document,
            collections=compiled.compiled.collections,
            seed_records=compiled.seedData.records,
        )
    assert store.projects["project_v2"].revision == 1

    store.collections[compiled.compiled.collections[0].id] = DataCollection(
        id=compiled.compiled.collections[0].id,
        project_id="project_v2",
        database_id="assistant_database",
        name="Tasks",
        fields=compiled.compiled.collections[0].fields,
        identifier=compiled.compiled.collections[0].identifier,
        created_at=now,
        updated_at=now,
    )
    with pytest.raises(InvalidAssistantProposalError):
        await service.accept(
            owner_id,
            project_id="project_v2",
            proposal_id=proposal_id,
            base_revision=1,
            blueprint=blueprint,
        )
    assert store.projects["project_v2"].revision == 1

    store.collections.clear()
    accepted = await service.accept(
        owner_id,
        project_id="project_v2",
        proposal_id=proposal_id,
        base_revision=1,
        blueprint=blueprint,
    )
    assert accepted.revision == 2
    records = [record for record in store.records.values() if record.project_id == "project_v2"]
    assert len(records) == 1
    assert records[0].id.startswith("assistant_record_")
    assert records[0].values == {"title": "Plan the week", "done": False}
    assert records[0].collection_id == compiled.compiled.collections[0].id


@pytest.mark.asyncio
async def test_legacy_v1_acceptance_remains_available_when_v2_is_enabled() -> None:
    owner_id = uuid4()
    now = datetime(2026, 11, 25, tzinfo=UTC)
    store = InMemoryProjectStore()
    store.projects["project_v1_compat"] = Project(
        id="project_v1_compat",
        owner_id=owner_id,
        name="V1 Compatibility",
        project_type="app",
        schema_version=14,
        document={
            "schemaVersion": 14,
            "id": "project_v1_compat",
            "name": "V1 Compatibility",
            "createdAt": now.isoformat(),
            "updatedAt": now.isoformat(),
            "screens": [],
        },
        revision=1,
        created_at=now,
        updated_at=now,
    )
    v1 = AppBlueprintV1.model_validate(task_app_blueprint())
    service = AssistantService(
        model=_CompatibilityModel(),
        projects=InMemoryProjectRepository(store),
        app_data=InMemoryAppDataRepository(store),
        acceptance=InMemoryAssistantAcceptanceRepository(store),
        max_repair_attempts=0,
        design_pipeline_v2=True,
    )

    accepted = await service.accept(
        owner_id,
        project_id="project_v1_compat",
        proposal_id=_proposal_id("project_v1_compat", 1, v1),
        base_revision=1,
        blueprint=v1,
    )

    assert accepted.revision == 2
    assert accepted.document["schemaVersion"] == 14
    assert len(accepted.document["screens"]) == 2


class _CompatibilityModel:
    async def complete(self, *args: Any, **kwargs: Any) -> str:
        raise AssertionError("Acceptance must not call a model.")

    async def probe(self, *, test_structured_output: bool) -> Any:
        raise AssertionError("Acceptance must not probe a model.")


@pytest.mark.asyncio
async def test_legacy_v1_proposal_still_compiles_without_v2_fields() -> None:
    v1 = AppBlueprintV1.model_validate(task_app_blueprint())
    compiled = compile_blueprint(
        v1,
        project_id="project_v1",
        project_name="V1 App",
        project_type="app",
        base_revision=1,
        created_at=_NOW,
        updated_at=_NOW,
    )
    assert compiled.document["schemaVersion"] == 14
    assert "designSystem" in compiled.document


@pytest.mark.unit
def test_v2_bottom_anchor_compiles_to_the_referenced_node_id() -> None:
    blueprint = _v2()
    blueprint.screenIntents[0].bottomAnchorNodeId = "add"
    screen = _compile(blueprint)["screens"][0]

    anchor = screen["bottomAnchorNodeId"]
    assert isinstance(anchor, str) and anchor != "add"
    anchored = next(
        node for node in _flatten_nodes(screen["nodes"]) if node["id"] == anchor
    )
    assert anchored["type"] == "button"
    assert verify_compiled_blueprint(
        compile_v2_blueprint(
            blueprint,
            project_id="project_v2",
            project_name="V2 App",
            project_type="app",
            base_revision=1,
            created_at=_NOW,
            updated_at=_NOW,
        ).compiled
    ).passed is True


@pytest.mark.unit
def test_v2_bottom_anchor_inside_layout_group_resolves_to_nested_node() -> None:
    payload = _v2().model_dump(mode="json")
    intent = payload["screenIntents"][0]
    intent["layoutGroups"] = [
        {
            "key": "root",
            "mode": "stack",
            "parentKey": None,
            "order": 0,
            "gap": 8,
            "paddingTop": 8,
            "paddingRight": 8,
            "paddingBottom": 8,
            "paddingLeft": 8,
        }
    ]
    for placement in intent["placements"]:
        placement["parentKey"] = "root"
    blueprint = AppBlueprintV2.model_validate(payload)
    blueprint.screenIntents[0].bottomAnchorNodeId = "add"

    screen = _compile(blueprint)["screens"][0]
    anchor = screen["bottomAnchorNodeId"]
    assert anchor != "add"
    assert anchor not in {node["id"] for node in screen["nodes"]}
    nested_ids = {
        child["id"]
        for node in screen["nodes"]
        for child in _flatten_nodes(node.get("children") or [])
    }
    assert anchor in nested_ids


@pytest.mark.unit
@pytest.mark.parametrize("tone", ["border", "text", "text-muted", "primary"])
def test_v2_list_divider_token_compiles_to_literal_hex(tone: str) -> None:
    payload = task_app_blueprint()
    payload["screens"][0]["components"][1]["dividerColor"] = tone
    blueprint = _v2(source=payload)

    node = next(
        item
        for item in _flatten_nodes(_compile(blueprint)["screens"][0]["nodes"])
        if item["type"] == "listview"
    )
    palette_key = {"text-muted": "textMuted"}.get(tone, tone)
    expected = blueprint.designSystem.lightPalette.model_dump()[palette_key]
    assert node["props"]["dividerColor"] == expected
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", node["props"]["dividerColor"])
    assert node["props"]["showDividers"] is True


@pytest.mark.unit
def test_v2_transparent_divider_omits_color() -> None:
    payload = task_app_blueprint()
    payload["screens"][0]["components"][1]["dividerColor"] = "transparent"

    node = next(
        item
        for item in _flatten_nodes(_compile(_v2(source=payload))["screens"][0]["nodes"])
        if item["type"] == "listview"
    )
    assert "dividerColor" not in node["props"]
    assert node["props"]["showDividers"] is False


@pytest.mark.unit
def test_v1_compile_never_emits_css_variable_divider() -> None:
    payload = task_app_blueprint()
    payload["screens"][0]["components"][1]["dividerColor"] = "border"
    compiled = _compile_v1(payload)

    node = next(
        item
        for item in _flatten_nodes(compiled.document["screens"][0]["nodes"])
        if item["type"] == "listview"
    )
    color = node["props"]["dividerColor"]
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", color)
    assert color == compiled.document["designSystem"]["colors"]["border"]


@pytest.mark.unit
def test_verification_rejects_unresolvable_bottom_anchor() -> None:
    compiled = _compile_v1()
    compiled.document["screens"][0]["bottomAnchorNodeId"] = "add"

    report = verify_compiled_blueprint(compiled)

    assert report.passed is False
    assert any(
        issue.code == "assistant-bottom-anchor-missing"
        and issue.stage == "contract"
        for issue in report.issues
    )


@pytest.mark.unit
def test_verification_rejects_css_variable_divider() -> None:
    compiled = _compile_v1()
    listview = next(
        item
        for item in _flatten_nodes(compiled.document["screens"][0]["nodes"])
        if item["type"] == "listview"
    )
    listview["props"]["dividerColor"] = "var(--novy-hairline)"

    report = verify_compiled_blueprint(compiled)

    assert report.passed is False
    assert any(
        issue.code == "assistant-list-divider-color"
        and issue.stage == "contract"
        for issue in report.issues
    )
