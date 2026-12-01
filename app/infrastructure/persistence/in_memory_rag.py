"""In-memory generated-application RAG repository.

This mirrors the in-memory project, vision, and deployment repositories so
development and tests can run without PostgreSQL. Vector similarity is computed
in process, which is sufficient for a small development dataset.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from app.domain.entities.rag import (
    RagChunk,
    RagDocument,
    RagFileSource,
    RagMatch,
    RagMessage,
)
from app.domain.errors import ConflictError, ProjectNotFoundError


class InMemoryRagRepository:
    def __init__(self) -> None:
        self.files: dict[str, RagFileSource] = {}
        self.documents: dict[tuple[str, str, str, str, str], RagDocument] = {}
        self.document_scopes: dict[str, tuple[str, str, str, str, str]] = {}
        self.chunks: dict[str, RagChunk] = {}
        self.messages: list[tuple[str, str, RagMessage]] = []
        self.executions: dict[
            tuple[str, str, str],
            tuple[str, Literal["running", "completed", "failed"], dict[str, object] | None],
        ] = {}
        self.owned_projects: set[str] = set()

    def register_project(self, project_id: str, owner_id: UUID) -> None:
        self.owned_projects.add(project_id)
        self._owner = owner_id

    async def file_source_usage(self, project_id: str) -> tuple[int, int]:
        sources = [item for item in self.files.values() if item.project_id == project_id]
        return len(sources), sum(len(item.extracted_text) for item in sources)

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
        if project_id not in self.owned_projects:
            raise ProjectNotFoundError()
        source = RagFileSource(
            id=source_id,
            owner_id=owner_id,
            project_id=project_id,
            filename=filename,
            media_type=media_type,
            content_hash=content_hash,
            extracted_text=extracted_text,
            created_at=datetime.now(UTC),
        )
        self.files[source_id] = source
        return source

    async def list_file_sources(self, project_id: str, owner_id: UUID) -> list[RagFileSource]:
        return [
            item
            for item in self.files.values()
            if item.project_id == project_id and item.owner_id == owner_id
        ]

    async def get_file_source(
        self, project_id: str, source_id: str, owner_id: UUID
    ) -> RagFileSource | None:
        source = self.files.get(source_id)
        if source is None or source.project_id != project_id or source.owner_id != owner_id:
            return None
        return source

    async def delete_file_source(self, project_id: str, source_id: str, owner_id: UUID) -> bool:
        source = self.files.get(source_id)
        if source is None or source.project_id != project_id or source.owner_id != owner_id:
            return False
        del self.files[source_id]
        return True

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
        key = (project_id, profile_id, index_name, namespace, document.id)
        existing = key in self.documents
        self.documents[key] = document
        self.document_scopes[document.id] = key
        inserted, updated = (0, 1) if existing else (1, 0)
        for chunk_id, chunk in list(self.chunks.items()):
            if chunk.document_id == document.id:
                del self.chunks[chunk_id]
        for chunk in chunks:
            self.chunks[chunk.id] = chunk
        return inserted, updated

    async def delete_document(
        self,
        *,
        project_id: str,
        profile_id: str,
        index_name: str,
        namespace: str,
        document_id: str,
    ) -> int:
        key = (project_id, profile_id, index_name, namespace, document_id)
        if key not in self.documents:
            return 0
        del self.documents[key]
        self.document_scopes.pop(document_id, None)
        removed = 0
        for chunk_id, chunk in list(self.chunks.items()):
            if chunk.document_id == document_id:
                del self.chunks[chunk_id]
                removed += 1
        return removed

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
        scored: list[RagMatch] = []
        for chunk in self.chunks.values():
            key = self.document_scopes.get(chunk.document_id)
            if key is None:
                continue
            scope_project, scope_profile, scope_index, scope_namespace, _ = key
            if (
                scope_project != project_id
                or scope_profile != profile_id
                or scope_index != index_name
                or scope_namespace != namespace
            ):
                continue
            score = _cosine(embedding, list(chunk.embedding))
            if score < minimum_score:
                continue
            scored.append(
                RagMatch(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    title=chunk.title,
                    text=chunk.text,
                    metadata=dict(chunk.metadata),
                    score=score,
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:limit]

    async def load_messages(
        self, *, app_version_id: str, scope_hash: str, limit: int
    ) -> list[RagMessage]:
        matching = [
            message
            for version, scope, message in self.messages
            if version == app_version_id and scope == scope_hash
        ]
        return matching[-limit:]

    async def append_messages(
        self,
        *,
        project_id: str,
        app_version_id: str,
        scope_hash: str,
        user_id: str | None,
        messages: list[RagMessage],
    ) -> None:
        for message in messages:
            self.messages.append((app_version_id, scope_hash, message))

    async def clear_messages(self, *, app_version_id: str, scope_hash: str) -> int:
        remaining = [
            item
            for item in self.messages
            if not (item[0] == app_version_id and item[1] == scope_hash)
        ]
        removed = len(self.messages) - len(remaining)
        self.messages = remaining
        return removed

    async def get_execution(
        self, *, app_version_id: str, action_id: str, execution_id: str
    ) -> tuple[str, Literal["running", "completed", "failed"], dict[str, object] | None] | None:
        return self.executions.get((app_version_id, action_id, execution_id))

    async def begin_execution(
        self,
        *,
        execution_row_id: str,
        app_version_id: str,
        action_id: str,
        execution_id: str,
        request_hash: str,
    ) -> None:
        key = (app_version_id, action_id, execution_id)
        if key in self.executions:
            raise ConflictError("This runtime execution is already in progress.")
        self.executions[key] = (request_hash, "running", None)

    async def complete_execution(
        self,
        *,
        app_version_id: str,
        action_id: str,
        execution_id: str,
        result: dict[str, object],
    ) -> None:
        key = (app_version_id, action_id, execution_id)
        request_hash = self.executions[key][0]
        self.executions[key] = (request_hash, "completed", result)

    async def fail_execution(
        self,
        *,
        app_version_id: str,
        action_id: str,
        execution_id: str,
    ) -> None:
        key = (app_version_id, action_id, execution_id)
        request_hash = self.executions[key][0]
        self.executions[key] = (request_hash, "failed", None)

    def _document_key(self, document_id: str) -> tuple[str, str, str, str, str] | None:
        return self.document_scopes.get(document_id)


def _cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return -1.0
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return -1.0
    return sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)
