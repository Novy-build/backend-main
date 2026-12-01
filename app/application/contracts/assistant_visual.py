"""Strict contracts for guarded builder-assistant visual review."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

VisualQualityStatus = Literal["unreviewed", "reviewed", "review-failed", "continued-unreviewed"]
VisualReviewStatus = Literal[
    "not-required", "pending", "reviewed", "review-failed", "continued-unreviewed"
]
VisualMatchStatus = Literal["match", "approximate", "mismatch"]
VisualCategory = Literal[
    "layout", "typography", "color", "spacing", "components", "imagery", "accessibility"
]

ShortText = Annotated[str, Field(min_length=1, max_length=200)]
NoteText = Annotated[str, Field(max_length=500)]
Score = Annotated[int, Field(ge=0, le=100)]


class VisualContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class VisualCategoryScore(VisualContractModel):
    category: VisualCategory
    score: Score
    note: NoteText = ""


class VisualIssue(VisualContractModel):
    code: ShortText
    message: NoteText
    severity: Literal["minor", "moderate", "major", "critical"]
    safeAlternative: NoteText = ""


class VisualCritiqueV1(VisualContractModel):
    """Structured, content-free assessment of originals vs render captures."""

    version: Literal[1]
    status: VisualMatchStatus
    overallScore: Score
    categoryScores: list[VisualCategoryScore] = Field(max_length=7)
    approximations: list[ShortText] = Field(max_length=8)
    issues: list[VisualIssue] = Field(max_length=8)
    summary: NoteText

    @model_validator(mode="after")
    def validate_consistency(self) -> VisualCritiqueV1:
        categories = [item.category for item in self.categoryScores]
        if len(categories) != len(set(categories)):
            raise ValueError("Visual category scores must be unique.")
        if self.status == "match" and self.overallScore < 85:
            raise ValueError("A matched visual review requires a high overall score.")
        if self.status == "mismatch" and self.overallScore > 59:
            raise ValueError("A mismatched visual review requires a low overall score.")
        return self


class VisualCaptureRequest(BaseModel):
    """Backend-derived capture plan: no dimensions from the builder request."""

    model_config = ConfigDict(extra="forbid")

    screenKey: str
    viewport: Literal["mobile", "tablet", "desktop"]
