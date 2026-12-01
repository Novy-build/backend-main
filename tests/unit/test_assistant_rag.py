from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

import pytest
from app.application.assistant.builder_skills import (
    _DOCUMENT_CHAT_EXAMPLE,
    builder_skill_issues,
    select_builder_skills,
)
from app.application.assistant.compiler import compile_blueprint
from app.application.assistant.normalization import (
    blueprint_semantic_issues,
    normalize_blueprint_payload,
)
from app.application.assistant.verification import verify_compiled_blueprint
from app.application.contracts.assistant import AppBlueprintV1
from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import ManifestLimits, validate_manifest
from app.application.use_cases.assistant import _rag_profile_issues
from app.domain.entities.rag import RagProfile

from tests.manifest_fixtures import rag_manifest

TIMESTAMP = datetime(2026, 11, 23, tzinfo=UTC)


def _rag_blueprint() -> AppBlueprintV1:
    payload = json.loads(json.dumps(_DOCUMENT_CHAT_EXAMPLE))
    normalize_blueprint_payload(
        payload,
        available_rag_profiles={
            "embedding": ("ollama-embedding",),
            "chat": ("ollama-chat", "openrouter-chat"),
            "vector": ("postgres-vector",),
            "memory": (),
            "reranking": (),
        },
    )
    return AppBlueprintV1.model_validate(payload)


def _compile(blueprint: AppBlueprintV1) -> Any:
    return compile_blueprint(
        blueprint,
        project_id="project_docs",
        project_name="Document workspace",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )


class StubRegistry:
    def __init__(self, *, enabled: bool = True) -> None:
        self.profiles = (
            RagProfile(
                id="ollama-embedding",
                name="Ollama Embeddings",
                capability="embedding",
                provider="ollama",
                models=("embedding-model",),
                default_model="embedding-model",
                location="local",
                cost_warning=False,
                usage_note="local",
                available=enabled,
            ),
            RagProfile(
                id="ollama-chat",
                name="Ollama Chat",
                capability="chat",
                provider="ollama",
                models=("chat-model",),
                default_model="chat-model",
                location="local",
                cost_warning=False,
                usage_note="local",
                available=enabled,
            ),
            RagProfile(
                id="openrouter-chat",
                name="OpenRouter Chat",
                capability="chat",
                provider="openrouter",
                models=("remote-model",),
                default_model="remote-model",
                location="remote",
                cost_warning=True,
                usage_note="remote",
                available=enabled,
            ),
            RagProfile(
                id="postgres-vector",
                name="Postgres Vector",
                capability="vector",
                provider="postgresql",
                models=(),
                default_model=None,
                location="backend",
                cost_warning=False,
                usage_note="backend",
                available=enabled,
            ),
        )

    def list_profiles(self, capability: str | None = None) -> tuple[RagProfile, ...]:
        return tuple(
            profile
            for profile in self.profiles
            if capability is None or profile.capability == capability
        )


def test_document_chat_blueprint_passes_contract_and_semantic_gates() -> None:
    blueprint = _rag_blueprint()
    assert blueprint_semantic_issues(blueprint) == []
    assert blueprint.ragProfiles.embedding == "ollama-embedding"
    assert blueprint.ragProfiles.vector == "postgres-vector"
    assert blueprint.ragProfiles.chat == "ollama-chat"


def test_document_chat_recipe_is_selected_for_relevant_prompts() -> None:
    recipes = select_builder_skills("chat with my pdf document", project_type="app")
    assert "document-chat" in {recipe.id for recipe in recipes}
    assert builder_skill_issues(_rag_blueprint(), recipes) == []


def test_compiler_builds_full_rag_pipeline_with_explicit_profiles() -> None:
    compiled = _compile(_rag_blueprint())
    report = verify_compiled_blueprint(compiled)
    assert report.passed, [issue.message for issue in report.issues]

    upload_screen, chat_screen = compiled.document["screens"]
    node_types = {node["type"] for node in upload_screen["nodes"]}
    assert {"file-input", "text", "button"} <= node_types
    assert any(
        node["props"].get("label") == "Open document chat"
        for node in upload_screen["nodes"]
        if node["type"] == "button"
    )
    assert chat_screen["nodes"][0]["type"] == "chat"
    assert chat_screen["nodes"][0]["responsive"]["tablet"]["w"] == 640
    assert chat_screen["nodes"][0]["responsive"]["desktop"]["w"] == 960

    upload_graph = upload_screen["logicGraphs"][0]
    assert upload_graph["purpose"] == "ingestion"
    upload_actions = {
        node["payload"]["type"] for node in upload_graph["nodes"] if node["kind"] == "action"
    }
    assert {
        "document-upload",
        "vector-store",
        "document-load",
        "text-split",
        "embedding-generate",
    } <= upload_actions
    assert "navigate" not in upload_actions
    open_chat_graph = upload_screen["logicGraphs"][1]
    assert {
        node["payload"]["type"] for node in open_chat_graph["nodes"] if node["kind"] == "action"
    } == {"navigate"}
    upload_node = next(
        node
        for node in upload_graph["nodes"]
        if node["kind"] == "action" and node["payload"]["type"] == "document-upload"
    )
    mapping = upload_node["inputMappings"]["mediaReference"]
    assert mapping["property"] == "value"
    profile_ids = {
        node["payload"].get("connectionProfileId")
        for node in upload_graph["nodes"]
        if node["kind"] == "action"
    }
    assert {"ollama-embedding", "postgres-vector"} <= profile_ids
    assert "" not in profile_ids

    chat_graph = chat_screen["logicGraphs"][0]
    assert chat_graph["purpose"] == "chat"
    chat_actions = {
        node["payload"]["type"] for node in chat_graph["nodes"] if node["kind"] == "action"
    }
    assert {
        "chat-message",
        "chat-input",
        "ai-agent",
        "chat-model",
        "vector-store",
        "embedding-generate",
        "prompt-template",
    } <= chat_actions
    assert any(edge.get("kind") == "resource" for edge in chat_graph["edges"])
    serialized = json.dumps(compiled.document)
    assert "apiKey" not in serialized
    assert "openrouter_api" not in serialized


def test_ingest_still_auto_navigates_without_explicit_chat_workflow() -> None:
    payload = json.loads(json.dumps(_DOCUMENT_CHAT_EXAMPLE))
    payload["screens"][0]["components"] = [
        component
        for component in payload["screens"][0]["components"]
        if component["key"] != "open_chat"
    ]
    payload["screens"][0]["workflows"] = [
        workflow
        for workflow in payload["screens"][0]["workflows"]
        if workflow["key"] != "open_chat"
    ]
    normalize_blueprint_payload(
        payload,
        available_rag_profiles={
            "embedding": ("ollama-embedding",),
            "chat": ("ollama-chat",),
            "vector": ("postgres-vector",),
        },
    )
    blueprint = AppBlueprintV1.model_validate(payload)
    assert blueprint_semantic_issues(blueprint) == []

    compiled = _compile(blueprint)
    actions = {
        node["payload"]["type"]
        for node in compiled.document["screens"][0]["logicGraphs"][0]["nodes"]
        if node["kind"] == "action"
    }
    assert "navigate" in actions
    assert verify_compiled_blueprint(compiled).passed


def test_document_chat_compilation_is_deterministic() -> None:
    blueprint = _rag_blueprint()
    assert _compile(blueprint) == _compile(blueprint)


def test_contract_rejects_rag_actions_without_widgets_or_profiles() -> None:
    payload = json.loads(json.dumps(_DOCUMENT_CHAT_EXAMPLE))
    payload["ragProfiles"] = {}
    with pytest.raises(ValueError, match="ragProfiles"):
        AppBlueprintV1.model_validate(payload)

    payload = json.loads(json.dumps(_DOCUMENT_CHAT_EXAMPLE))
    payload["screens"][0]["workflows"][0]["actions"][0]["fileInputKey"] = "missing"
    with pytest.raises(ValueError, match="file-input"):
        AppBlueprintV1.model_validate(payload)


def test_rag_profile_issues_fail_closed_for_unavailable_or_hallucinated_profiles() -> None:
    blueprint = _rag_blueprint()
    assert _rag_profile_issues(blueprint, StubRegistry()) == []

    assert _rag_profile_issues(blueprint, None)
    assert _rag_profile_issues(blueprint, StubRegistry(enabled=False))

    blueprint.ragProfiles.chat = "hallucinated-profile"
    issues = _rag_profile_issues(blueprint, StubRegistry())
    assert any("hallucinated-profile" in issue for issue in issues)


def test_compiled_rag_document_validates_as_an_exportable_manifest() -> None:
    compiled = _compile(_rag_blueprint())
    manifest = rag_manifest()
    screens = deepcopy(compiled.document["screens"])
    design_system = deepcopy(compiled.document["designSystem"])
    manifest["project"]["designSystem"] = design_system
    manifest["project"]["screens"] = screens
    manifest["layout"]["designSystem"] = deepcopy(design_system)
    manifest["layout"]["screens"] = [
        {
            "screenId": screen["id"],
            "path": screen["path"],
            "nodes": deepcopy(screen["nodes"]),
            "appearance": deepcopy(screen.get("appearance")),
        }
        for screen in screens
    ]
    rag_requirement = next(
        requirement
        for requirement in manifest["runtime"]["requirements"]
        if requirement["capability"] == "rag"
    )
    rag_requirement["requiredBy"] = [
        graph["id"] for screen in screens for graph in screen["logicGraphs"]
    ]
    manifest["runtime"]["routes"] = [
        {"screenId": screen["id"], "path": screen["path"]} for screen in screens
    ]

    report = validate_manifest(
        GeneratedAppManifest.model_validate(manifest),
        ManifestLimits(
            max_screens=50,
            max_routes=50,
            max_nodes=5_000,
            max_depth=30,
            max_graphs=500,
            max_logic_nodes=1_000,
            max_edges=2_000,
        ),
    )

    assert "rag" in report.capabilities
    assert "document-upload" in report.action_types


def test_chat_panel_is_capped_to_the_mobile_viewport() -> None:
    blueprint = _rag_blueprint()
    compiled = _compile(blueprint)
    chat = compiled.document["screens"][1]["nodes"][0]
    assert float(chat["y"]) + float(chat["h"]) <= 780
