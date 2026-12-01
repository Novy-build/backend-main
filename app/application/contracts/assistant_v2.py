"""Strict V2 assistant blueprint contract with bounded expressive design intent.

V2 reuses the V1 component, workflow, collection, and design vocabulary so an
existing pending V1 proposal stays readable and acceptable. V2 adds only
validated, capability-independent intent fields. The Project v14 compiler lowers
the subset it can represent faithfully; the remaining fields are explicit Phase 5
contract work, never silently reinterpreted geometry.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.application.contracts.assistant import (
    AppBlueprintV1,
    BlueprintCollection,
    BlueprintDesign,
    BlueprintDesignChange,
    BlueprintRagProfiles,
    BlueprintScreen,
    Key,
    ShortText,
)

Color = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
Dimension = Annotated[float, Field(ge=0, le=4_096)]
ScaleValue = Annotated[float, Field(ge=0, le=256)]
DatePattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class V2Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SemanticColorSet(V2Model):
    primary: Color
    accent: Color
    canvas: Color
    surface: Color
    surfaceElevated: Color
    text: Color
    textMuted: Color
    border: Color
    success: Color
    warning: Color
    danger: Color


class V2DesignSystemIntent(V2Model):
    defaultTheme: Literal["light", "dark", "system"]
    lightPalette: SemanticColorSet
    darkPalette: SemanticColorSet
    bodyFontFamily: Literal["inter", "jetbrains-mono", "system-sans", "system-serif"]
    headingFontFamily: Literal["inter", "jetbrains-mono", "system-sans", "system-serif"]
    typeScale: list[ScaleValue] = Field(min_length=3, max_length=12)
    spacingScale: list[ScaleValue] = Field(min_length=3, max_length=12)
    radiusScale: list[ScaleValue] = Field(min_length=2, max_length=8)
    rationale: ShortText

    @model_validator(mode="after")
    def validate_scales(self) -> Self:
        for name, values in (
            ("typeScale", self.typeScale),
            ("spacingScale", self.spacingScale),
            ("radiusScale", self.radiusScale),
        ):
            if values != sorted(set(values)):
                raise ValueError(f"{name} values must be unique and ascending.")
        if self.typeScale[0] < 8 or self.typeScale[-1] > 160:
            raise ValueError("The type scale must stay between 8 and 160.")
        return self


class ViewportReference(V2Model):
    width: int = Field(ge=1, le=16_384)
    height: int = Field(ge=1, le=16_384)
    viewportClass: Literal["mobile", "tablet", "desktop", "unknown"]


class V2BreakpointRule(V2Model):
    viewportClass: Literal["mobile", "tablet", "desktop", "all"]
    gap: ScaleValue | None = None
    padding: ScaleValue | None = None
    alignment: Literal["start", "center", "end"] | None = None
    width: Dimension | None = None
    height: Dimension | None = None
    hidden: bool | None = None
    order: int | None = Field(default=None, ge=0, le=200)


class V2LayoutGroup(V2Model):
    key: Key
    mode: Literal["stack", "row", "container"]
    parentKey: Key | None = None
    order: int = Field(ge=0, le=200)
    gap: ScaleValue = Field(ge=0, le=64)
    paddingTop: ScaleValue = Field(ge=0, le=128)
    paddingRight: ScaleValue = Field(ge=0, le=128)
    paddingBottom: ScaleValue = Field(ge=0, le=128)
    paddingLeft: ScaleValue = Field(ge=0, le=128)
    minWidth: Dimension | None = None
    maxWidth: Dimension | None = None
    heightMode: Literal["intrinsic", "fixed", "minmax", "viewport"] = "intrinsic"
    height: Dimension | None = None
    breakpointRules: list[V2BreakpointRule] = Field(default_factory=list, max_length=12)


class V2Placement(V2Model):
    componentKey: Key
    parentKey: Key | None = None
    order: int = Field(ge=0, le=200)
    alignment: Literal["start", "center", "end", "stretch"]
    widthMode: Literal["content", "stretch", "percentage", "minmax"] = "stretch"
    width: Dimension | None = None
    height: Dimension | None = None
    breakpointRules: list[V2BreakpointRule] = Field(default_factory=list, max_length=12)


class V2RepeatedRow(V2Model):
    key: Key
    collectionKey: Key
    primaryFieldKey: Key
    secondaryFieldKey: Key | None = None
    accessoryIcon: (
        Literal[
            "arrow-left",
            "arrow-right",
            "chevron-right",
            "check",
            "plus",
            "save",
            "search",
            "trash",
        ]
        | None
    ) = None
    onSelectScreenKey: Key | None = None
    density: Literal["compact", "comfortable", "spacious"] = "comfortable"


class V2TextBinding(V2Model):
    componentKey: Key
    collectionKey: Key
    fieldKey: Key


class V2ScreenIntent(V2Model):
    key: Key
    horizontalStrategy: Literal["start", "center", "end", "space-between"]
    verticalStrategy: Literal["start", "center", "end"]
    canvas: Literal["plain", "subtle", "outlined", "elevated"]
    safeArea: ScaleValue = Field(ge=0, le=64)
    scrollIntent: Literal["fixed", "vertical", "horizontal", "none"]
    maxContentWidth: int = Field(ge=320, le=1_920)
    referenceViewport: ViewportReference | None = None
    desktopBehavior: Literal["compact", "preserve", "expand"] = "preserve"
    viewportFill: bool = False
    rootHeight: bool = False
    bottomAnchorNodeId: Key | None = None
    layoutGroups: list[V2LayoutGroup] = Field(default_factory=list, max_length=40)
    placements: list[V2Placement] = Field(default_factory=list, max_length=100)
    repeatedRows: list[V2RepeatedRow] = Field(default_factory=list, max_length=20)
    textBindings: list[V2TextBinding] = Field(default_factory=list, max_length=40)


SeedValue = Annotated[str, Field(max_length=2_000)] | int | float | bool | None


class V2SeedRecord(V2Model):
    values: dict[Key, SeedValue] = Field(min_length=1, max_length=50)


class AppBlueprintV2(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version: Literal[2]
    summary: ShortText
    screens: list[BlueprintScreen] = Field(min_length=1, max_length=20)
    collections: list[BlueprintCollection] = Field(default_factory=list, max_length=20)
    design: BlueprintDesign = Field(default_factory=BlueprintDesign)
    designChanges: list[BlueprintDesignChange] = Field(default_factory=list, max_length=25)
    ragProfiles: BlueprintRagProfiles = Field(default_factory=BlueprintRagProfiles)
    designSystem: V2DesignSystemIntent
    screenIntents: list[V2ScreenIntent] = Field(min_length=1, max_length=20)
    seedRecords: dict[Key, list[V2SeedRecord]] = Field(default_factory=dict)
    rationale: ShortText

    @model_validator(mode="after")
    def validate_v2_references_and_limits(self) -> Self:
        v1 = AppBlueprintV1.model_validate(
            {
                "version": 1,
                "summary": self.summary,
                "screens": [screen.model_dump() for screen in self.screens],
                "collections": [collection.model_dump() for collection in self.collections],
                "design": self.design.model_dump(),
                "designChanges": [change.model_dump() for change in self.designChanges],
                "ragProfiles": self.ragProfiles.model_dump(),
            }
        )
        del v1
        screen_keys = [screen.key for screen in self.screens]
        if [intent.key for intent in self.screenIntents] != screen_keys:
            raise ValueError("V2 screen intents must match blueprint screens in order.")
        collection_fields = {
            collection.key: {field.key: field for field in collection.fields}
            for collection in self.collections
        }
        total_records = 0
        for collection_key, records in self.seedRecords.items():
            if collection_key not in collection_fields:
                raise ValueError(f"Seed records reference unknown collection {collection_key!r}.")
            if len(records) > 50:
                raise ValueError("Seed records are limited to 50 per collection.")
            total_records += len(records)
            fields = collection_fields[collection_key]
            for record in records:
                for field_key, value in record.values.items():
                    if field_key not in fields:
                        raise ValueError(
                            f"Seed record uses unknown field {field_key!r} in {collection_key!r}."
                        )
                    field = fields[field_key]
                    if value is None:
                        if field.required:
                            raise ValueError("A required seed field cannot be null.")
                        continue
                    if field.type == "text" and not isinstance(value, str):
                        raise ValueError("A text seed field requires a string value.")
                    if field.type == "number" and (
                        isinstance(value, bool) or not isinstance(value, (int, float))
                    ):
                        raise ValueError("A number seed field requires a numeric value.")
                    if field.type == "boolean" and not isinstance(value, bool):
                        raise ValueError("A boolean seed field requires a boolean value.")
                    if field.type == "date" and (
                        not isinstance(value, str) or not DatePattern.fullmatch(value)
                    ):
                        raise ValueError("A date seed field requires an ISO YYYY-MM-DD value.")
                missing_required = [
                    key
                    for key, field in fields.items()
                    if field.required and key not in record.values
                ]
                if missing_required:
                    raise ValueError(
                        f"Seed record omits required field {missing_required[0]!r}."
                    )
        if total_records > 200:
            raise ValueError("Seed records are limited to 200 per proposal.")
        for screen, intent in zip(self.screens, self.screenIntents, strict=True):
            component_keys = {component.key for component in screen.components}
            group_keys = [group.key for group in intent.layoutGroups]
            if len(group_keys) != len(set(group_keys)):
                raise ValueError("V2 layout group keys must be unique.")
            groups = set(group_keys)
            if intent.bottomAnchorNodeId is not None and intent.bottomAnchorNodeId not in {
                component.key for component in screen.components
            }:
                raise ValueError("A bottom anchor must reference a component on the same screen.")
            if any(
                rule.viewportClass != "all"
                for group in intent.layoutGroups
                for rule in group.breakpointRules
            ) or any(
                rule.viewportClass != "all"
                for placement in intent.placements
                for rule in placement.breakpointRules
            ):
                raise ValueError(
                    "Breakpoint layout changes require a Phase 5 project contract."
                )
            for group in intent.layoutGroups:
                if group.parentKey is not None and group.parentKey not in groups:
                    raise ValueError("A V2 layout group references an unknown parent.")
                if group.parentKey == group.key:
                    raise ValueError("A V2 layout group cannot parent itself.")
                self._check_group_depth(
                group,
                {item.key: item.parentKey for item in intent.layoutGroups},
            )
                self._check_dimensions(group.minWidth, group.maxWidth)
                if group.heightMode == "fixed" and group.height is None:
                    raise ValueError("A fixed-height group requires a height.")
            placement_keys = [placement.componentKey for placement in intent.placements]
            if len(placement_keys) != len(set(placement_keys)):
                raise ValueError("V2 placements must be unique per component.")
            if set(placement_keys) != component_keys:
                raise ValueError("V2 placements must cover every component exactly once.")
            for placement in intent.placements:
                if placement.parentKey is not None and placement.parentKey not in groups:
                    raise ValueError("A V2 placement references an unknown layout group.")
                if placement.widthMode in {"percentage", "minmax"} and placement.width is None:
                    raise ValueError("Percentage and minmax placements require a width.")
            for row in intent.repeatedRows:
                fields = collection_fields.get(row.collectionKey, {})
                if row.primaryFieldKey not in fields:
                    raise ValueError("A repeated row references an unknown collection field.")
                if row.secondaryFieldKey is not None and row.secondaryFieldKey not in fields:
                    raise ValueError("A repeated row references an unknown secondary field.")
            for binding in intent.textBindings:
                fields = collection_fields.get(binding.collectionKey, {})
                if binding.fieldKey not in fields:
                    raise ValueError("A text binding references an unknown collection field.")
                record_field_keys = {field.key for field in screen.recordFields}
                if (
                    binding.componentKey not in component_keys
                    and binding.componentKey not in record_field_keys
                ):
                    raise ValueError(
                        "A text binding references an unknown component or record field."
                    )
        return self

    @staticmethod
    def _check_dimensions(minimum: float | None, maximum: float | None) -> None:
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError("A minimum dimension cannot exceed its maximum.")

    @staticmethod
    def _check_group_depth(group: V2LayoutGroup, parents: dict[str, Key | None]) -> None:
        seen = {group.key}
        current = group.parentKey
        depth = 0
        while current is not None:
            if current in seen:
                raise ValueError("V2 layout groups contain a parent cycle.")
            seen.add(current)
            depth += 1
            if depth > 5:
                raise ValueError("V2 layout groups must not exceed five levels.")
            current = parents.get(current)
