"""Deterministic V2 blueprint derivation and lowering to Project v14.

Phase 4 keeps the already-validated V1 semantic blueprint as the model-facing
authoring vocabulary. This module derives bounded V2 intent from the validated
design intent, then lowers V2 into the existing deterministic Project v14
compiler. Fields the current Project contract cannot represent (default theme,
viewport fill, breakpoint layout changes) are rejected by the V2 contract or
reported as deferred intent; they are never silently converted into invented
geometry.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.application.assistant.compiler import CompiledBlueprint, compile_blueprint
from app.application.assistant.design_tokens import _PALETTES, _RADII, _TYPOGRAPHY
from app.application.assistant.v2_normalization import canonicalize_v2_payload
from app.application.assistant.v2_seed import CompiledSeedData, project_seed_data
from app.application.contracts.assistant import (
    AppBlueprintV1,
    BlueprintLayoutComponent,
    BlueprintLayoutGroup,
    ButtonComponent,
    DropdownComponent,
    InputComponent,
    ListComponent,
)
from app.application.contracts.assistant_design import DesignIntentV1, SemanticPalette
from app.application.contracts.assistant_feasibility import FeasibilityReportV1
from app.application.contracts.assistant_v2 import (
    AppBlueprintV2,
    SemanticColorSet,
    V2DesignSystemIntent,
    V2LayoutGroup,
    V2Placement,
    V2ScreenIntent,
)
from app.domain.errors import InvalidAssistantProposalError

_GAPS: dict[str, float] = {"none": 0, "compact": 8, "comfortable": 16, "spacious": 32}
_PADDINGS: dict[str, float] = {"none": 0, "compact": 8, "comfortable": 16, "spacious": 32}
_FONT_KEYS = {
    "inter": "modern-sans",
    "system-sans": "modern-sans",
    "jetbrains-mono": "technical-mono",
    "system-serif": "editorial-serif",
}
_PALETTE_ORDER = ("indigo", "ocean", "emerald", "amber", "rose", "violet", "slate", "monochrome")
_RADIUS_ORDER = ("sharp", "soft", "rounded", "pill")
_V1_TO_V2_MODE = {"column": "stack", "row": "row", "container": "container"}
_V2_TO_V1_MODE = {"stack": "column", "row": "row", "container": "container"}
V2_SUMMARY_MAX_LENGTH = 200


@dataclass(frozen=True, slots=True)
class CompiledV2Blueprint:
    blueprint: AppBlueprintV2
    compiled: CompiledBlueprint
    seedData: CompiledSeedData
    deferredIntent: tuple[str, ...]


def derive_v2_blueprint(
    v1: AppBlueprintV1,
    *,
    intent: DesignIntentV1,
    feasibility: FeasibilityReportV1,
    project_type: str = "app",
) -> AppBlueprintV2:
    """Derive bounded V2 intent from validated V1 content and design intent."""
    design = intent.visualSystem
    design_system = V2DesignSystemIntent(
        defaultTheme=design.defaultTheme,
        lightPalette=_semantic_color_set(design.lightPalette),
        darkPalette=_semantic_color_set(design.darkPalette),
        bodyFontFamily=design.bodyTypography.family,
        headingFontFamily=design.headingTypography.family,
        typeScale=design.typeScale,
        spacingScale=design.spacingScale,
        radiusScale=design.radiusScale,
        rationale=_bounded_summary(
            f"{feasibility.summary} {intent.summary}",
            max_length=V2_SUMMARY_MAX_LENGTH,
        ),
    )
    # Blueprint screens are authoritative for both count and order. Design-intent
    # screens may be reordered, incomplete, or use different keys; they inform
    # feasibility but must not change the V2 intent sequence.
    screen_intents = [
        _screen_intent(screen, project_type=project_type) for screen in v1.screens
    ]
    payload = {
        "version": 2,
        "summary": _bounded_summary(v1.summary),
        "screens": [screen.model_dump() for screen in v1.screens],
        "collections": [collection.model_dump() for collection in v1.collections],
        "design": v1.design.model_dump(),
        "designChanges": [change.model_dump() for change in v1.designChanges],
        "ragProfiles": v1.ragProfiles.model_dump(),
        "designSystem": design_system.model_dump(),
        "screenIntents": [screen_intent.model_dump() for screen_intent in screen_intents],
        "seedRecords": {},
        "rationale": design_system.rationale,
    }
    return AppBlueprintV2.model_validate(canonicalize_v2_payload(payload))


def _bounded_summary(summary: str, *, max_length: int = V2_SUMMARY_MAX_LENGTH) -> str:
    """Fit model-authored prose into a strict V2 text contract."""
    text = " ".join(summary.split())
    if len(text) <= max_length:
        return text
    window = text[: max_length - 1]
    sentence_end = max(window.rfind("."), window.rfind("!"), window.rfind("?"))
    if sentence_end >= 40:
        return window[: sentence_end + 1]
    return f"{window.rstrip()}…"


def compile_v2_blueprint(
    blueprint: AppBlueprintV2,
    *,
    project_id: str,
    project_name: str,
    project_type: str,
    base_revision: int,
    created_at: datetime,
    updated_at: datetime,
) -> CompiledV2Blueprint:
    """Lower V2 where faithful, then compile deterministically to Project v14."""
    palette = blueprint.designSystem.lightPalette.model_dump()
    compiled = compile_blueprint(
        lower_v2_to_v1(blueprint),
        project_id=project_id,
        project_name=project_name,
        project_type=project_type,
        base_revision=base_revision,
        created_at=created_at,
        updated_at=updated_at,
        palette=palette,
    )
    design_system = compiled.document.get("designSystem")
    if not isinstance(design_system, dict):
        raise InvalidAssistantProposalError("The compiled project is missing its design system.")
    design_system["colors"] = palette
    design_system["darkColors"] = blueprint.designSystem.darkPalette.model_dump()
    design_system["defaultTheme"] = blueprint.designSystem.defaultTheme
    screens = compiled.document.get("screens")
    if isinstance(screens, list):
        for screen, blueprint_screen, intent in zip(
            screens,
            blueprint.screens,
            blueprint.screenIntents,
            strict=True,
        ):
            if not isinstance(screen, dict):
                continue
            screen["viewportFill"] = intent.viewportFill
            anchor = _resolve_bottom_anchor(
                compiled,
                screen_key=blueprint_screen.key,
                anchor_key=intent.bottomAnchorNodeId,
            )
            if anchor:
                screen["bottomAnchorNodeId"] = anchor
            else:
                screen.pop("bottomAnchorNodeId", None)
    typography = design_system.get("typography")
    if isinstance(typography, dict):
        body_key = _FONT_KEYS[blueprint.designSystem.bodyFontFamily]
        heading_key = _FONT_KEYS[blueprint.designSystem.headingFontFamily]
        typography["bodyFontFamily"] = _TYPOGRAPHY[body_key]["bodyFontFamily"]
        typography["headingFontFamily"] = _TYPOGRAPHY[heading_key]["headingFontFamily"]
    radii = design_system.get("radii")
    if isinstance(radii, dict):
        nearest_radius = _nearest(
            blueprint.designSystem.radiusScale[1],
            {name: float(_RADII[name]["medium"]) for name in _RADIUS_ORDER},
        )
        radii.update(_RADII[nearest_radius])
    deferred: list[str] = []
    return CompiledV2Blueprint(
        blueprint=blueprint,
        compiled=compiled,
        seedData=project_seed_data(blueprint),
        deferredIntent=tuple(deferred),
    )


def _resolve_bottom_anchor(
    compiled: CompiledBlueprint,
    *,
    screen_key: str,
    anchor_key: str | None,
) -> str | None:
    """Translate an intent-space component key into a compiled node id.

    ``V2ScreenIntent.bottomAnchorNodeId`` references a component key, but the
    Project document stores a node id. The V2 contract already guarantees the
    key exists on the same screen, so a miss is a compiler invariant failure
    rather than a user-correctable design problem.
    """
    if not anchor_key:
        return None
    node_id = compiled.node_ids.get((screen_key, anchor_key))
    if node_id is None:
        raise InvalidAssistantProposalError(
            "The compiled screen is missing the component referenced by its bottom anchor."
        )
    return node_id


def lower_v2_to_v1(blueprint: AppBlueprintV2) -> AppBlueprintV1:
    design = blueprint.design.model_dump()
    design["palette"] = _nearest_palette(blueprint.designSystem)
    design["typography"] = _FONT_KEYS[blueprint.designSystem.bodyFontFamily]
    design["radius"] = _nearest(
        blueprint.designSystem.radiusScale[1],
        {name: float(_RADII[name]["medium"]) for name in _RADIUS_ORDER},
    )
    intents = {intent.key: intent for intent in blueprint.screenIntents}
    screens: list[dict[str, Any]] = []
    for screen in blueprint.screens:
        payload = screen.model_dump()
        intent = intents.get(screen.key)
        if intent is not None and intent.layoutGroups:
            payload["layout"] = _lower_layout(intent)
        screens.append(payload)
    return AppBlueprintV1.model_validate(
        {
            "version": 1,
            "summary": blueprint.summary,
            "screens": screens,
            "collections": [collection.model_dump() for collection in blueprint.collections],
            "design": design,
            "designChanges": [change.model_dump() for change in blueprint.designChanges],
            "ragProfiles": blueprint.ragProfiles.model_dump(),
        }
    )


def _lower_layout(intent: V2ScreenIntent) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for group in intent.layoutGroups:
        items.append(
            {
                "kind": "group",
                "key": group.key,
                "layout": _V2_TO_V1_MODE[group.mode],
                "parentKey": group.parentKey,
                "order": group.order,
                "mainAxisAlignment": "start",
                "crossAxisAlignment": "stretch",
                "gap": _nearest(group.gap, _GAPS),
                "padding": _nearest(
                    max(
                        group.paddingTop,
                        group.paddingRight,
                        group.paddingBottom,
                        group.paddingLeft,
                    ),
                    _PADDINGS,
                ),
                "surface": intent.canvas,
                "width": _width_token(intent.maxContentWidth),
            }
        )
    for placement in intent.placements:
        items.append(
            {
                "kind": "component",
                "key": f"place_{placement.componentKey}",
                "componentKey": placement.componentKey,
                "parentKey": placement.parentKey,
                "order": placement.order,
                "width": "content" if placement.widthMode == "content" else "stretch",
            }
        )
    return items


def _screen_intent(screen: Any, *, project_type: str = "app") -> V2ScreenIntent:
    layout = getattr(screen, "layout", [])
    groups = [item for item in layout if isinstance(item, BlueprintLayoutGroup)]
    placements = [item for item in layout if isinstance(item, BlueprintLayoutComponent)]
    layout_groups = [
        V2LayoutGroup(
            key=group.key,
            mode=_V1_TO_V2_MODE[group.layout],
            parentKey=group.parentKey,
            order=group.order,
            gap=_GAPS.get(group.gap, 16),
            paddingTop=_PADDINGS.get(group.padding, 16),
            paddingRight=_PADDINGS.get(group.padding, 16),
            paddingBottom=_PADDINGS.get(group.padding, 16),
            paddingLeft=_PADDINGS.get(group.padding, 16),
        )
        for group in groups
    ]
    if not layout_groups:
        layout_groups = [
            V2LayoutGroup(
                key="root",
                mode="container",
                order=0,
                gap=16,
                paddingTop=16,
                paddingRight=16,
                paddingBottom=16,
                paddingLeft=16,
            )
        ]
        root = "root"
    else:
        root = next(
            (group.key for group in layout_groups if group.parentKey is None),
            layout_groups[0].key,
        )
    component_placements = [
        V2Placement(
            componentKey=placement.componentKey,
            parentKey=placement.parentKey or root,
            order=placement.order,
            alignment="center" if placement.parentKey is None else "stretch",
            widthMode="content" if placement.width == "content" else "stretch",
        )
        for placement in placements
    ]
    if not component_placements:
        component_placements = [
            V2Placement(
                componentKey=component.key,
                parentKey=root,
                order=index,
                alignment="stretch",
            )
            for index, component in enumerate(screen.components)
        ]
    repeated_rows: list[dict[str, Any]] = []
    text_bindings: list[dict[str, Any]] = []
    for component in screen.components:
        if isinstance(component, ListComponent):
            repeated_rows.append(
                {
                    "key": f"row_{component.key}",
                    "collectionKey": component.collectionKey,
                    "primaryFieldKey": component.displayFieldKeys[0],
                    "secondaryFieldKey": (
                        component.displayFieldKeys[1]
                        if len(component.displayFieldKeys) > 1
                        else None
                    ),
                    "accessoryIcon": (
                        "chevron-right"
                        if any(item.onSelectScreenKey for item in component.items)
                        else None
                    ),
                    "onSelectScreenKey": next(
                        (
                            item.onSelectScreenKey
                            for item in component.items
                            if item.onSelectScreenKey
                        ),
                        None,
                    ),
                }
            )
        collection_key = next(
            (parameter.collectionKey for parameter in screen.routeParameters),
            None,
        )
        if (
            isinstance(component, (InputComponent, DropdownComponent))
            and component.recordFieldKey
            and collection_key
        ):
            text_bindings.append(
                {
                    "componentKey": component.key,
                    "collectionKey": collection_key,
                    "fieldKey": component.recordFieldKey,
                }
            )
    if collection_key:
        for record_field in getattr(screen, "recordFields", []):
            text_bindings.append(
                {
                    "componentKey": record_field.key,
                    "collectionKey": collection_key,
                    "fieldKey": record_field.fieldKey,
                }
            )
    viewport_fill = project_type != "website"
    buttons = [
        component for component in screen.components if isinstance(component, ButtonComponent)
    ]
    return V2ScreenIntent.model_validate(
        {
            "key": screen.key,
            "horizontalStrategy": "center" if _is_centered(screen) else "start",
            "verticalStrategy": "start",
            "canvas": groups[0].surface if groups else "plain",
            "safeArea": 16,
            "scrollIntent": "vertical",
            "maxContentWidth": 1_200,
            "viewportFill": viewport_fill,
            "rootHeight": viewport_fill,
            "bottomAnchorNodeId": buttons[-1].key if viewport_fill and buttons else None,
            "layoutGroups": [group.model_dump() for group in layout_groups],
            "placements": [placement.model_dump() for placement in component_placements],
            "repeatedRows": repeated_rows,
            "textBindings": text_bindings,
        }
    )


def _is_centered(screen: Any) -> bool:
    return any(
        isinstance(item, BlueprintLayoutGroup)
        and item.mainAxisAlignment in {"center", "space-around", "space-between"}
        for item in getattr(screen, "layout", [])
    )


def _semantic_color_set(palette: SemanticPalette) -> SemanticColorSet:
    """Map the Phase 2 semantic palette onto the richer V2 design-token set."""
    return SemanticColorSet(
        primary=palette.primary,
        accent=palette.accent,
        canvas=palette.background,
        surface=palette.surface,
        surfaceElevated=palette.surface,
        text=palette.text,
        textMuted=palette.mutedText,
        border=palette.border,
        success="#087f5b",
        warning="#b45309",
        danger="#c81e3a",
    )


def _nearest(value: float, values: dict[str, float]) -> str:
    return min(values, key=lambda name: abs(values[name] - value))


def _nearest_palette(design: V2DesignSystemIntent) -> str:
    def distance(name: str) -> float:
        colors, _ = _PALETTES[name]
        red, green, blue = _channel(design.lightPalette.primary)
        base_red, base_green, base_blue = _channel(colors["primary"])
        return math.dist((red, green, blue), (base_red, base_green, base_blue))

    return min(_PALETTE_ORDER, key=distance)


def _channel(color: str) -> tuple[int, int, int]:
    return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


def _width_token(width: int) -> str:
    if width >= 1_024:
        return "wide"
    if width >= 768:
        return "full"
    return "content"
