"""Atomic persistence boundary for accepted assistant blueprints."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol
from uuid import UUID

from app.application.assistant.compiler import CompiledCollection
from app.domain.entities.app_data import DataValue
from app.domain.entities.project import Project


class AssistantAcceptanceRepository(Protocol):
    async def accept(
        self,
        *,
        project_id: str,
        owner_id: UUID,
        expected_revision: int,
        document: dict[str, Any],
        collections: tuple[CompiledCollection, ...],
        seed_records: Mapping[str, tuple[Mapping[str, DataValue], ...]] | None = None,
    ) -> Project: ...
