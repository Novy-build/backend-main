"""Strict contracts for observation and capability-independent design intent."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Confidence = Annotated[float, Field(ge=0, le=1)]
ShortText = Annotated[str, Field(min_length=1, max_length=200)]
LongText = Annotated[str, Field(min_length=1, max_length=2_000)]
Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Color = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
TypeScaleValue = Annotated[float, Field(ge=8, le=160)]
SpacingScaleValue = Annotated[float, Field(ge=0, le=256)]
RadiusScaleValue = Annotated[float, Field(ge=0, le=256)]


class DesignContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NormalizedBounds(DesignContractModel):
    """Evidence coordinates normalized to one source image on a 0..1000 scale."""

    x: int = Field(ge=0, le=1_000)
    y: int = Field(ge=0, le=1_000)
    width: int = Field(ge=1, le=1_000)
    height: int = Field(ge=1, le=1_000)

    @model_validator(mode="after")
    def fit_source(self) -> Self:
        if self.x + self.width > 1_000 or self.y + self.height > 1_000:
            raise ValueError("Normalized bounds must fit within the source image.")
        return self


class InferredViewport(DesignContractModel):
    width: int = Field(ge=1, le=16_384)
    height: int = Field(ge=1, le=16_384)
    viewportClass: Literal["mobile", "tablet", "desktop", "unknown"]
    confidence: Confidence


class DeviceChromeRegion(DesignContractModel):
    kind: Literal[
        "status-bar",
        "navigation-bar",
        "browser-chrome",
        "device-frame",
        "safe-area",
        "other",
    ]
    bounds: NormalizedBounds
    description: ShortText
    confidence: Confidence


class AnnotationRegion(DesignContractModel):
    kind: Literal["board-label", "callout", "arrow", "measurement", "note", "other"]
    bounds: NormalizedBounds
    text: Annotated[str, Field(max_length=500)] = ""
    confidence: Confidence


class ContentRegion(DesignContractModel):
    role: Literal[
        "header",
        "navigation",
        "hero",
        "content",
        "list",
        "form",
        "action",
        "footer",
        "media",
        "other",
    ]
    bounds: NormalizedBounds
    description: ShortText
    confidence: Confidence


class VisibleTextEvidence(DesignContractModel):
    text: Annotated[str, Field(min_length=1, max_length=500)]
    bounds: NormalizedBounds
    role: Literal["heading", "body", "label", "value", "button", "annotation", "unknown"]
    confidence: Confidence


class VisibleControlEvidence(DesignContractModel):
    kind: Literal[
        "button",
        "text-input",
        "textarea",
        "checkbox",
        "switch",
        "select",
        "list-row",
        "link",
        "icon-action",
        "unknown",
    ]
    bounds: NormalizedBounds
    label: Annotated[str, Field(max_length=200)] = ""
    state: Literal["default", "selected", "pressed", "disabled", "filled", "empty", "unknown"]
    confidence: Confidence


class RepeatedPatternEvidence(DesignContractModel):
    description: ShortText
    bounds: NormalizedBounds
    count: int = Field(ge=2, le=100)
    confidence: Confidence


class ReferenceFrame(DesignContractModel):
    key: Key
    label: ShortText
    sourceImageIndex: int = Field(ge=0, le=7)
    bounds: NormalizedBounds
    inferredViewport: InferredViewport
    screenRole: ShortText
    theme: Literal["light", "dark", "mixed", "unknown"]
    deviceChromeRegions: list[DeviceChromeRegion] = Field(max_length=12)
    annotationRegions: list[AnnotationRegion] = Field(max_length=20)
    contentRegions: list[ContentRegion] = Field(min_length=1, max_length=30)
    visibleText: list[VisibleTextEvidence] = Field(max_length=100)
    visibleControls: list[VisibleControlEvidence] = Field(max_length=60)
    repeatedPatterns: list[RepeatedPatternEvidence] = Field(max_length=20)


class BoardAnnotation(AnnotationRegion):
    sourceImageIndex: int = Field(ge=0, le=7)
    relatedFrameKeys: list[Key] = Field(max_length=20)


class GlobalVisualEvidence(DesignContractModel):
    styleKeywords: list[ShortText] = Field(max_length=12)
    dominantColors: list[Color] = Field(max_length=12)
    typographyEvidence: list[ShortText] = Field(max_length=12)
    spacingEvidence: list[ShortText] = Field(max_length=12)
    iconEvidence: list[ShortText] = Field(max_length=12)
    sharedPatterns: list[ShortText] = Field(max_length=20)


class AnalysisAmbiguity(DesignContractModel):
    topic: ShortText
    description: LongText
    affectedFrameKeys: list[Key] = Field(max_length=20)
    confidence: Confidence


class ReferenceAnalysisV1(DesignContractModel):
    """Observable evidence only; no Novy implementation or hidden reasoning fields."""

    version: Literal[1]
    referenceSummary: LongText
    boardType: Literal[
        "single-frame", "multi-screen", "multi-breakpoint", "mixed", "unknown"
    ]
    frames: list[ReferenceFrame] = Field(min_length=1, max_length=40)
    annotations: list[BoardAnnotation] = Field(max_length=40)
    globalVisualEvidence: GlobalVisualEvidence
    confidence: Confidence
    ambiguities: list[AnalysisAmbiguity] = Field(max_length=30)

    @model_validator(mode="after")
    def validate_frame_references(self) -> Self:
        frame_keys = [frame.key for frame in self.frames]
        if len(frame_keys) != len(set(frame_keys)):
            raise ValueError("Reference frame keys must be unique.")
        known = set(frame_keys)
        for annotation in self.annotations:
            if not set(annotation.relatedFrameKeys).issubset(known):
                raise ValueError("Board annotations must reference declared frames.")
        for ambiguity in self.ambiguities:
            if not set(ambiguity.affectedFrameKeys).issubset(known):
                raise ValueError("Ambiguities must reference declared frames.")
        if self.boardType == "single-frame" and len(self.frames) != 1:
            raise ValueError("A single-frame analysis must contain exactly one frame.")
        if self.boardType in {"multi-screen", "multi-breakpoint"} and len(self.frames) < 2:
            raise ValueError("A multi-frame board must contain at least two frames.")
        return self


class DesignResponsiveRule(DesignContractModel):
    viewportClass: Literal["mobile", "tablet", "desktop", "all"]
    behavior: LongText
    priority: Literal["required", "preferred"] = "required"


class RegionProportions(DesignContractModel):
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)


class RegionAlignment(DesignContractModel):
    mainAxis: Literal["start", "center", "end", "space-between", "space-around", "stretch"]
    crossAxis: Literal["start", "center", "end", "stretch"]
    text: Literal["start", "center", "end"] = "start"


class RegionSpacing(DesignContractModel):
    block: float = Field(ge=0, le=256)
    inline: float = Field(ge=0, le=256)
    gap: float = Field(ge=0, le=256)


class RegionVisualTreatment(DesignContractModel):
    surface: Literal["plain", "subtle", "outlined", "elevated", "transparent"]
    emphasis: Literal["low", "medium", "high"]
    border: Literal["none", "subtle", "strong"]
    elevation: Literal["none", "low", "medium", "high"]
    radius: Literal["none", "small", "medium", "large", "pill"]


class InteractionIntent(DesignContractModel):
    kind: Literal["none", "navigate", "submit", "select", "edit", "delete", "toggle", "reveal"]
    outcome: Annotated[str, Field(max_length=500)] = ""


class DesignRegion(DesignContractModel):
    key: Key
    role: ShortText
    layoutMode: Literal["stack", "row", "grid", "overlay", "freeform"]
    bounds: NormalizedBounds | None
    proportions: RegionProportions | None
    contentSizing: Literal["intrinsic", "fixed", "minmax", "viewport"]
    alignment: RegionAlignment
    spacing: RegionSpacing
    children: list[DesignRegion] = Field(max_length=30)
    visualTreatment: RegionVisualTreatment
    interactionIntent: InteractionIntent
    responsiveRules: list[DesignResponsiveRule] = Field(max_length=12)

    @model_validator(mode="after")
    def require_size_evidence(self) -> Self:
        if self.bounds is None and self.proportions is None:
            raise ValueError("A design region requires bounds or proportions.")
        return self


class DesignScreen(DesignContractModel):
    key: Key
    name: ShortText
    purpose: LongText
    routeIntent: ShortText
    referenceFrameKeys: list[Key] = Field(max_length=20)
    states: list[ShortText] = Field(min_length=1, max_length=20)
    regions: list[DesignRegion] = Field(min_length=1, max_length=30)
    primaryAction: ShortText | None
    scrollIntent: Literal["fixed", "vertical", "horizontal", "none", "unknown"]
    alignmentStrategy: ShortText
    responsiveRules: list[DesignResponsiveRule] = Field(max_length=20)


class DesignDataField(DesignContractModel):
    key: Key
    meaning: ShortText
    valueType: Literal["text", "number", "boolean", "date", "media", "unknown"]
    required: bool


class DesignDataEntity(DesignContractModel):
    key: Key
    name: ShortText
    purpose: LongText
    fields: list[DesignDataField] = Field(max_length=30)


class DesignNavigation(DesignContractModel):
    sourceScreenKey: Key
    targetScreenKey: Key
    trigger: ShortText
    intent: LongText


class SemanticPalette(DesignContractModel):
    background: Color
    surface: Color
    text: Color
    mutedText: Color
    primary: Color
    accent: Color
    border: Color


class TypographyIntent(DesignContractModel):
    family: Literal["inter", "jetbrains-mono", "system-sans", "system-serif"]
    requestedFamily: ShortText | None
    requiresExactFamily: bool
    size: float = Field(ge=8, le=160)
    lineHeight: float = Field(ge=0.8, le=3)
    weight: int = Field(ge=100, le=900, multiple_of=100)
    letterSpacing: float = Field(ge=-0.2, le=1)
    alignment: Literal["start", "center", "end"]


class VisualSystemIntent(DesignContractModel):
    lightPalette: SemanticPalette
    darkPalette: SemanticPalette
    defaultTheme: Literal["light", "dark", "system"]
    bodyTypography: TypographyIntent
    headingTypography: TypographyIntent
    typeScale: list[TypeScaleValue] = Field(min_length=3, max_length=12)
    spacingScale: list[SpacingScaleValue] = Field(min_length=3, max_length=12)
    radiusScale: list[RadiusScaleValue] = Field(min_length=2, max_length=8)
    borderStrategy: ShortText
    elevationStrategy: ShortText
    iconStyle: ShortText
    density: Literal["compact", "comfortable", "spacious"]

    @model_validator(mode="after")
    def validate_scales(self) -> Self:
        for name, values in (
            ("typeScale", self.typeScale),
            ("spacingScale", self.spacingScale),
            ("radiusScale", self.radiusScale),
        ):
            if values != sorted(set(values)):
                raise ValueError(f"{name} values must be unique and ascending.")
        return self


class ResponsiveStrategy(DesignContractModel):
    approach: Literal["mobile-first", "desktop-first", "adaptive", "reference-specific"]
    preserveAcrossViewports: list[ShortText] = Field(max_length=20)
    adaptAcrossViewports: list[ShortText] = Field(max_length=20)
    rules: list[DesignResponsiveRule] = Field(max_length=30)


class DesignIntentV1(DesignContractModel):
    """Independent design strategy without implementation-contract fields."""

    version: Literal[1]
    summary: LongText
    projectArchetype: Literal[
        "productivity",
        "commerce",
        "content",
        "dashboard",
        "marketing",
        "community",
        "utility",
        "other",
        "unknown",
    ]
    audience: LongText
    primaryGoal: LongText
    screens: list[DesignScreen] = Field(min_length=1, max_length=40)
    dataEntities: list[DesignDataEntity] = Field(max_length=30)
    navigation: list[DesignNavigation] = Field(max_length=80)
    visualSystem: VisualSystemIntent
    responsiveStrategy: ResponsiveStrategy
    assumptions: list[LongText] = Field(max_length=30)
    openQuestions: list[LongText] = Field(max_length=30)

    @model_validator(mode="after")
    def validate_internal_references(self) -> Self:
        screen_keys = [screen.key for screen in self.screens]
        if len(screen_keys) != len(set(screen_keys)):
            raise ValueError("Design screen keys must be unique.")
        known = set(screen_keys)
        for edge in self.navigation:
            if edge.sourceScreenKey not in known or edge.targetScreenKey not in known:
                raise ValueError("Design navigation must reference declared screens.")
        entity_keys = [entity.key for entity in self.dataEntities]
        if len(entity_keys) != len(set(entity_keys)):
            raise ValueError("Design data entity keys must be unique.")
        for screen in self.screens:
            region_keys = _validate_region_tree(screen.regions)
            if len(region_keys) != len(set(region_keys)):
                raise ValueError("Design region keys must be unique within a screen.")
            if len(region_keys) > 100:
                raise ValueError("A design screen must not exceed 100 regions.")
        return self


def _validate_region_tree(regions: list[DesignRegion], *, depth: int = 1) -> list[str]:
    if regions and depth > 5:
        raise ValueError("Design regions must not exceed five nesting levels.")
    keys = [region.key for region in regions]
    if len(keys) != len(set(keys)):
        raise ValueError("Sibling design region keys must be unique.")
    for region in regions:
        keys.extend(_validate_region_tree(region.children, depth=depth + 1))
    return keys
