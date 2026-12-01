"""Provider adapter coverage for generated-application RAG."""

from __future__ import annotations

import json

import httpx
import pytest
from app.domain.entities.rag import RagMessage
from app.domain.errors import (
    RagEmbeddingInvalidError,
    RagModelNotAllowedError,
    RagNotConfiguredError,
    RagProfileNotFoundError,
    RagProviderResponseInvalidError,
    RagProviderUnavailableError,
)
from app.infrastructure.config import Settings
from app.infrastructure.rag.ollama import OllamaRagProvider
from app.infrastructure.rag.openrouter import OpenRouterRagChatProvider
from app.infrastructure.rag.profiles import ConfiguredRagProfileRegistry
from pydantic import SecretStr


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "environment": "test",
        "rag_mode": "development",
        "rag_ollama_base_url": "http://127.0.0.1:11434",
        "rag_ollama_embedding_model": "embedding-test",
        "rag_ollama_chat_models": "chat-test",
        "rag_embedding_dimensions": 256,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


@pytest.mark.unit
async def test_ollama_adapter_returns_validated_embeddings() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        body = json.loads(request.content)
        assert body["model"] == "embedding-test"
        assert body["dimensions"] == 4
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3, 0.4]]})

    provider = OllamaRagProvider(
        base_url="http://127.0.0.1:11434",
        embedding_dimensions=4,
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )

    vectors = await provider.embed(["alpha"], model="embedding-test")

    assert vectors == [[0.1, 0.2, 0.3, 0.4]]


@pytest.mark.unit
async def test_ollama_adapter_rejects_wrong_dimensions() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})

    provider = OllamaRagProvider(
        base_url="http://127.0.0.1:11434",
        embedding_dimensions=4,
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RagEmbeddingInvalidError):
        await provider.embed(["alpha"], model="embedding-test")


@pytest.mark.unit
async def test_ollama_adapter_rejects_non_finite_vectors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3, "x"]]})

    provider = OllamaRagProvider(
        base_url="http://127.0.0.1:11434",
        embedding_dimensions=4,
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RagEmbeddingInvalidError):
        await provider.embed(["alpha"], model="embedding-test")


@pytest.mark.unit
async def test_ollama_adapter_reports_upstream_failures_without_bodies() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(500, json={"error": "secret provider detail"})

    provider = OllamaRagProvider(
        base_url="http://127.0.0.1:11434",
        embedding_dimensions=4,
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RagProviderUnavailableError) as raised:
        await provider.embed(["alpha"], model="embedding-test")

    assert "secret provider detail" not in str(raised.value)


@pytest.mark.unit
async def test_ollama_adapter_returns_chat_content() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": "Grounded"},
                "done_reason": "stop",
                "prompt_eval_count": 12,
                "eval_count": 4,
            },
        )

    provider = OllamaRagProvider(
        base_url="http://127.0.0.1:11434",
        embedding_dimensions=4,
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )

    result = await provider.complete(
        [RagMessage(role="user", content="Question")],
        model="chat-test",
        temperature=0.2,
        max_tokens=100,
    )

    assert result.content == "Grounded"
    assert result.input_tokens == 12
    assert result.output_tokens == 4


@pytest.mark.unit
async def test_openrouter_adapter_disables_fallbacks_and_data_collection() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        captured["authorization"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json={
                "id": "gen_1",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "Remote answer"},
                    }
                ],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3},
            },
        )

    provider = OpenRouterRagChatProvider(
        api_key="secret-key",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )

    result = await provider.complete(
        [RagMessage(role="user", content="Question")],
        model="openai/gpt-4o",
        temperature=0.1,
        max_tokens=64,
    )

    body = captured["body"]
    assert isinstance(body, dict)
    assert body["model"] == "openai/gpt-4o"
    assert body["provider"] == {
        "allow_fallbacks": False,
        "require_parameters": True,
        "data_collection": "deny",
    }
    assert captured["authorization"] == "Bearer secret-key"
    assert result.content == "Remote answer"
    assert result.provider_request_id == "gen_1"


@pytest.mark.unit
async def test_openrouter_adapter_rejects_an_empty_completion() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": ""}}]},
        )

    provider = OpenRouterRagChatProvider(
        api_key="secret-key",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RagProviderResponseInvalidError):
        await provider.complete(
            [RagMessage(role="user", content="Question")],
            model="openai/gpt-4o",
            temperature=0.1,
            max_tokens=64,
        )


@pytest.mark.unit
async def test_profile_registry_fails_closed_when_rag_is_disabled() -> None:
    registry = ConfiguredRagProfileRegistry(_settings(rag_mode="disabled"))

    with pytest.raises(RagNotConfiguredError):
        registry.require("ollama-embedding", "embedding")


@pytest.mark.unit
async def test_profile_registry_rejects_unknown_profiles_and_models() -> None:
    registry = ConfiguredRagProfileRegistry(_settings())

    with pytest.raises(RagProfileNotFoundError):
        registry.require("unknown-profile", "embedding")

    with pytest.raises(RagModelNotAllowedError):
        registry.resolve_model("ollama-embedding", "embedding", "not-allowed")


@pytest.mark.unit
async def test_profile_registry_exposes_locality_and_cost_warnings() -> None:
    registry = ConfiguredRagProfileRegistry(
        _settings(
            rag_openrouter_api_key=SecretStr("key"),
            rag_openrouter_chat_models="openai/gpt-4o",
        )
    )

    profiles = registry.list_profiles()
    by_id = {profile.id: profile for profile in profiles}

    assert by_id["ollama-chat"].location == "local"
    assert by_id["ollama-chat"].cost_warning is False
    assert by_id["openrouter-chat"].location == "remote"
    assert by_id["openrouter-chat"].cost_warning is True
    assert by_id["openrouter-chat"].available is True
    assert by_id["postgres-vector"].location == "backend"


@pytest.mark.unit
async def test_profile_registry_keeps_openrouter_unavailable_without_a_key() -> None:
    registry = ConfiguredRagProfileRegistry(_settings(rag_openrouter_chat_models="openai/gpt-4o"))

    profile = next(item for item in registry.list_profiles() if item.id == "openrouter-chat")
    assert profile.available is False

    with pytest.raises(RagProfileNotFoundError):
        registry.require("openrouter-chat", "chat")
