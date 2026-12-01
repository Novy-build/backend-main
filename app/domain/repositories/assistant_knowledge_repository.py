"""Persistence boundary for curated assistant documentation."""

from __future__ import annotations

from typing import Protocol

from app.domain.entities.assistant_knowledge import (
    AssistantKnowledgeChunk,
    AssistantKnowledgeSource,
)


class AssistantKnowledgeRepository(Protocol):
    async def list_chunks(self) -> list[AssistantKnowledgeChunk]: ...

    async def replace_source(
        self,
        source: AssistantKnowledgeSource,
        chunks: list[AssistantKnowledgeChunk],
    ) -> None: ...
