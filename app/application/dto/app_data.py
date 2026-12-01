"""Project app-data use-case inputs."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.entities.app_data import (
    DataCollection,
    DataField,
    DataRecord,
    DataValue,
    ProjectDatabase,
    RecordIdentifier,
)


@dataclass(frozen=True, slots=True)
class AppDataSnapshot:
    """Everything the editor needs to show a project's data panel."""

    databases: list[ProjectDatabase]
    collections: list[DataCollection]
    records_by_collection: dict[str, list[DataRecord]]


@dataclass(frozen=True, slots=True)
class CreateDatabaseCommand:
    name: str


@dataclass(frozen=True, slots=True)
class RenameDatabaseCommand:
    name: str


@dataclass(frozen=True, slots=True)
class CreateCollectionCommand:
    name: str
    database_id: str | None
    fields: list[DataField]
    identifier: RecordIdentifier | None


@dataclass(frozen=True, slots=True)
class UpdateCollectionCommand:
    name: str
    fields: list[DataField]
    identifier: RecordIdentifier | None


@dataclass(frozen=True, slots=True)
class RecordValuesCommand:
    values: dict[str, DataValue]
