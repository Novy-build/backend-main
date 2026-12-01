"""Persistence contracts for project templates, documents, and app data."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.application.contracts.generated_app import (
    AppDesignSystem,
    ContractModel,
    DataField,
    Id,
    Name,
    OptionalText,
    Project,
    RecordIdentifier,
    Screen,
)

MAX_TEMPLATE_COLLECTIONS = 100
MAX_TEMPLATE_RECORDS = 5_000
MAX_SCREENS = 500
MAX_DATABASES = 50
MAX_COLLECTIONS = 500
MAX_RECORDS = 50_000


class TemplateCollectionBlueprint(ContractModel):
    referenceId: Id
    name: Name
    fields: list[DataField] = Field(default_factory=list, max_length=200)
    identifier: RecordIdentifier | None = None
    records: list[dict[str, str | int | float | bool | None]] = Field(
        default_factory=list,
        max_length=MAX_TEMPLATE_RECORDS,
    )


class TemplateDataBlueprint(ContractModel):
    databaseName: Name
    collections: list[TemplateCollectionBlueprint] = Field(
        default_factory=list,
        max_length=MAX_TEMPLATE_COLLECTIONS,
    )


class TemplatePayload(ContractModel):
    id: Id
    name: Name
    description: OptionalText
    projectType: Literal["app", "website"] = "app"
    screens: list[Screen] = Field(max_length=MAX_SCREENS)
    data: TemplateDataBlueprint | None = None


class ProjectDocumentPayload(ContractModel):
    """The mutable part of a ProjectDTO accepted by the autosave endpoint."""

    schemaVersion: int
    designSystem: AppDesignSystem | None = None
    screens: list[dict[str, Any]] = Field(max_length=MAX_SCREENS)


class ProjectDatabaseContract(ContractModel):
    id: Id
    projectId: Id
    name: Name
    createdAt: datetime
    updatedAt: datetime


class DataCollectionContract(ContractModel):
    id: Id
    projectId: Id
    databaseId: Id
    name: Name
    fields: list[DataField] = Field(default_factory=list, max_length=200)
    identifier: RecordIdentifier | None = None
    createdAt: datetime
    updatedAt: datetime


class DataRecordContract(ContractModel):
    id: Id
    projectId: Id
    collectionId: Id
    values: dict[str, str | int | float | bool | None] = Field(max_length=200)
    createdAt: datetime
    updatedAt: datetime


class AppDataStoreContract(ContractModel):
    databases: list[ProjectDatabaseContract] = Field(
        default_factory=list,
        max_length=MAX_DATABASES,
    )
    collections: list[DataCollectionContract] = Field(
        default_factory=list,
        max_length=MAX_COLLECTIONS,
    )
    records: list[DataRecordContract] = Field(
        default_factory=list,
        max_length=MAX_RECORDS,
    )


class ImportProjectPayload(ContractModel):
    project: dict[str, Any]
    appData: AppDataStoreContract | None = None


class ProjectImportCommand(ContractModel):
    """Full local ProjectDTO plus optional local app data."""

    project: Project
    appData: AppDataStoreContract | None = None


class ProjectDocumentCommand(ContractModel):
    projectId: Id
    document: ProjectDocumentPayload
