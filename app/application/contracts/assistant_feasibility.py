"""Versioned active-capability and design-feasibility contracts."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

ShortText = Annotated[str, Field(min_length=1, max_length=300)]
LongText = Annotated[str, Field(min_length=1, max_length=2_000)]
Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,79}$")]
PropertyName = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,99}$")]
Score = Annotated[int, Field(ge=0, le=100)]


class FeasibilityContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CapabilityEntry(FeasibilityContractModel):
    id: Key
    properties: list[PropertyName] = Field(max_length=100)


class LayoutCapabilityCatalog(FeasibilityContractModel):
    primitives: list[Literal["column", "row", "container"]]
    widthModes: list[Literal["content", "wide", "full", "stretch"]]
    gapModes: list[Literal["none", "compact", "comfortable", "spacious"]]
    maxGroupDepth: int = Field(ge=1, le=10)
    grid: bool
    overlay: bool
    freeform: bool
    viewportAnchoring: bool
    breakpointLayoutChanges: bool


class StylingCapabilityCatalog(FeasibilityContractModel):
    presetPalettes: list[Key] = Field(max_length=20)
    presetTypography: list[Key] = Field(max_length=20)
    fieldStyles: list[Key] = Field(max_length=20)
    semanticLightDarkTokens: bool
    arbitraryCss: bool
    customFontLoading: bool
    explicitDefaultTheme: bool


class ResponsiveCapabilityCatalog(FeasibilityContractModel):
    viewportClasses: list[Literal["mobile", "tablet", "desktop"]]
    deterministicGeometry: bool
    visibilityOverrides: bool
    appearanceOverrides: bool
    typographyOverrides: bool
    layoutModeChanges: bool
    intrinsicHeight: bool


class DataCapabilityCatalog(FeasibilityContractModel):
    fieldTypes: list[Literal["text", "number", "boolean", "date"]]
    collectionBindings: bool
    routeRecordBindings: bool
    boundedSeedRecords: bool


class UnsupportedCapability(FeasibilityContractModel):
    id: Key
    category: Literal["layout", "component", "interaction", "visual", "responsive", "data"]
    severity: Literal["minor", "moderate", "major", "critical"]
    reason: LongText
    safeAlternative: LongText


class CapabilityCatalogV1(FeasibilityContractModel):
    version: Literal[1]
    projectSchemaVersion: Literal[14]
    manifestVersion: Literal[2]
    layoutVersion: Literal[2]
    assistantBlueprintVersion: Literal[1, 2]
    supportedProjectTypes: list[Literal["app", "website"]]
    assistantComponents: list[CapabilityEntry] = Field(max_length=100)
    runtimeComponents: list[CapabilityEntry] = Field(max_length=100)
    layout: LayoutCapabilityCatalog
    styling: StylingCapabilityCatalog
    responsive: ResponsiveCapabilityCatalog
    data: DataCapabilityCatalog
    assistantWorkflowActions: list[CapabilityEntry] = Field(max_length=100)
    runtimeActions: list[CapabilityEntry] = Field(max_length=100)
    runtimeOnlyActions: list[Key] = Field(max_length=100)
    unsupported: list[UnsupportedCapability] = Field(max_length=100)


class FeasibilityMapping(FeasibilityContractModel):
    requirementId: Key
    category: Literal[
        "project", "layout", "component", "interaction", "visual", "responsive", "data"
    ]
    sourcePath: Annotated[str, Field(min_length=1, max_length=500)]
    requirement: LongText
    classification: Literal["direct", "composable", "approximation", "unsupported"]
    severity: Literal["none", "minor", "moderate", "major", "critical"]
    impact: LongText
    catalogCapability: Key | None
    blocking: bool
    safeAlternative: LongText | None


class FeasibilityIssue(FeasibilityContractModel):
    requirementId: Key
    severity: Literal["major", "critical"]
    message: LongText
    safeAlternative: LongText


class FeasibilityReportV1(FeasibilityContractModel):
    version: Literal[1]
    status: Literal["feasible", "approximate", "blocked"]
    summary: LongText
    predictedFidelity: Score
    mappings: list[FeasibilityMapping] = Field(min_length=1, max_length=5_000)
    blockingIssues: list[FeasibilityIssue] = Field(max_length=100)
    approximationCount: int = Field(ge=0, le=5_000)
    unsupportedCount: int = Field(ge=0, le=5_000)
    recommendedSafeAlternative: LongText | None

    @model_validator(mode="after")
    def validate_aggregates(self) -> Self:
        approximations = sum(
            mapping.classification in {"composable", "approximation"}
            for mapping in self.mappings
        )
        unsupported = sum(
            mapping.classification == "unsupported" for mapping in self.mappings
        )
        if self.approximationCount != approximations:
            raise ValueError("The approximation count must match feasibility mappings.")
        if self.unsupportedCount != unsupported:
            raise ValueError("The unsupported count must match feasibility mappings.")
        blocked = any(mapping.blocking for mapping in self.mappings)
        if bool(self.blockingIssues) != blocked:
            raise ValueError("Blocking issues must match blocking feasibility mappings.")
        expected_status = (
            "blocked"
            if blocked
            else "approximate"
            if approximations or unsupported
            else "feasible"
        )
        if self.status != expected_status:
            raise ValueError("The feasibility status does not match its mappings.")
        return self
