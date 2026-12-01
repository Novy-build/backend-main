"""Builder-owned generated-app RAG file source management."""

from __future__ import annotations

from hashlib import sha256
from pathlib import PurePath
from uuid import UUID

from app.application.ports.id_generator import IdGenerator
from app.application.ports.rag import RagDocumentExtractor
from app.domain.entities.rag import RagFileSource
from app.domain.errors import RagSourceNotFoundError, RagSourceUnsupportedError
from app.domain.repositories.rag_repository import RagRepository


class RagSourceService:
    def __init__(
        self,
        *,
        repository: RagRepository,
        ids: IdGenerator,
        extractor: RagDocumentExtractor,
    ) -> None:
        self._repository = repository
        self._ids = ids
        self._extractor = extractor

    async def upload(
        self,
        *,
        owner_id: UUID,
        project_id: str,
        filename: str,
        media_type: str,
        content: bytes,
    ) -> RagFileSource:
        safe_name = PurePath(filename.replace("\\", "/")).name.strip()
        if not safe_name or len(safe_name) > 255:
            raise RagSourceUnsupportedError("Enter a valid source filename.")
        text = self._extractor.extract(content, media_type)
        return await self._repository.create_file_source(
            source_id=self._ids.new_id("rag_file"),
            owner_id=owner_id,
            project_id=project_id,
            filename=safe_name,
            media_type=media_type.partition(";")[0].strip().lower(),
            content_hash=sha256(content).hexdigest(),
            extracted_text=text,
        )

    async def list(self, *, owner_id: UUID, project_id: str) -> list[RagFileSource]:
        return await self._repository.list_file_sources(project_id, owner_id)

    async def delete(self, *, owner_id: UUID, project_id: str, source_id: str) -> None:
        if not await self._repository.delete_file_source(project_id, source_id, owner_id):
            raise RagSourceNotFoundError()
