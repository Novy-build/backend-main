"""Project-scoped database, collection, field, and record entities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

DataFieldType = Literal["text", "number", "boolean", "date"]
DataValue = str | int | float | bool | None


@dataclass(frozen=True, slots=True)
class ProjectDatabase:
    id: str
    project_id: str
    name: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class DataField:
    id: str
    key: str
    label: str
    type: DataFieldType
    required: bool


@dataclass(frozen=True, slots=True)
class RecordIdentifier:
    key: str
    type: Literal["string"] = "string"
    generation: Literal["backend"] = "backend"


@dataclass(frozen=True, slots=True)
class DataCollection:
    id: str
    project_id: str
    database_id: str
    name: str
    fields: tuple[DataField, ...]
    identifier: RecordIdentifier | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class DataRecord:
    id: str
    project_id: str
    collection_id: str
    values: dict[str, DataValue]
    created_at: datetime
    updated_at: datetime
