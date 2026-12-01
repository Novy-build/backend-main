"""Backend-owned generated-app RAG connection profiles."""

from __future__ import annotations

from app.application.ports.rag import RagChatProvider, RagEmbeddingProvider
from app.domain.entities.rag import RagProfile
from app.domain.errors import (
    RagModelNotAllowedError,
    RagNotConfiguredError,
    RagProfileNotFoundError,
)
from app.infrastructure.config import Settings
from app.infrastructure.rag.ollama import OllamaRagProvider
from app.infrastructure.rag.openrouter import OpenRouterRagChatProvider


class ConfiguredRagProfileRegistry:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._ollama = OllamaRagProvider(
            base_url=settings.rag_ollama_base_url,
            embedding_dimensions=settings.rag_embedding_dimensions,
            timeout_seconds=settings.rag_timeout_seconds,
        )
        openrouter_key = settings.rag_openrouter_api_key.get_secret_value().strip()
        self._openrouter = (
            OpenRouterRagChatProvider(
                api_key=openrouter_key,
                timeout_seconds=settings.rag_timeout_seconds,
            )
            if openrouter_key
            else None
        )

    @property
    def enabled(self) -> bool:
        return self._settings.rag_mode != "disabled"

    def ensure_enabled(self) -> None:
        if not self.enabled:
            raise RagNotConfiguredError()

    def _build_profiles(self) -> tuple[RagProfile, ...]:
        settings = self._settings
        enabled = self.enabled
        ollama_chat = tuple(settings.rag_ollama_chat_model_list)
        openrouter_chat = tuple(settings.rag_openrouter_chat_model_list)
        return (
            RagProfile(
                id="ollama-embedding",
                name="Ollama Embeddings",
                capability="embedding",
                provider="ollama",
                models=(settings.rag_ollama_embedding_model,),
                default_model=settings.rag_ollama_embedding_model,
                location="local",
                cost_warning=False,
                usage_note="Processed by the loopback Ollama service.",
                available=enabled,
                embedding_dimensions=settings.rag_embedding_dimensions,
            ),
            RagProfile(
                id="ollama-chat",
                name="Ollama Chat",
                capability="chat",
                provider="ollama",
                models=ollama_chat,
                default_model=ollama_chat[0] if ollama_chat else None,
                location="local",
                cost_warning=False,
                usage_note="Processed by the loopback Ollama service.",
                available=enabled and bool(ollama_chat),
            ),
            RagProfile(
                id="ollama-reranker",
                name="Ollama Embedding Reranker",
                capability="reranking",
                provider="ollama",
                models=(settings.rag_ollama_embedding_model,),
                default_model=settings.rag_ollama_embedding_model,
                location="local",
                cost_warning=False,
                usage_note="Reranks with local embedding similarity.",
                available=enabled,
                embedding_dimensions=settings.rag_embedding_dimensions,
            ),
            RagProfile(
                id="openrouter-chat",
                name="OpenRouter Chat",
                capability="chat",
                provider="openrouter",
                models=openrouter_chat,
                default_model=openrouter_chat[0] if openrouter_chat else None,
                location="remote",
                cost_warning=True,
                usage_note=(
                    "Prompts and retrieved context leave the Novy backend and may incur cost."
                ),
                available=enabled and self._openrouter is not None and bool(openrouter_chat),
            ),
            RagProfile(
                id="postgres-vector",
                name="Novy PostgreSQL Vector Store",
                capability="vector",
                provider="postgresql",
                models=(),
                default_model=None,
                location="backend",
                cost_warning=False,
                usage_note="Project-scoped vectors are stored by the Novy backend.",
                available=enabled,
                embedding_dimensions=settings.rag_embedding_dimensions,
            ),
            RagProfile(
                id="postgres-memory",
                name="Novy PostgreSQL Conversation Memory",
                capability="memory",
                provider="postgresql",
                models=(),
                default_model=None,
                location="backend",
                cost_warning=False,
                usage_note="Bounded conversation messages are stored by the Novy backend.",
                available=enabled,
            ),
        )

    def list_profiles(self, capability: str | None = None) -> tuple[RagProfile, ...]:
        return tuple(
            profile
            for profile in self._build_profiles()
            if capability is None or profile.capability == capability
        )

    def require(self, profile_id: str, capability: str) -> RagProfile:
        self.ensure_enabled()
        profile = next(
            (
                item
                for item in self._build_profiles()
                if item.id == profile_id and item.capability == capability
            ),
            None,
        )
        if profile is None or not profile.available:
            raise RagProfileNotFoundError()
        return profile

    def resolve_model(self, profile_id: str, capability: str, requested: str) -> str:
        profile = self.require(profile_id, capability)
        model = requested.strip() or profile.default_model or ""
        if not model or model not in profile.models:
            raise RagModelNotAllowedError()
        return model

    def embedding_provider(self, profile_id: str) -> RagEmbeddingProvider:
        profile = self.require(profile_id, "embedding")
        if profile.provider != "ollama":
            raise RagProfileNotFoundError()
        return self._ollama

    def reranking_provider(self, profile_id: str) -> RagEmbeddingProvider:
        profile = self.require(profile_id, "reranking")
        if profile.provider != "ollama":
            raise RagProfileNotFoundError()
        return self._ollama

    def chat_provider(self, profile_id: str) -> RagChatProvider:
        profile = self.require(profile_id, "chat")
        if profile.provider == "ollama":
            return self._ollama
        if profile.provider == "openrouter" and self._openrouter is not None:
            return self._openrouter
        raise RagProfileNotFoundError()

    async def aclose(self) -> None:
        await self._ollama.aclose()
        if self._openrouter is not None:
            await self._openrouter.aclose()
