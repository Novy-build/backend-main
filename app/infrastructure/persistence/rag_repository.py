"""SQLAlchemy persistence for generated-application RAG."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.rag import RagChunk, RagDocument, RagFileSource, RagMatch, RagMessage
from app.domain.errors import ConflictError
from app.infrastructure.persistence.models import (
    ProjectModel,
    RagChunkModel,
    RagDocumentModel,
    RagFileSourceModel,
    RagMessageModel,
    RuntimeActionExecutionModel,
)


class SqlAlchemyRagRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def file_source_usage(self, project_id: str) -> tuple[int, int]:
        count, characters = (
            await self._session.execute(
                select(
                    func.count(RagFileSourceModel.id),
                    func.coalesce(func.sum(func.length(RagFileSourceModel.extracted_text)), 0),
                ).where(RagFileSourceModel.project_id == project_id)
            )
        ).one()
        return int(count), int(characters)

    async def create_file_source(
        self,
        *,
        source_id: str,
        owner_id: UUID,
        project_id: str,
        filename: str,
        media_type: str,
        content_hash: str,
        extracted_text: str,
    ) -> RagFileSource:
        if not await self._owns_project(project_id, owner_id):
            from app.domain.errors import ProjectNotFoundError

            raise ProjectNotFoundError()
        model = RagFileSourceModel(
            id=source_id,
            owner_id=owner_id,
            project_id=project_id,
            filename=filename,
            media_type=media_type,
            content_hash=content_hash,
            extracted_text=extracted_text,
            created_at=datetime.now(UTC),
        )
        self._session.add(model)
        await self._session.commit()
        return _file_entity(model)

    async def list_file_sources(self, project_id: str, owner_id: UUID) -> list[RagFileSource]:
        statement = (
            select(RagFileSourceModel)
            .where(
                RagFileSourceModel.project_id == project_id,
                RagFileSourceModel.owner_id == owner_id,
                RagFileSourceModel.project_id.in_(_owned_projects(owner_id)),
            )
            .order_by(RagFileSourceModel.created_at.asc())
        )
        return [_file_entity(item) for item in (await self._session.scalars(statement)).all()]

    async def get_file_source(
        self, project_id: str, source_id: str, owner_id: UUID
    ) -> RagFileSource | None:
        statement = select(RagFileSourceModel).where(
            RagFileSourceModel.id == source_id,
            RagFileSourceModel.project_id == project_id,
            RagFileSourceModel.owner_id == owner_id,
            RagFileSourceModel.project_id.in_(_owned_projects(owner_id)),
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        return _file_entity(model) if model is not None else None

    async def delete_file_source(self, project_id: str, source_id: str, owner_id: UUID) -> bool:
        result = await self._session.execute(
            delete(RagFileSourceModel).where(
                RagFileSourceModel.id == source_id,
                RagFileSourceModel.project_id == project_id,
                RagFileSourceModel.owner_id == owner_id,
                RagFileSourceModel.project_id.in_(_owned_projects(owner_id)),
            )
        )
        await self._session.commit()
        return bool(result.rowcount)  # type: ignore[attr-defined]

    async def replace_document(
        self,
        *,
        project_id: str,
        app_version_id: str,
        action_id: str,
        profile_id: str,
        index_name: str,
        namespace: str,
        embedding_model: str,
        document: RagDocument,
        chunks: list[RagChunk],
    ) -> tuple[int, int]:
        statement = select(RagDocumentModel).where(
            RagDocumentModel.project_id == project_id,
            RagDocumentModel.profile_id == profile_id,
            RagDocumentModel.index_name == index_name,
            RagDocumentModel.namespace == namespace,
            RagDocumentModel.document_id == document.id,
        )
        existing = (await self._session.execute(statement)).scalar_one_or_none()
        inserted = 1 if existing is None else 0
        if existing is not None:
            await self._session.execute(
                delete(RagChunkModel).where(RagChunkModel.document_row_id == existing.id)
            )
            document_row_id = existing.id
            existing.title = document.title
            existing.content_hash = _content_hash(document.text)
            existing.metadata_json = dict(document.metadata)
            existing.app_version_id = app_version_id
            existing.action_id = action_id
            existing.updated_at = datetime.now(UTC)
        else:
            document_row_id = _stable_id(
                "rag_document", project_id, profile_id, index_name, namespace, document.id
            )
            self._session.add(
                RagDocumentModel(
                    id=document_row_id,
                    project_id=project_id,
                    profile_id=profile_id,
                    index_name=index_name,
                    namespace=namespace,
                    document_id=document.id,
                    title=document.title,
                    content_hash=_content_hash(document.text),
                    metadata_json=dict(document.metadata),
                    app_version_id=app_version_id,
                    action_id=action_id,
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
            )
            # Chunk rows reference the document row. The two models have no
            # ORM relationship, so the unit of work cannot infer that the
            # parent must be written first; PostgreSQL then rejects the
            # chunk insert with a foreign-key violation. Flushing the parent
            # explicitly keeps both databases consistent.
            await self._session.flush()
        self._session.add_all(
            [
                RagChunkModel(
                    id=chunk.id,
                    document_row_id=document_row_id,
                    project_id=project_id,
                    profile_id=profile_id,
                    index_name=index_name,
                    namespace=namespace,
                    document_id=document.id,
                    ordinal=chunk.ordinal,
                    title=chunk.title,
                    text=chunk.text,
                    metadata_json=dict(chunk.metadata),
                    embedding_model=embedding_model,
                    embedding=list(chunk.embedding),
                )
                for chunk in chunks
            ]
        )
        await self._session.commit()
        return inserted, 0 if inserted else 1

    async def delete_document(
        self,
        *,
        project_id: str,
        profile_id: str,
        index_name: str,
        namespace: str,
        document_id: str,
    ) -> int:
        result = await self._session.execute(
            delete(RagDocumentModel).where(
                RagDocumentModel.project_id == project_id,
                RagDocumentModel.profile_id == profile_id,
                RagDocumentModel.index_name == index_name,
                RagDocumentModel.namespace == namespace,
                RagDocumentModel.document_id == document_id,
            )
        )
        await self._session.commit()
        return int(result.rowcount or 0)  # type: ignore[attr-defined]

    async def search(
        self,
        *,
        project_id: str,
        profile_id: str,
        index_name: str,
        namespace: str,
        embedding: list[float],
        limit: int,
        minimum_score: float,
    ) -> list[RagMatch]:
        filters = (
            RagChunkModel.project_id == project_id,
            RagChunkModel.profile_id == profile_id,
            RagChunkModel.index_name == index_name,
            RagChunkModel.namespace == namespace,
        )
        connection = await self._session.connection()
        if connection.dialect.name == "postgresql":
            distance = RagChunkModel.embedding.cosine_distance(embedding)
            statement = (
                select(RagChunkModel, (1 - distance).label("score"))
                .where(*filters, distance <= 1 - minimum_score)
                .order_by(distance.asc())
                .limit(limit)
            )
            rows = (await self._session.execute(statement)).all()
            return [_match(model, float(score)) for model, score in rows]
        models = (await self._session.scalars(select(RagChunkModel).where(*filters))).all()
        scored = [(_cosine(embedding, list(model.embedding)), model) for model in models]
        scored.sort(key=lambda item: item[0], reverse=True)
        return [_match(model, score) for score, model in scored if score >= minimum_score][:limit]

    async def load_messages(
        self, *, app_version_id: str, scope_hash: str, limit: int
    ) -> list[RagMessage]:
        statement = (
            select(RagMessageModel)
            .where(
                RagMessageModel.app_version_id == app_version_id,
                RagMessageModel.scope_hash == scope_hash,
            )
            .order_by(RagMessageModel.created_at.desc(), RagMessageModel.id.desc())
            .limit(limit)
        )
        rows = list((await self._session.scalars(statement)).all())
        rows.reverse()
        return [RagMessage(role=model.role, content=model.content) for model in rows]  # type: ignore[arg-type]

    async def append_messages(
        self,
        *,
        project_id: str,
        app_version_id: str,
        scope_hash: str,
        user_id: str | None,
        messages: list[RagMessage],
    ) -> None:
        now = datetime.now(UTC)
        self._session.add_all(
            [
                RagMessageModel(
                    id=_stable_id(
                        "rag_message", app_version_id, scope_hash, now.isoformat(), str(index)
                    ),
                    project_id=project_id,
                    app_version_id=app_version_id,
                    scope_hash=scope_hash,
                    user_id=user_id,
                    role=message.role,
                    content=message.content,
                    created_at=now,
                )
                for index, message in enumerate(messages)
            ]
        )
        await self._session.commit()

    async def clear_messages(self, *, app_version_id: str, scope_hash: str) -> int:
        result = await self._session.execute(
            delete(RagMessageModel).where(
                RagMessageModel.app_version_id == app_version_id,
                RagMessageModel.scope_hash == scope_hash,
            )
        )
        await self._session.commit()
        return int(result.rowcount or 0)  # type: ignore[attr-defined]

    async def get_execution(
        self, *, app_version_id: str, action_id: str, execution_id: str
    ) -> tuple[str, Literal["running", "completed", "failed"], dict[str, object] | None] | None:
        model = (
            await self._session.execute(
                select(RuntimeActionExecutionModel).where(
                    RuntimeActionExecutionModel.app_version_id == app_version_id,
                    RuntimeActionExecutionModel.action_id == action_id,
                    RuntimeActionExecutionModel.execution_id == execution_id,
                )
            )
        ).scalar_one_or_none()
        if model is None:
            return None
        status = cast(Literal["running", "completed", "failed"], model.status)
        return model.request_hash, status, model.result_json

    async def begin_execution(
        self,
        *,
        execution_row_id: str,
        app_version_id: str,
        action_id: str,
        execution_id: str,
        request_hash: str,
    ) -> None:
        self._session.add(
            RuntimeActionExecutionModel(
                id=execution_row_id,
                app_version_id=app_version_id,
                action_id=action_id,
                execution_id=execution_id,
                request_hash=request_hash,
                status="running",
                result_json=None,
                created_at=datetime.now(UTC),
                completed_at=None,
            )
        )
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("This runtime execution is already in progress.") from exc

    async def complete_execution(
        self,
        *,
        app_version_id: str,
        action_id: str,
        execution_id: str,
        result: dict[str, object],
    ) -> None:
        model = (
            await self._session.execute(
                select(RuntimeActionExecutionModel).where(
                    RuntimeActionExecutionModel.app_version_id == app_version_id,
                    RuntimeActionExecutionModel.action_id == action_id,
                    RuntimeActionExecutionModel.execution_id == execution_id,
                )
            )
        ).scalar_one()
        model.status = "completed"
        model.result_json = result
        model.completed_at = datetime.now(UTC)
        await self._session.commit()

    async def fail_execution(
        self,
        *,
        app_version_id: str,
        action_id: str,
        execution_id: str,
    ) -> None:
        # A persistence failure may leave the session transaction unusable;
        # rollback before recording the terminal execution state.
        await self._session.rollback()
        model = (
            await self._session.execute(
                select(RuntimeActionExecutionModel).where(
                    RuntimeActionExecutionModel.app_version_id == app_version_id,
                    RuntimeActionExecutionModel.action_id == action_id,
                    RuntimeActionExecutionModel.execution_id == execution_id,
                )
            )
        ).scalar_one()
        model.status = "failed"
        model.result_json = None
        model.completed_at = datetime.now(UTC)
        await self._session.commit()

    async def _owns_project(self, project_id: str, owner_id: UUID) -> bool:
        return (
            await self._session.scalar(
                select(ProjectModel.id).where(
                    ProjectModel.id == project_id,
                    ProjectModel.owner_id == owner_id,
                    ProjectModel.deleted_at.is_(None),
                )
            )
        ) is not None


def _owned_projects(owner_id: UUID):  # type: ignore[no-untyped-def]
    return select(ProjectModel.id).where(
        ProjectModel.owner_id == owner_id, ProjectModel.deleted_at.is_(None)
    )


def _file_entity(model: RagFileSourceModel) -> RagFileSource:
    created = model.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    return RagFileSource(
        id=model.id,
        owner_id=model.owner_id,
        project_id=model.project_id,
        filename=model.filename,
        media_type=model.media_type,
        content_hash=model.content_hash,
        extracted_text=model.extracted_text,
        created_at=created,
    )


def _match(model: RagChunkModel, score: float) -> RagMatch:
    return RagMatch(
        chunk_id=model.id,
        document_id=model.document_id,
        title=model.title,
        text=model.text,
        metadata={str(key): str(value) for key, value in model.metadata_json.items()},
        score=max(-1.0, min(1.0, score)),
    )


def _cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return -1.0
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return -1.0
    return sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)


def _stable_id(prefix: str, *parts: str) -> str:
    from hashlib import sha256

    return f"{prefix}_{sha256(chr(31).join(parts).encode()).hexdigest()[:32]}"


def _content_hash(content: str) -> str:
    from hashlib import sha256

    return sha256(content.encode()).hexdigest()
