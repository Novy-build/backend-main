"""Persistence boundary for generated-application RAG data."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from app.domain.entities.rag import RagChunk, RagDocument, RagFileSource, RagMatch, RagMessage


class RagRepository(Protocol):
    async def file_source_usage(self, project_id: str) -> tuple[int, int]: ...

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
    ) -> RagFileSource: ...

    async def list_file_sources(self, project_id: str, owner_id: UUID) -> list[RagFileSource]: ...

    async def get_file_source(
        self, project_id: str, source_id: str, owner_id: UUID
    ) -> RagFileSource | None: ...

    async def delete_file_source(self, project_id: str, source_id: str, owner_id: UUID) -> bool: ...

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
    ) -> tuple[int, int]: ...

    async def delete_document(
        self,
        *,
        project_id: str,
        profile_id: str,
        index_name: str,
        namespace: str,
        document_id: str,
    ) -> int: ...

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
    ) -> list[RagMatch]: ...

    async def load_messages(
        self, *, app_version_id: str, scope_hash: str, limit: int
    ) -> list[RagMessage]: ...

    async def append_messages(
        self,
        *,
        project_id: str,
        app_version_id: str,
        scope_hash: str,
        user_id: str | None,
        messages: list[RagMessage],
    ) -> None: ...

    async def clear_messages(self, *, app_version_id: str, scope_hash: str) -> int: ...

    async def get_execution(
        self, *, app_version_id: str, action_id: str, execution_id: str
    ) -> tuple[str, Literal["running", "completed", "failed"], dict[str, object] | None] | None: ...

    async def begin_execution(
        self,
        *,
        execution_row_id: str,
        app_version_id: str,
        action_id: str,
        execution_id: str,
        request_hash: str,
    ) -> None: ...

    async def complete_execution(
        self,
        *,
        app_version_id: str,
        action_id: str,
        execution_id: str,
        result: dict[str, object],
    ) -> None: ...

    async def fail_execution(
        self,
        *,
        app_version_id: str,
        action_id: str,
        execution_id: str,
    ) -> None: ...
