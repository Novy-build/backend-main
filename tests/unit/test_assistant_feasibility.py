from __future__ import annotations

import json

import pytest
from app.application.assistant.capability_catalog import build_capability_catalog
from app.application.assistant.feasibility import evaluate_feasibility
from app.application.contracts.assistant_design import DesignIntentV1
from app.application.contracts.assistant_feasibility import (
    CapabilityCatalogV1,
    FeasibilityReportV1,
)
from pydantic import ValidationError

from tests.assistant_fixtures import design_intent


def report(payload: dict | None = None) -> FeasibilityReportV1:
    return evaluate_feasibility(
        DesignIntentV1.model_validate(payload or design_intent()),
        build_capability_catalog(),
        project_type="app",
    )


@pytest.mark.unit
def test_catalog_is_derived_from_active_contracts_and_versioned_descriptor() -> None:
    catalog = build_capability_catalog()

    assert isinstance(catalog, CapabilityCatalogV1)
    assert (
        catalog.projectSchemaVersion,
        catalog.manifestVersion,
        catalog.layoutVersion,
        catalog.assistantBlueprintVersion,
    ) == (14, 2, 2, 1)
    assert catalog.supportedProjectTypes == ["app", "website"]
    assistant_components = {entry.id: entry for entry in catalog.assistantComponents}
    assert set(assistant_components) == {
        "button",
        "chat",
        "checkbox",
        "divider",
        "dropdown",
        "file-input",
        "icon",
        "image",
        "input",
        "list",
        "switch",
        "text",
    }
    assert "label" in assistant_components["button"].properties
    assert "chart" in {entry.id for entry in catalog.runtimeComponents}
    assert "load-chart-data" in catalog.runtimeOnlyActions
    assert "navigate" not in catalog.runtimeOnlyActions
    assert catalog.layout.primitives == ["column", "row", "container"]
    assert catalog.layout.grid is False
    assert catalog.data.fieldTypes == ["text", "number", "boolean", "date"]
    assert {item.id for item in catalog.unsupported} >= {
        "css-grid",
        "viewport-anchor",
        "interactive-map",
        "animation",
        "custom-font",
    }


@pytest.mark.unit
def test_catalog_and_report_contracts_reject_unknown_fields_and_bad_aggregates() -> None:
    raw_catalog = build_capability_catalog().model_dump(mode="json")
    raw_catalog["inventedCapability"] = True
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CapabilityCatalogV1.model_validate(raw_catalog)

    raw_report = report().model_dump(mode="json")
    raw_report["approximationCount"] = 0
    with pytest.raises(ValidationError, match="approximation count"):
        FeasibilityReportV1.model_validate(raw_report)


@pytest.mark.unit
def test_feasibility_classifies_direct_composable_approximation_and_unsupported() -> None:
    payload = design_intent()
    region = payload["screens"][0]["regions"][0]
    region["role"] = "secondary card collection"
    region["layoutMode"] = "grid"
    region["children"] = [
        {**region, "key": "card_one", "layoutMode": "stack", "children": []},
        {**region, "key": "card_two", "layoutMode": "stack", "children": []},
    ]
    region["interactionIntent"] = {
        "kind": "reveal",
        "outcome": "Reveal an animated location map.",
    }

    result = report(payload)
    classifications = {mapping.classification for mapping in result.mappings}

    assert classifications == {"direct", "composable", "approximation", "unsupported"}
    assert result.status == "blocked"
    assert any(mapping.catalogCapability == "interactive-map" for mapping in result.mappings)
    assert any(mapping.catalogCapability == "animation" for mapping in result.mappings)


@pytest.mark.unit
def test_primary_dashboard_grid_blocks_known_v1_composition_ugliness() -> None:
    payload = design_intent()
    payload["projectArchetype"] = "dashboard"
    region = payload["screens"][0]["regions"][0]
    region["layoutMode"] = "grid"
    region["children"] = [
        {**region, "key": f"metric_{index}", "layoutMode": "stack", "children": []}
        for index in range(6)
    ]

    result = report(payload)
    grid = next(mapping for mapping in result.mappings if mapping.catalogCapability == "css-grid")

    assert result.status == "blocked"
    assert grid.classification == "approximation"
    assert grid.severity == "major"
    assert grid.blocking is True
    assert result.predictedFidelity < 80


@pytest.mark.unit
@pytest.mark.parametrize(
    ("behavior", "capability"),
    [
        ("Keep the Save primary action fixed and bottom-anchored.", "viewport-anchor"),
        ("Animate the required primary transition as a motion timeline.", "animation"),
    ],
)
def test_required_viewport_anchor_and_animation_block_before_lowering(
    behavior: str,
    capability: str,
) -> None:
    payload = design_intent()
    payload["screens"][0]["responsiveRules"] = [
        {"viewportClass": "all", "behavior": behavior, "priority": "required"}
    ]

    result = report(payload)
    mapping = next(item for item in result.mappings if item.catalogCapability == capability)

    assert mapping.blocking is True
    assert result.status == "blocked"


@pytest.mark.unit
def test_proprietary_font_is_disclosed_as_nonblocking_approximation() -> None:
    payload = design_intent()
    payload["visualSystem"]["headingTypography"].update(
        {
            "requestedFamily": "Acme Proprietary Display",
            "requiresExactFamily": True,
            "family": "inter",
        }
    )

    result = report(payload)
    font = next(
        mapping
        for mapping in result.mappings
        if mapping.requirementId == "visual-heading-font"
    )

    assert font.classification == "approximation"
    assert font.severity == "major"
    assert font.blocking is False
    assert result.status == "approximate"
    assert "allowlisted" in (font.safeAlternative or "")


@pytest.mark.unit
def test_report_serialization_contains_no_blueprint_or_unsupported_json() -> None:
    result = report()
    serialized = json.dumps(result.model_dump(mode="json"))

    assert "components" not in serialized
    assert '"type": "map"' not in serialized
    assert '"type": "animation"' not in serialized
    assert "apiKey" not in serialized
