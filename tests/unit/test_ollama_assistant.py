from __future__ import annotations

import json

import httpx
import pytest
from app.application.ports.assistant_model import AssistantImage, AssistantMessage
from app.domain.errors import AssistantProviderUnavailableError
from app.infrastructure.assistant.ollama import OllamaAssistantModel

from tests.assistant_fixtures import task_app_blueprint_json


def model(transport: httpx.AsyncBaseTransport) -> OllamaAssistantModel:
    return OllamaAssistantModel(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b-instruct",
        embedding_model="embeddinggemma-2:270m-q8_0-text",
        timeout_seconds=10,
        context_length=8192,
        max_output_tokens=4096,
        embedding_dimensions=3,
        keep_alive="5m",
        transport=transport,
    )


@pytest.mark.asyncio
async def test_ollama_uses_strict_schema_and_bounded_local_options() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["authorization"] = request.headers.get("authorization")
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": task_app_blueprint_json()}},
        )

    assistant = model(httpx.MockTransport(handler))
    try:
        content = await assistant.complete(
            [AssistantMessage(role="user", content="Build tasks")],
            json_mode=True,
            json_schema={"type": "object"},
        )
    finally:
        await assistant.aclose()

    assert json.loads(content)["version"] == 1
    assert captured["path"] == "/api/chat"
    assert captured["authorization"] is None
    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert payload["model"] == "qwen3:4b-instruct"
    assert payload["format"] == {"type": "object"}
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["options"] == {
        "seed": 0,
        "temperature": 0,
        "num_ctx": 8192,
        "num_predict": 4096,
    }


@pytest.mark.asyncio
async def test_ollama_passes_multiple_images_to_the_selected_vision_model() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": '{"ok":true}'}})

    assistant = OllamaAssistantModel(
        base_url="http://127.0.0.1:11434",
        model="qwen-vl:test",
        embedding_model="embed:test",
        timeout_seconds=10,
        context_length=8192,
        max_output_tokens=1024,
        embedding_dimensions=3,
        keep_alive="5m",
        image_input=True,
        transport=httpx.MockTransport(handler),
    )
    try:
        result = await assistant.complete(
            [AssistantMessage(role="user", content="Build this")],
            json_mode=True,
            images=[
                AssistantImage("mobile.png", "image/png", b"mobile"),
                AssistantImage("desktop.png", "image/png", b"desktop"),
            ],
        )
    finally:
        await assistant.aclose()

    assert result == '{"ok":true}'
    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert len(payload["messages"][0]["images"]) == 2


@pytest.mark.asyncio
async def test_ollama_generates_validated_embedding_dimensions() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert request.url.path == "/api/embed"
        assert payload["dimensions"] == 3
        assert payload["keep_alive"] == 0
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]})

    assistant = model(httpx.MockTransport(handler))
    try:
        embeddings = await assistant.embed(["one", "two"])
    finally:
        await assistant.aclose()

    assert embeddings == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]


@pytest.mark.asyncio
async def test_ollama_sanitizes_provider_failures() -> None:
    assistant = model(
        httpx.MockTransport(lambda request: httpx.Response(500, text="sensitive local response"))
    )
    try:
        with pytest.raises(AssistantProviderUnavailableError) as captured:
            await assistant.complete([], json_mode=True, json_schema={"type": "object"})
    finally:
        await assistant.aclose()

    assert "sensitive local" not in str(captured.value)


@pytest.mark.asyncio
async def test_ollama_capability_probe_checks_model_and_structured_output() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert request.url.path == "/api/tags"
            return httpx.Response(200, json={"models": [{"name": "qwen3:4b-instruct"}]})
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": '{"ok":true}'}},
        )

    assistant = model(httpx.MockTransport(handler))
    try:
        result = await assistant.probe(test_structured_output=True)
    finally:
        await assistant.aclose()

    assert result.provider == "ollama"
    assert result.model_available is True
    assert result.structured_output is True


@pytest.mark.asyncio
async def test_ollama_capability_probe_does_not_generate_when_model_is_missing() -> None:
    requests = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(200, json={"models": []})

    assistant = model(httpx.MockTransport(handler))
    try:
        result = await assistant.probe(test_structured_output=True)
    finally:
        await assistant.aclose()

    assert requests == 1
    assert result.model_available is False
    assert result.structured_output is None
