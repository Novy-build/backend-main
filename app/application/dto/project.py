"""Project and app-data use-case inputs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.application.contracts.project import AppDataStoreContract, TemplatePayload


@dataclass(frozen=True, slots=True)
class CreateProjectCommand:
    name: str
    template: TemplatePayload


@dataclass(frozen=True, slots=True)
class SaveProjectDocumentCommand:
    project_id: str
    schema_version: int
    screens: list[dict[str, Any]]
    expected_revision: int
    design_system: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class RenameProjectCommand:
    project_id: str
    name: str


@dataclass(frozen=True, slots=True)
class ImportProjectCommand:
    project: dict[str, Any]
    app_data: AppDataStoreContract | None = None
