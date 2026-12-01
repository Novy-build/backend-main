"""In-memory assistant knowledge persistence for tests and dummy mode."""

from __future__ import annotations

from app.domain.entities.assistant_knowledge import (
    AssistantKnowledgeChunk,
    AssistantKnowledgeSource,
)


class InMemoryAssistantKnowledgeRepository:
    def __init__(self) -> None:
        self.sources: dict[str, AssistantKnowledgeSource] = {}
        self.chunks: dict[str, AssistantKnowledgeChunk] = {}

    async def list_chunks(self) -> list[AssistantKnowledgeChunk]:
        return sorted(
            self.chunks.values(),
            key=lambda chunk: (chunk.source_uri, chunk.ordinal),
        )

    async def replace_source(
        self,
        source: AssistantKnowledgeSource,
        chunks: list[AssistantKnowledgeChunk],
    ) -> None:
        self.sources[source.id] = source
        self.chunks = {
            chunk_id: chunk
            for chunk_id, chunk in self.chunks.items()
            if chunk.source_id != source.id
        }
        self.chunks.update({chunk.id: chunk for chunk in chunks})
