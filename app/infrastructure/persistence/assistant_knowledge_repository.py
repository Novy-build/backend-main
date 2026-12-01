"""SQLAlchemy persistence for curated assistant documentation."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.assistant_knowledge import (
    AssistantKnowledgeChunk,
    AssistantKnowledgeSource,
)
from app.infrastructure.persistence.models import (
    AssistantKnowledgeChunkModel,
    AssistantKnowledgeSourceModel,
)


class SqlAlchemyAssistantKnowledgeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_chunks(self) -> list[AssistantKnowledgeChunk]:
        statement = (
            select(AssistantKnowledgeChunkModel, AssistantKnowledgeSourceModel)
            .join(
                AssistantKnowledgeSourceModel,
                AssistantKnowledgeSourceModel.id == AssistantKnowledgeChunkModel.source_id,
            )
            .order_by(
                AssistantKnowledgeSourceModel.uri.asc(),
                AssistantKnowledgeChunkModel.ordinal.asc(),
            )
        )
        rows = (await self._session.execute(statement)).all()
        return [
            AssistantKnowledgeChunk(
                id=chunk.id,
                source_id=chunk.source_id,
                source_title=source.title,
                source_uri=source.uri,
                ordinal=chunk.ordinal,
                heading=chunk.heading,
                page=chunk.page,
                content=chunk.content,
                content_hash=chunk.content_hash,
                embedding_model=chunk.embedding_model,
                embedding=tuple(float(value) for value in chunk.embedding),
            )
            for chunk, source in rows
        ]

    async def replace_source(
        self,
        source: AssistantKnowledgeSource,
        chunks: list[AssistantKnowledgeChunk],
    ) -> None:
        model = await self._session.get(AssistantKnowledgeSourceModel, source.id)
        if model is None:
            model = AssistantKnowledgeSourceModel(
                id=source.id,
                title=source.title,
                uri=source.uri,
                content_hash=source.content_hash,
            )
            self._session.add(model)
            await self._session.flush()
        else:
            model.title = source.title
            model.uri = source.uri
            model.content_hash = source.content_hash
        await self._session.execute(
            delete(AssistantKnowledgeChunkModel).where(
                AssistantKnowledgeChunkModel.source_id == source.id
            )
        )
        self._session.add_all(
            [
                AssistantKnowledgeChunkModel(
                    id=chunk.id,
                    source_id=chunk.source_id,
                    ordinal=chunk.ordinal,
                    heading=chunk.heading,
                    page=chunk.page,
                    content=chunk.content,
                    content_hash=chunk.content_hash,
                    embedding_model=chunk.embedding_model,
                    embedding=list(chunk.embedding),
                )
                for chunk in chunks
            ]
        )
        await self._session.commit()
