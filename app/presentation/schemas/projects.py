"""Project HTTP schemas.

Requests are strict; responses mirror the frontend ProjectDTO with an added
revision for optimistic concurrency.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.application.contracts.generated_app import AppDesignSystem
from app.application.contracts.project import AppDataStoreContract, TemplatePayload

MAX_SCREENS = 500


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CreateProjectRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    template: TemplatePayload

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a project name.")
        return value.strip()


class SaveProjectDocumentRequest(StrictModel):
    schemaVersion: int = Field(ge=1, le=1_000)
    designSystem: AppDesignSystem | None = None
    screens: list[dict[str, Any]] = Field(max_length=MAX_SCREENS)


class RenameProjectRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a project name.")
        return value.strip()


class ImportProjectRequest(StrictModel):
    project: dict[str, Any]
    appData: AppDataStoreContract | None = None


class ProjectResponse(BaseModel):
    schemaVersion: int
    id: str
    name: str
    projectType: Literal["app", "website"]
    createdAt: datetime
    updatedAt: datetime
    designSystem: dict[str, Any] | None = None
    screens: list[dict[str, Any]]
    revision: int


class ProjectSummaryResponse(BaseModel):
    id: str
    name: str
    projectType: Literal["app", "website"]
    createdAt: datetime
    updatedAt: datetime
    screenCount: int
    previewScreen: dict[str, Any] | None
    previewDesignSystem: dict[str, Any] | None = None


class ProjectListResponse(BaseModel):
    projects: list[ProjectSummaryResponse]
