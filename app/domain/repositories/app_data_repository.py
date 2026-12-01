"""Project app-data persistence contract."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.domain.entities.app_data import (
    DataCollection,
    DataField,
    DataRecord,
    DataValue,
    ProjectDatabase,
    RecordIdentifier,
)


class AppDataRepository(Protocol):
    async def get_snapshot(
        self, project_id: str, owner_id: UUID
    ) -> tuple[list[ProjectDatabase], list[DataCollection], list[DataRecord]] | None: ...

    async def list_databases(
        self, project_id: str, owner_id: UUID
    ) -> list[ProjectDatabase] | None: ...

    async def get_database(
        self, project_id: str, database_id: str, owner_id: UUID
    ) -> ProjectDatabase | None: ...

    async def create_database(
        self, project_id: str, owner_id: UUID, *, database_id: str, name: str
    ) -> ProjectDatabase: ...

    async def update_database(
        self, project_id: str, database_id: str, owner_id: UUID, name: str
    ) -> ProjectDatabase: ...

    async def delete_database(self, project_id: str, database_id: str, owner_id: UUID) -> bool: ...

    async def list_collections(
        self, project_id: str, owner_id: UUID, database_id: str | None = None
    ) -> list[DataCollection] | None: ...

    async def get_collection(
        self, project_id: str, collection_id: str, owner_id: UUID
    ) -> DataCollection | None: ...

    async def create_collection(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        collection_id: str,
        database_id: str | None,
        name: str,
        fields: list[DataField],
        identifier: RecordIdentifier | None,
    ) -> DataCollection: ...

    async def update_collection(
        self,
        project_id: str,
        collection_id: str,
        owner_id: UUID,
        *,
        name: str,
        fields: list[DataField],
        identifier: RecordIdentifier | None,
    ) -> DataCollection: ...

    async def delete_collection(
        self, project_id: str, collection_id: str, owner_id: UUID
    ) -> bool: ...

    async def list_records(
        self,
        project_id: str,
        collection_id: str,
        owner_id: UUID,
        *,
        scope: str = "live",
    ) -> list[DataRecord]: ...

    async def get_record(
        self,
        project_id: str,
        collection_id: str,
        record_id: str,
        owner_id: UUID,
        *,
        scope: str = "live",
    ) -> DataRecord | None: ...

    async def create_record(
        self,
        project_id: str,
        collection_id: str,
        owner_id: UUID,
        *,
        record_id: str,
        values: dict[str, DataValue],
        scope: str = "live",
    ) -> DataRecord: ...

    async def update_record(
        self,
        project_id: str,
        collection_id: str,
        record_id: str,
        owner_id: UUID,
        *,
        values: dict[str, DataValue],
        scope: str = "live",
    ) -> DataRecord: ...

    async def delete_record(
        self,
        project_id: str,
        collection_id: str,
        record_id: str,
        owner_id: UUID,
        *,
        scope: str = "live",
    ) -> bool: ...

    async def copy_records_to_scope(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        source_scope: str,
        target_scope: str,
        limit: int,
    ) -> int: ...

    async def clear_records_scope(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        scope: str,
    ) -> int: ...
