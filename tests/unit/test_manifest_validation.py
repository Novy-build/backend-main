from __future__ import annotations

from copy import deepcopy

import pytest
from app.application.contracts.generated_app import GeneratedAppManifest, SetThemePayload
from app.application.generation.validation import ManifestLimits, validate_manifest
from app.domain.errors import InvalidManifestError
from pydantic import ValidationError

from tests.manifest_fixtures import (
    blank_manifest,
    chart_manifest,
    component_manifest,
    rag_manifest,
    runtime_manifest,
)


@pytest.fixture
def limits() -> ManifestLimits:
    return ManifestLimits(
        max_screens=50,
        max_routes=50,
        max_nodes=5_000,
        max_depth=30,
        max_graphs=500,
        max_logic_nodes=1_000,
        max_edges=2_000,
    )


@pytest.mark.unit
def test_frontend_component_manifest_is_semantically_valid(limits: ManifestLimits) -> None:
    manifest = GeneratedAppManifest.model_validate(component_manifest())

    report = validate_manifest(manifest, limits)

    assert report.capabilities == ("database", "deployment")
    assert report.action_types == ()
    assert any("Collection records" in warning for warning in report.warnings)


@pytest.mark.unit
def test_chart_manifest_is_semantically_valid(limits: ManifestLimits) -> None:
    manifest = GeneratedAppManifest.model_validate(chart_manifest())

    report = validate_manifest(manifest, limits)

    assert report.capabilities == ("database", "deployment")
    assert report.action_types == ("load-chart-data", "load-list-items")
    assert [node.type for node in manifest.layout.screens[0].nodes] == [
        "chart",
        "chart",
        "listview",
    ]


@pytest.mark.unit
def test_rejects_load_list_items_with_a_non_list_target(limits: ManifestLimits) -> None:
    payload = chart_manifest()
    graph = payload["project"]["screens"][0]["logicGraphs"][1]
    graph["nodes"][1]["payload"]["targetNodeId"] = "sales_chart"
    manifest = GeneratedAppManifest.model_validate(payload)

    with pytest.raises(InvalidManifestError) as caught:
        validate_manifest(manifest, limits)

    assert any(
        issue["message"] == "Load List Items requires a ListView target."
        for issue in caught.value.details["issues"]
    )


@pytest.mark.unit
def test_rejects_unknown_chart_type() -> None:
    payload = chart_manifest()
    payload["project"]["screens"][0]["nodes"][0]["props"]["chartType"] = "scatter"

    with pytest.raises(ValidationError):
        GeneratedAppManifest.model_validate(payload)


@pytest.mark.unit
def test_rejects_invalid_chart_palette_color() -> None:
    payload = chart_manifest()
    payload["project"]["screens"][0]["nodes"][0]["props"]["palette"] = ["red"]

    with pytest.raises(ValidationError):
        GeneratedAppManifest.model_validate(payload)


@pytest.mark.unit
def test_rejects_chart_with_non_numeric_value_field(limits: ManifestLimits) -> None:
    payload = chart_manifest()
    payload["appData"]["collections"][0]["fields"][1]["type"] = "text"
    manifest = GeneratedAppManifest.model_validate(payload)

    with pytest.raises(InvalidManifestError) as caught:
        validate_manifest(manifest, limits)

    assert any(
        issue["path"].endswith("series[0].valueFieldId") for issue in caught.value.details["issues"]
    )


@pytest.mark.unit
def test_rejects_chart_with_mismatched_static_series_length(limits: ManifestLimits) -> None:
    payload = chart_manifest()
    payload["project"]["screens"][0]["nodes"][0]["props"]["dataSource"]["series"][0]["values"] = [1]
    manifest = GeneratedAppManifest.model_validate(payload)

    with pytest.raises(InvalidManifestError) as caught:
        validate_manifest(manifest, limits)

    assert any(
        issue["path"].endswith("series[0].values") for issue in caught.value.details["issues"]
    )


@pytest.mark.unit
def test_rejects_unsupported_project_version(limits: ManifestLimits) -> None:
    payload = blank_manifest()
    payload["project"]["schemaVersion"] = 12
    manifest = GeneratedAppManifest.model_validate(payload)

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(manifest, limits)

    assert raised.value.code == "invalid_manifest"
    assert raised.value.details["issues"][0]["path"] == "project.schemaVersion"


@pytest.mark.unit
def test_accepts_strict_schema_v13_manifest_for_compatibility(limits: ManifestLimits) -> None:
    payload = blank_manifest()
    payload["project"]["schemaVersion"] = 13

    report = validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    assert report.capabilities == ("deployment",)


@pytest.mark.unit
def test_set_theme_contract_accepts_declared_modes_and_rejects_unknown_values() -> None:
    assert (
        SetThemePayload.model_validate({"type": "set-theme", "theme": "system"}).theme == "system"
    )

    with pytest.raises(ValidationError):
        SetThemePayload.model_validate({"type": "set-theme", "theme": "sepia"})


@pytest.mark.unit
@pytest.mark.parametrize("theme", ["light", "dark", "system", "toggle"])
def test_set_theme_manifest_remains_a_browser_only_workflow(
    limits: ManifestLimits, theme: str
) -> None:
    payload = runtime_manifest()
    action = payload["project"]["screens"][0]["logicGraphs"][0]["nodes"][1]
    action["payload"] = {"type": "set-theme", "theme": theme}
    action.pop("inputMappings")

    report = validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    assert report.action_types == ("set-theme",)
    assert "unsupported" not in " ".join(report.warnings).lower()


def _design_system() -> dict[str, object]:
    colors = {
        "primary": "#5551f2",
        "accent": "#ec4899",
        "canvas": "#f5f6f8",
        "surface": "#ffffff",
        "surfaceElevated": "#ffffff",
        "text": "#0e1013",
        "textMuted": "#565b66",
        "border": "#e5e6ea",
        "success": "#0ea974",
        "warning": "#d97706",
        "danger": "#dc2626",
    }
    return {
        "colors": colors,
        "darkColors": {**colors, "canvas": "#0b0d11", "surface": "#15181e"},
        "typography": {
            "bodyFontFamily": "Inter, system-ui, sans-serif",
            "headingFontFamily": "Georgia, serif",
        },
        "radii": {"small": 6, "medium": 12, "large": 24, "pill": 999},
        "styles": [
            {
                "id": "style_icon",
                "name": "Navigation icon",
                "componentType": "icon",
                "appearance": {"textColor": "var(--novy-app-primary)"},
            }
        ],
    }


@pytest.mark.unit
def test_accepts_schema_v14_design_system_icon_and_responsive_styles(
    limits: ManifestLimits,
) -> None:
    payload = blank_manifest()
    payload["project"]["schemaVersion"] = 14
    design_system = _design_system()
    payload["project"]["designSystem"] = deepcopy(design_system)
    payload["layout"]["designSystem"] = deepcopy(design_system)
    appearance = {
        "backgroundColor": "var(--novy-app-canvas)",
        "dark": {"backgroundColor": "#0b0d11"},
    }
    payload["project"]["screens"][0]["appearance"] = deepcopy(appearance)
    payload["layout"]["screens"][0]["appearance"] = deepcopy(appearance)
    icon = {
        "id": "icon_learning",
        "type": "icon",
        "x": 20,
        "y": 20,
        "w": 32,
        "h": 32,
        "styleId": "style_icon",
        "appearance": {
            "gradient": {
                "angle": 135,
                "stops": [
                    {"color": "#5551f2", "position": 0},
                    {"color": "#ec4899", "position": 100},
                ],
            },
            "boxShadows": [{"x": 0, "y": 0, "blur": 18, "spread": 1, "color": "#5551f266"}],
            "backdropBlur": 8,
            "clipContent": False,
        },
        "responsive": {
            "desktop": {
                "x": 80,
                "appearance": {"textColor": "var(--novy-app-accent)"},
            }
        },
        "props": {"icon": "graduation-cap", "label": "Learning", "strokeWidth": 1.5},
    }
    payload["project"]["screens"][0]["nodes"] = [deepcopy(icon)]
    payload["layout"]["screens"][0]["nodes"] = [deepcopy(icon)]

    report = validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    assert report.capabilities == ("deployment",)


@pytest.mark.unit
def test_accepts_field_style_and_per_side_borders(limits: ManifestLimits) -> None:
    payload = blank_manifest()
    field = {
        "id": "field_note",
        "type": "input",
        "x": 0,
        "y": 0,
        "w": 240,
        "h": 56,
        "appearance": {
            "borderSides": {
                "bottom": {"width": 2, "style": "solid", "color": "#5551f2"},
                "top": {"width": 0},
            },
        },
        "props": {
            "label": "Note",
            "placeholder": "Write your note",
            "inputType": "text",
            "multiline": False,
            "fieldStyle": "underline",
        },
    }
    payload["project"]["screens"][0]["nodes"] = [deepcopy(field)]
    payload["layout"]["screens"][0]["nodes"] = [deepcopy(field)]

    report = validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    assert report.capabilities == ("deployment",)


@pytest.mark.unit
def test_rejects_unsafe_per_side_border_color(limits: ManifestLimits) -> None:
    payload = blank_manifest()
    field = {
        "id": "field_bad",
        "type": "input",
        "x": 0,
        "y": 0,
        "w": 240,
        "h": 56,
        "appearance": {"borderSides": {"bottom": {"color": "url(javascript:bad)"}}},
        "props": {"label": "Note", "placeholder": "Write", "fieldStyle": "underline"},
    }
    payload["project"]["screens"][0]["nodes"] = [deepcopy(field)]
    payload["layout"]["screens"][0]["nodes"] = [deepcopy(field)]

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    paths = {issue["path"] for issue in raised.value.details["issues"]}
    assert "component:field_bad.appearance.borderSides.bottom.color" in paths


@pytest.mark.unit
def test_rejects_missing_reusable_style_and_unsafe_responsive_appearance(
    limits: ManifestLimits,
) -> None:
    payload = blank_manifest()
    icon = {
        "id": "icon_bad",
        "type": "icon",
        "x": 0,
        "y": 0,
        "w": 24,
        "h": 24,
        "styleId": "missing_style",
        "responsive": {"desktop": {"appearance": {"textColor": "url(javascript:bad)"}}},
        "props": {"icon": "box", "label": "", "strokeWidth": 1.75},
    }
    payload["project"]["screens"][0]["nodes"] = [deepcopy(icon)]
    payload["layout"]["screens"][0]["nodes"] = [deepcopy(icon)]

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    paths = {issue["path"] for issue in raised.value.details["issues"]}
    assert "component:icon_bad.styleId" in paths
    assert "component:icon_bad.responsive.desktop.appearance.textColor" in paths


@pytest.mark.unit
def test_rejects_layout_that_disagrees_with_project(limits: ManifestLimits) -> None:
    payload = deepcopy(component_manifest())
    payload["layout"]["screens"][0]["nodes"][0]["x"] = 999
    manifest = GeneratedAppManifest.model_validate(payload)

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(manifest, limits)

    paths = {issue["path"] for issue in raised.value.details["issues"]}
    assert "layout.screens[0].nodes[0].x" in paths


@pytest.mark.unit
def test_rejects_missing_inferred_runtime_capability(limits: ManifestLimits) -> None:
    payload = component_manifest()
    payload["runtime"]["requirements"] = [
        requirement
        for requirement in payload["runtime"]["requirements"]
        if requirement["capability"] != "database"
    ]
    manifest = GeneratedAppManifest.model_validate(payload)

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(manifest, limits)

    assert any(issue["path"] == "runtime.requirements" for issue in raised.value.details["issues"])


@pytest.mark.unit
def test_enforces_component_count_limit() -> None:
    manifest = GeneratedAppManifest.model_validate(component_manifest())
    limits = ManifestLimits(
        max_screens=50,
        max_routes=50,
        max_nodes=1,
        max_depth=30,
        max_graphs=500,
        max_logic_nodes=1_000,
        max_edges=2_000,
    )

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(manifest, limits)

    assert any("component limit" in issue["message"] for issue in raised.value.details["issues"])


@pytest.mark.unit
def test_accepts_matching_typed_resource_ports(limits: ManifestLimits) -> None:
    payload = blank_manifest()
    camera = {
        "id": "camera",
        "type": "camera",
        "x": 0,
        "y": 0,
        "w": 320,
        "h": 200,
        "props": {"label": "Camera", "facingMode": "user", "captureLabel": "Capture"},
    }
    payload["project"]["screens"][0]["nodes"] = [camera]
    payload["layout"]["screens"][0]["nodes"] = [deepcopy(camera)]
    payload["project"]["screens"][0]["behaviors"] = [
        {
            "id": "behavior",
            "name": "Load document",
            "event": "change",
            "graphId": "graph",
            "targetNodeId": "camera",
        }
    ]
    payload["project"]["screens"][0]["logicGraphs"] = [
        {
            "id": "graph",
            "name": "Resource graph",
            "sourceNodeId": "camera",
            "purpose": "ingestion",
            "nodes": [
                {"kind": "trigger", "id": "trigger", "event": "change"},
                {
                    "kind": "action",
                    "id": "loader",
                    "payload": {
                        "type": "document-load",
                        "source": "inline",
                        "sourceReference": "",
                        "documentId": "document",
                        "title": "Title",
                        "text": "Body",
                        "metadata": {},
                    },
                },
                {
                    "kind": "action",
                    "id": "store",
                    "payload": {
                        "type": "vector-store",
                        "operation": "upsert",
                        "connectionProfileId": "profile",
                        "indexName": "documents",
                        "namespace": "",
                        "documentInputMode": "document-loader",
                        "conflictMode": "upsert",
                        "documentId": "",
                        "topK": 5,
                        "minimumScore": 0,
                    },
                },
            ],
            "edges": [
                {
                    "id": "control",
                    "fromNodeId": "trigger",
                    "fromPort": "next",
                    "toNodeId": "loader",
                    "toPort": "in",
                    "kind": "control",
                },
                {
                    "id": "resource",
                    "fromNodeId": "loader",
                    "fromPort": "documents",
                    "toNodeId": "store",
                    "toPort": "documents",
                    "kind": "resource",
                },
            ],
        }
    ]
    payload["runtime"]["requirements"].append(
        {
            "capability": "rag",
            "configurationOwner": "backend",
            "requiredBinding": "rag.knowledge-index",
            "requiredBy": ["loader", "store"],
        }
    )
    payload["runtime"]["requirements"].append(
        {
            "capability": "camera",
            "configurationOwner": "browser",
            "requiredBinding": "browser.camera-permission",
            "requiredBy": ["camera"],
        }
    )

    report = validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    assert report.action_types == ("document-load", "vector-store")
    assert "rag" in report.capabilities


@pytest.mark.unit
def test_rag_manifest_is_semantically_valid(limits: ManifestLimits) -> None:
    manifest = GeneratedAppManifest.model_validate(rag_manifest())

    report = validate_manifest(manifest, limits)

    assert "rag" in report.capabilities
    assert "ai-agent" in report.action_types
    assert "vector-store" in report.action_types
    assert not any("not supported" in warning for warning in report.warnings)


@pytest.mark.unit
def test_rejects_a_chunk_overlap_that_is_not_smaller_than_the_chunk_size(
    limits: ManifestLimits,
) -> None:
    payload = rag_manifest()
    graph = payload["project"]["screens"][0]["logicGraphs"][0]
    for node in graph["nodes"]:
        if node["id"] == "action_split":
            node["payload"]["chunkOverlap"] = node["payload"]["chunkSize"]

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    assert any("Chunk overlap" in issue["message"] for issue in raised.value.details["issues"])


@pytest.mark.unit
def test_rejects_a_vector_store_without_an_index_name(limits: ManifestLimits) -> None:
    payload = rag_manifest()
    graph = payload["project"]["screens"][0]["logicGraphs"][0]
    for node in graph["nodes"]:
        if node["id"] == "action_store":
            node["payload"]["indexName"] = ""

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    assert any("index name" in issue["message"] for issue in raised.value.details["issues"])


@pytest.mark.unit
def test_rejects_a_collection_document_source_without_a_content_field(
    limits: ManifestLimits,
) -> None:
    payload = rag_manifest()
    graph = payload["project"]["screens"][0]["logicGraphs"][0]
    for node in graph["nodes"]:
        if node["id"] == "action_load":
            node["payload"]["source"] = "collection"
            node["payload"]["collectionId"] = "collection_missing"

    with pytest.raises(InvalidManifestError) as raised:
        validate_manifest(GeneratedAppManifest.model_validate(payload), limits)

    assert raised.value.details["issues"][0]["path"].endswith("collectionId")
