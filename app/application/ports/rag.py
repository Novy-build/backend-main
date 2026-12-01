"""Provider-neutral generated-application RAG boundaries."""

from __future__ import annotations

from typing import Protocol

from app.domain.entities.rag import RagChatResult, RagMessage, RagProfile


class RagEmbeddingProvider(Protocol):
    async def embed(self, texts: list[str], *, model: str) -> list[list[float]]: ...

    async def aclose(self) -> None: ...


class RagChatProvider(Protocol):
    async def complete(
        self,
        messages: list[RagMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> RagChatResult: ...

    async def aclose(self) -> None: ...


class RagDocumentExtractor(Protocol):
    def extract(self, content: bytes, media_type: str) -> str: ...


class RagDocumentFetcher(Protocol):
    async def fetch(self, url: str) -> tuple[str, str]: ...

    async def aclose(self) -> None: ...


class RagQuotaGuard(Protocol):
    async def check(self, *, scope: str, identifier: str) -> None: ...


class RagProfileRegistry(Protocol):
    def list_profiles(self, capability: str | None = None) -> tuple[RagProfile, ...]: ...

    def require(self, profile_id: str, capability: str) -> RagProfile: ...

    def ensure_enabled(self) -> None: ...

    def resolve_model(self, profile_id: str, capability: str, requested: str) -> str: ...

    def embedding_provider(self, profile_id: str) -> RagEmbeddingProvider: ...

    def reranking_provider(self, profile_id: str) -> RagEmbeddingProvider: ...

    def chat_provider(self, profile_id: str) -> RagChatProvider: ...
