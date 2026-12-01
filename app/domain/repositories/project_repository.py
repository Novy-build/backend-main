"""Project persistence contract."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from app.domain.entities.project import Project


class ProjectRepository(Protocol):
    async def list_by_owner(self, owner_id: UUID) -> list[Project]: ...

    async def get(self, project_id: str, owner_id: UUID) -> Project | None: ...

    async def exists(self, project_id: str) -> bool: ...

    async def create(self, project: Project) -> Project: ...

    async def update_document(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        document: dict[str, Any],
        schema_version: int,
        expected_revision: int,
    ) -> Project: ...

    async def rename(self, project_id: str, owner_id: UUID, name: str) -> Project: ...

    async def delete(self, project_id: str, owner_id: UUID) -> bool: ...
