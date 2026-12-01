"""Project app-data HTTP schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.application.contracts.generated_app import DataField, RecordIdentifier
from app.domain.entities.app_data import DataValue

MAX_FIELDS = 200
MAX_VALUES = 200


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DatabaseRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a database name.")
        return value.strip()


class CollectionRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    databaseId: str | None = Field(default=None, max_length=200)
    fields: list[DataField] = Field(default_factory=list, max_length=MAX_FIELDS)
    identifier: RecordIdentifier | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a collection name.")
        return value.strip()


class RecordRequest(StrictModel):
    values: dict[str, DataValue] = Field(default_factory=dict, max_length=MAX_VALUES)


class DatabaseResponse(BaseModel):
    id: str
    projectId: str
    name: str
    createdAt: datetime
    updatedAt: datetime


class CollectionResponse(BaseModel):
    id: str
    projectId: str
    databaseId: str
    name: str
    fields: list[DataField]
    identifier: RecordIdentifier | None
    createdAt: datetime
    updatedAt: datetime


class RecordResponse(BaseModel):
    id: str
    projectId: str
    collectionId: str
    values: dict[str, DataValue]
    createdAt: datetime
    updatedAt: datetime


class AppDataSnapshotResponse(BaseModel):
    """The project's databases, collections, and records in one payload."""

    databases: list[DatabaseResponse]
    collections: list[CollectionResponse]
    recordsByCollection: dict[str, list[RecordResponse]]
