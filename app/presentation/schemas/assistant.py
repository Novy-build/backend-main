"""HTTP contracts for local builder-assistant operations."""

from __future__ import annotations

from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.application.contracts.assistant import AppBlueprintV1, AssistantConversationTurn
from app.application.contracts.assistant_orchestration import (
    AssistantQualityMode,
    AssistantStageId,
    AssistantStageStatus,
)
from app.application.contracts.assistant_v2 import AppBlueprintV2
from app.application.contracts.assistant_visual import (
    VisualCategory,
    VisualQualityStatus,
    VisualReviewStatus,
)

AssistantBlueprint = AppBlueprintV1 | AppBlueprintV2


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


AssistantProviderId = Literal["opencode", "ollama", "openrouter"]


class AssistantImageRequest(StrictModel):
    name: str = Field(min_length=1, max_length=120, pattern=r"^[^/\\\x00]+$")
    mimeType: Literal["image/png", "image/jpeg", "image/gif", "image/webp"]
    contentBase64: str = Field(min_length=4, max_length=4_194_304)


class AssistantReferenceRequest(AssistantImageRequest):
    role: Literal[
        "design-reference",
        "mobile-reference",
        "tablet-reference",
        "desktop-reference",
    ] = "design-reference"
    order: int = Field(ge=0, le=7)


class AssistantViewComponent(StrictModel):
    key: str = Field(min_length=1, max_length=200)
    type: str = Field(min_length=1, max_length=80)
    label: str = Field(max_length=120)
    x: float
    y: float
    w: float
    h: float
    centeredHorizontally: bool
    centeredVertically: bool


class AssistantViewContext(StrictModel):
    screenId: str = Field(min_length=1, max_length=200)
    screenName: str = Field(max_length=200)
    screenPath: str = Field(max_length=200)
    components: list[AssistantViewComponent] = Field(default_factory=list, max_length=40)
    selectedComponentKey: str | None = Field(default=None, max_length=200)


class GenerateAssistantProposalRequest(StrictModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "example": {
                "prompt": "Build a task manager",
                "qualityMode": "standard",
                "providerId": "opencode",
                "modelId": "gpt-6.1-terra",
                "references": [],
            }
        },
    )

    prompt: str = Field(default="", max_length=20_000)
    conversation: list[AssistantConversationTurn] = Field(default_factory=list, max_length=12)
    draftBlueprint: AssistantBlueprint | None = None
    providerId: AssistantProviderId | None = None
    modelId: str | None = Field(default=None, min_length=1, max_length=80)
    images: list[AssistantImageRequest] = Field(default_factory=list, max_length=1)
    references: list[AssistantReferenceRequest] = Field(default_factory=list, max_length=8)
    view: AssistantViewContext | None = None
    qualityMode: AssistantQualityMode = "standard"

    @model_validator(mode="after")
    def validate_input(self) -> GenerateAssistantProposalRequest:
        _validate_prompt_or_references(self.prompt, self.images, self.references)
        return self


class AssistantHelpRequest(StrictModel):
    prompt: str = Field(default="", max_length=20_000)
    conversation: list[AssistantConversationTurn] = Field(default_factory=list, max_length=12)
    providerId: AssistantProviderId | None = None
    modelId: str | None = Field(default=None, min_length=1, max_length=80)
    images: list[AssistantImageRequest] = Field(default_factory=list, max_length=1)
    references: list[AssistantReferenceRequest] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def validate_input(self) -> AssistantHelpRequest:
        _validate_prompt_or_references(self.prompt, self.images, self.references)
        return self


def _validate_prompt_or_references(
    prompt: str,
    images: list[AssistantImageRequest],
    references: list[AssistantReferenceRequest],
) -> None:
    if images and references:
        raise ValueError("Use references or legacy images, not both.")
    if not prompt.strip() and not images and not references:
        raise ValueError("Provide prompt text or at least one design reference.")
    orders = [reference.order for reference in references]
    if len(orders) != len(set(orders)):
        raise ValueError("Reference order values must be unique.")


class AssistantRenderCaptureRequest(AssistantImageRequest):
    screenKey: str = Field(min_length=1, max_length=200)
    viewport: Literal["mobile", "tablet", "desktop"]
    role: Literal["render-capture"] = "render-capture"
    order: int = Field(ge=0, le=31)


class AssistantVisualReviewRequest(StrictModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "example": {
                "baseRevision": 4,
                "qualityMode": "high-fidelity",
                "providerId": "opencode",
                "modelId": "gpt-6.1-terra",
                "references": [],
                "captures": [],
            }
        },
    )

    baseRevision: int = Field(ge=0)
    blueprint: AssistantBlueprint
    providerId: AssistantProviderId | None = None
    modelId: str | None = Field(default=None, min_length=1, max_length=80)
    qualityMode: AssistantQualityMode = "standard"
    references: list[AssistantReferenceRequest] = Field(default_factory=list, max_length=8)
    images: list[AssistantImageRequest] = Field(default_factory=list, max_length=1)
    captures: list[AssistantRenderCaptureRequest] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def validate_input(self) -> AssistantVisualReviewRequest:
        if self.images and self.references:
            raise ValueError("Use references or legacy images, not both.")
        if not (self.references or self.images):
            raise ValueError("Visual review requires the original design references.")
        if not self.captures:
            raise ValueError("Visual review requires render captures.")
        return self


class AcceptAssistantProposalRequest(StrictModel):
    baseRevision: int = Field(ge=0)
    blueprint: AssistantBlueprint


class AssistantPreviewRagProfile(BaseModel):
    id: str
    capability: str
    location: str
    costWarning: bool
    usageNote: str


class AssistantPreview(BaseModel):
    schemaVersion: int
    designSystem: dict[str, Any]
    screens: list[dict[str, Any]]
    collections: list[dict[str, Any]]
    ragProfiles: list[AssistantPreviewRagProfile] = Field(default_factory=list)
    seedRecords: dict[str, list[dict[str, Any]]] | None = None


class AssistantStageTraceResponse(BaseModel):
    id: AssistantStageId
    status: AssistantStageStatus
    attempts: int
    repaired: bool


class AssistantVisualCaptureRequestResponse(BaseModel):
    screenKey: str
    viewport: Literal["mobile", "tablet", "desktop"]


class AssistantVisualCategoryScoreResponse(BaseModel):
    category: VisualCategory
    score: int
    note: str


class AssistantVisualReviewResponseMetadata(BaseModel):
    required: bool
    status: VisualReviewStatus
    qualityStatus: VisualQualityStatus
    captureRequests: list[AssistantVisualCaptureRequestResponse] = Field(default_factory=list)
    score: int | None = None
    categoryScores: list[AssistantVisualCategoryScoreResponse] = Field(default_factory=list)
    approximations: list[str] = Field(default_factory=list)
    summary: str = ""


class AssistantQualityResponse(BaseModel):
    passed: bool
    label: str
    overallScore: int
    categoryScores: dict[str, int]
    issueCounts: dict[str, int]


class AssistantVerificationStageResponse(BaseModel):
    id: Literal["contract", "responsive", "navigation", "workflows"]
    label: str
    passed: bool


class AssistantViewportResultResponse(BaseModel):
    id: Literal["mobile", "tablet", "desktop"]
    width: int
    height: int
    passed: bool


class AssistantVerificationIssueResponse(BaseModel):
    code: str
    message: str
    stage: Literal["contract", "responsive", "navigation", "workflows"]
    viewport: Literal["mobile", "tablet", "desktop"] | None = None
    screenId: str | None = None
    componentId: str | None = None


class AssistantVerificationResponse(BaseModel):
    passed: bool
    repairAttempts: int
    stages: list[AssistantVerificationStageResponse]
    viewports: list[AssistantViewportResultResponse]
    issues: list[AssistantVerificationIssueResponse]


class AssistantFeasibilityNoticeResponse(BaseModel):
    requirement: str
    impact: str
    severity: Literal["minor", "moderate", "major", "critical"]
    safeAlternative: str | None


class AssistantFeasibilityResponse(BaseModel):
    status: Literal["feasible", "approximate"]
    summary: str
    predictedFidelity: int
    approximationCount: int
    unsupportedCount: int
    notices: list[AssistantFeasibilityNoticeResponse]


class AssistantProposalResponse(BaseModel):
    id: str
    projectId: str
    baseRevision: int
    message: str
    blueprint: AssistantBlueprint
    preview: AssistantPreview
    verification: AssistantVerificationResponse
    feasibility: AssistantFeasibilityResponse | None
    seedRecordCount: int = 0
    seedExclusions: list[str] = Field(default_factory=list)
    deferredIntent: list[str] = Field(default_factory=list)
    qualityMode: AssistantQualityMode = "standard"
    stageTrace: list[AssistantStageTraceResponse] = Field(default_factory=list)
    visualReview: AssistantVisualReviewResponseMetadata | None = None
    quality: AssistantQualityResponse | None = None


class AssistantBuildMessageResponse(BaseModel):
    kind: Literal["message"] = "message"
    message: str


class AssistantModelCapabilityResponse(BaseModel):
    id: str
    name: str
    model: str
    available: bool
    imageInput: bool
    location: str
    costWarning: bool
    usageNote: str
    maxImages: int


class AssistantCapabilityResponse(BaseModel):
    provider: str
    model: str
    modelAvailable: bool
    structuredOutput: bool | None
    imageInput: bool
    location: str
    costWarning: bool
    defaultModelId: str | None
    models: list[AssistantModelCapabilityResponse]
    maxImages: int


class AssistantReferenceLimitsResponse(BaseModel):
    maxCount: int
    maxBytesEach: int
    maxBytesTotal: int
    maxPixelsEach: int
    maxPixelsTotal: int


class AssistantCapabilitiesResponse(BaseModel):
    defaultProviderId: str
    helpRetrievalAvailable: bool
    designPipelineV2: bool
    referenceLimits: AssistantReferenceLimitsResponse
    providers: list[AssistantCapabilityResponse]
    visualReviewAvailable: bool = False
    qualityModes: list[AssistantQualityMode] = Field(
        default_factory=lambda: cast("list[AssistantQualityMode]", ["standard", "high-fidelity"])
    )
    pipelineVersions: dict[str, int] = Field(default_factory=dict)
    rollout: Literal["disabled", "development", "production"] = "disabled"
    legacyImagesAccepted: bool = True
    legacyV1AcceptanceSupported: bool = True


class AssistantOperationsResponse(BaseModel):
    total: int
    succeeded: int
    failed: int
    averageDurationMs: int
    p95DurationMs: int
    byOperation: dict[str, int]
    byErrorCode: dict[str, int]
    alerts: list[str]
    contentFieldsRecorded: Literal[False] = False


class AssistantHelpSourceResponse(BaseModel):
    reference: str
    title: str
    uri: str
    heading: str | None
    page: int | None


class AssistantHelpResponse(BaseModel):
    answer: str
    insufficientContext: bool
    sources: list[AssistantHelpSourceResponse]
