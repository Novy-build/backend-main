"""Authoritative active-capability catalog for the assistant design pipeline."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import TypeAdapter

from app.application.contracts.assistant import (
    AppBlueprintV1,
    BlueprintAction,
    BlueprintComponent,
    BlueprintLayoutGroup,
)
from app.application.contracts.assistant_feasibility import (
    CapabilityCatalogV1,
    CapabilityEntry,
    DataCapabilityCatalog,
    LayoutCapabilityCatalog,
    ResponsiveCapabilityCatalog,
    StylingCapabilityCatalog,
    UnsupportedCapability,
)
from app.application.contracts.generated_app import ActionPayload, ComponentNode
from app.application.contracts.project import TemplatePayload

_CURATED_UNSUPPORTED = (
    UnsupportedCapability(
        id="css-grid",
        category="layout",
        severity="major",
        reason="The V1 assistant layout contract has rows, columns, and containers but no grid.",
        safeAlternative="Use a bounded composition of rows and columns or simplify the grid.",
    ),
    UnsupportedCapability(
        id="overlay-layout",
        category="layout",
        severity="major",
        reason="The V1 assistant cannot author overlap or layered positioning safely.",
        safeAlternative="Use a linear stack with separate foreground and supporting regions.",
    ),
    UnsupportedCapability(
        id="freeform-layout",
        category="layout",
        severity="critical",
        reason="The V1 assistant cannot preserve arbitrary freeform composition across viewports.",
        safeAlternative="Convert the composition to bounded rows, columns, and containers.",
    ),
    UnsupportedCapability(
        id="viewport-anchor",
        category="responsive",
        severity="major",
        reason="The V1 assistant contract cannot guarantee sticky or bottom-anchored regions.",
        safeAlternative="Place the action after the content in normal responsive flow.",
    ),
    UnsupportedCapability(
        id="interactive-map",
        category="component",
        severity="critical",
        reason="The active generated-app contract has no map component or configured map provider.",
        safeAlternative=(
            "Use an address list and an external navigation link after provider selection."
        ),
    ),
    UnsupportedCapability(
        id="animation",
        category="interaction",
        severity="major",
        reason="The V1 assistant contract has no authored animation or timeline capability.",
        safeAlternative=(
            "Use static state changes and accessible transitions supplied by the runtime."
        ),
    ),
    UnsupportedCapability(
        id="custom-font",
        category="visual",
        severity="moderate",
        reason="Generated apps cannot bundle or download an arbitrary proprietary font.",
        safeAlternative="Use the closest allowlisted or system font family.",
    ),
    UnsupportedCapability(
        id="media-playback",
        category="component",
        severity="major",
        reason="The active assistant contract has no audio or video playback component.",
        safeAlternative="Use an image and a clearly labelled external media link.",
    ),
    UnsupportedCapability(
        id="three-dimensional-content",
        category="component",
        severity="major",
        reason="The active assistant contract cannot author interactive 3D scenes.",
        safeAlternative="Use a static image sequence or select a future approved 3D capability.",
    ),
)


@lru_cache(maxsize=4)
def build_capability_catalog(*, blueprint_version: int = 1) -> CapabilityCatalogV1:
    """Build facts from strict contracts plus the small versioned unsupported descriptor."""
    v2 = blueprint_version == 2
    assistant_components = _variant_entries(TypeAdapter(BlueprintComponent).json_schema())
    runtime_components = _variant_entries(TypeAdapter(ComponentNode).json_schema())
    assistant_actions = _variant_entries(TypeAdapter(BlueprintAction).json_schema())
    runtime_actions = _variant_entries(TypeAdapter(ActionPayload).json_schema())
    assistant_action_ids = {entry.id for entry in assistant_actions}
    project_types = _literal_values(
        TemplatePayload.model_json_schema()["properties"]["projectType"]
    )
    design_schema = AppBlueprintV1.model_json_schema()["$defs"]["BlueprintDesign"]
    design_properties = design_schema["properties"]
    layout_schema = BlueprintLayoutGroup.model_json_schema()["properties"]
    return CapabilityCatalogV1(
        version=1,
        projectSchemaVersion=14,
        manifestVersion=2,
        layoutVersion=2,
        assistantBlueprintVersion=blueprint_version if blueprint_version in {1, 2} else 1,
        supportedProjectTypes=project_types,
        assistantComponents=assistant_components,
        runtimeComponents=runtime_components,
        layout=LayoutCapabilityCatalog(
            primitives=_literal_values(layout_schema["layout"]),
            widthModes=["content", "wide", "full", "stretch"],
            gapModes=_literal_values(layout_schema["gap"]),
            maxGroupDepth=3,
            grid=False,
            overlay=False,
            freeform=False,
            viewportAnchoring=v2,
            breakpointLayoutChanges=False,
        ),
        styling=StylingCapabilityCatalog(
            presetPalettes=_literal_values(design_properties["palette"]),
            presetTypography=_literal_values(design_properties["typography"]),
            fieldStyles=_literal_values(design_properties["fieldStyle"]),
            semanticLightDarkTokens=True,
            arbitraryCss=False,
            customFontLoading=False,
            explicitDefaultTheme=v2,
        ),
        responsive=ResponsiveCapabilityCatalog(
            viewportClasses=["mobile", "tablet", "desktop"],
            deterministicGeometry=True,
            visibilityOverrides=True,
            appearanceOverrides=True,
            typographyOverrides=True,
            layoutModeChanges=False,
            intrinsicHeight=True,
        ),
        data=DataCapabilityCatalog(
            fieldTypes=["text", "number", "boolean", "date"],
            collectionBindings=True,
            routeRecordBindings=True,
            boundedSeedRecords=False,
        ),
        assistantWorkflowActions=assistant_actions,
        runtimeActions=runtime_actions,
        runtimeOnlyActions=sorted(
            entry.id for entry in runtime_actions if entry.id not in assistant_action_ids
        ),
        unsupported=list(_CURATED_UNSUPPORTED),
    )


def compact_catalog_payload(catalog: CapabilityCatalogV1) -> dict[str, Any]:
    """Bounded prompt representation without repeating full JSON schemas."""
    return {
        "version": catalog.version,
        "contracts": {
            "projectSchema": catalog.projectSchemaVersion,
            "manifest": catalog.manifestVersion,
            "layout": catalog.layoutVersion,
            "assistantBlueprint": catalog.assistantBlueprintVersion,
        },
        "projectTypes": catalog.supportedProjectTypes,
        "assistantComponents": [entry.id for entry in catalog.assistantComponents],
        "layout": catalog.layout.model_dump(mode="json"),
        "styling": catalog.styling.model_dump(mode="json"),
        "responsive": catalog.responsive.model_dump(mode="json"),
        "data": catalog.data.model_dump(mode="json"),
        "assistantActions": [entry.id for entry in catalog.assistantWorkflowActions],
        "runtimeOnlyActions": catalog.runtimeOnlyActions,
        "unsupported": [item.model_dump(mode="json") for item in catalog.unsupported],
    }


def _variant_entries(schema: dict[str, Any]) -> list[CapabilityEntry]:
    definitions = schema.get("$defs", {})
    branches = schema.get("oneOf") or schema.get("anyOf") or []
    entries: list[CapabilityEntry] = []
    for branch in branches:
        if not isinstance(branch, dict):
            continue
        reference = branch.get("$ref")
        definition = (
            definitions.get(str(reference).rsplit("/", 1)[-1])
            if isinstance(reference, str)
            else branch
        )
        if not isinstance(definition, dict):
            continue
        properties = definition.get("properties")
        if not isinstance(properties, dict):
            continue
        discriminator = properties.get("type")
        if not isinstance(discriminator, dict):
            continue
        identifier = discriminator.get("const")
        if not isinstance(identifier, str):
            continue
        entries.append(
            CapabilityEntry(
                id=identifier,
                properties=sorted(
                    property_name
                    for property_name in properties
                    if property_name not in {"type", "key", "name", "id"}
                ),
            )
        )
    return sorted(entries, key=lambda entry: entry.id)


def _literal_values(schema: dict[str, Any]) -> list[Any]:
    values = schema.get("enum")
    if isinstance(values, list):
        return values
    constant = schema.get("const")
    return [constant] if constant is not None else []
