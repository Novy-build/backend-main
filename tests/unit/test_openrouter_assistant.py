from __future__ import annotations

import json

import httpx
import pytest
from app.application.ports.assistant_model import AssistantImage, AssistantMessage
from app.infrastructure.assistant.openrouter import OpenRouterAssistantModel


@pytest.mark.asyncio
async def test_openrouter_pins_model_schema_and_inline_images() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["authorization"] = request.headers.get("authorization")
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok":true}'}}]},
        )

    assistant = OpenRouterAssistantModel(
        api_key="secret-key",
        model="openai/gpt-4.1-mini",
        timeout_seconds=10,
        max_output_tokens=1000,
        image_input=True,
        transport=httpx.MockTransport(handler),
    )
    try:
        result = await assistant.complete(
            [AssistantMessage(role="user", content="Review this")],
            json_mode=True,
            json_schema={"type": "object"},
            images=[
                AssistantImage("mobile.png", "image/png", b"mobile"),
                AssistantImage("desktop.webp", "image/webp", b"desktop"),
            ],
        )
    finally:
        await assistant.aclose()

    assert result == '{"ok":true}'
    assert captured["authorization"] == "Bearer secret-key"
    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert payload["model"] == "openai/gpt-4.1-mini"
    assert "models" not in payload and "route" not in payload
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["messages"][0]["content"][1]["image_url"]["url"].startswith(
        "data:image/png;base64,"
    )
    assert payload["messages"][0]["content"][2]["image_url"]["url"].startswith(
        "data:image/webp;base64,"
    )
