from __future__ import annotations

import json

import httpx
import pytest
from app.application.ports.assistant_model import AssistantImage, AssistantMessage
from app.domain.errors import AssistantProviderQuotaExceededError, AssistantProviderTimeoutError
from app.factory import create_app
from app.infrastructure.assistant.opencode import OpenCodeAssistantModel, OpenCodeModelConfig
from app.infrastructure.config import Settings
from asgi_lifespan import LifespanManager
from pydantic import SecretStr


def model(
    transport: httpx.AsyncBaseTransport, *, require_zero_cost: bool = True
) -> OpenCodeAssistantModel:
    return OpenCodeAssistantModel(
        base_url="http://127.0.0.1:4096",
        username="opencode",
        password="test-password",
        models=(
            OpenCodeModelConfig(
                id="nemotron-super",
                name="Nemotron 3.5 Super VL",
                provider_id="opencode",
                model_id="nemotron-3.5-super-vl-free",
                require_zero_cost=require_zero_cost,
                cost_warning=False,
                usage_note="Free OpenCode quota; remote processing.",
                variant="low",
            ),
            OpenCodeModelConfig(
                id="gpt-6.1-terra",
                name="GPT-6.1 Terra",
                provider_id="openai",
                model_id="gpt-6.1-terra",
                require_zero_cost=False,
                cost_warning=True,
                usage_note="Uses the connected OpenAI account.",
                variant="low",
            ),
        ),
        default_model_id="nemotron-super",
        agent_id="novy-assistant",
        directory=".",
        timeout_seconds=10,
        transport=transport,
    )


@pytest.mark.asyncio
async def test_opencode_uses_restricted_ephemeral_session_and_multiple_images() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/api/session":
            captured["session"] = json.loads(request.content)
            return httpx.Response(200, json={"data": {"id": "ses_test"}})
        if request.method == "POST" and request.url.path.endswith("/prompt"):
            captured["prompt"] = json.loads(request.content)
            return httpx.Response(200, json={"data": {"id": "inbox_1"}})
        if request.method == "POST" and request.url.path.endswith("/wait"):
            return httpx.Response(204)
        if request.method == "GET" and request.url.path.endswith("/message"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "type": "assistant",
                            "content": [{"type": "text", "text": '{"ok":true}'}],
                        }
                    ],
                    "cursor": {},
                },
            )
        if request.method == "DELETE":
            captured["deleted"] = request.url.path
            return httpx.Response(204)
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    assistant = model(httpx.MockTransport(handler))
    try:
        result = await assistant.complete(
            [AssistantMessage(role="system", content="Return JSON")],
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
    session = captured["session"]
    assert isinstance(session, dict)
    assert session["agent"] == "novy-assistant"
    assert session["model"] == {
        "providerID": "opencode",
        "id": "nemotron-3.5-super-vl-free",
        "variant": "low",
    }
    assert session["permissions"] == [{"action": "*", "resource": "*", "effect": "deny"}]
    prompt = captured["prompt"]
    assert isinstance(prompt, dict)
    assert prompt["files"][0]["uri"].startswith("data:image/png;base64,")
    assert prompt["files"][1]["uri"].startswith("data:image/webp;base64,")
    assert [item["name"] for item in prompt["files"]] == ["mobile.png", "desktop.webp"]
    assert captured["deleted"] == "/api/session/ses_test"


@pytest.mark.asyncio
async def test_opencode_probe_requires_enabled_zero_cost_vision_model() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/info":
            return httpx.Response(200, json={"version": "2.2.5"})
        if request.url.path == "/api/model":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "providerID": "opencode",
                            "id": "nemotron-3.5-super-vl-free",
                            "enabled": True,
                            "capabilities": {"input": ["text", "image"]},
                            "cost": [{"input": 0, "output": 0}],
                        },
                        {
                            "providerID": "openai",
                            "id": "gpt-6.1-terra",
                            "name": "GPT-6.1 Terra",
                            "enabled": True,
                            "type": "chat",
                            "capabilities": {"input": ["text", "image", "pdf"]},
                            "cost": [],
                        },
                    ]
                },
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    assistant = model(httpx.MockTransport(handler))
    try:
        result = await assistant.probe(test_structured_output=False)
    finally:
        await assistant.aclose()

    assert result.provider == "opencode"
    assert result.model_available is True
    assert result.image_input is True
    assert result.cost_warning is False
    assert result.default_model_id == "nemotron-super"
    assert [(item.id, item.available) for item in result.models] == [
        ("nemotron-super", True),
        ("gpt-6.1-terra", True),
    ]
    assert result.models[1].cost_warning is True


@pytest.mark.asyncio
async def test_opencode_uses_explicit_allowlisted_openai_model() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/api/session":
            captured["session"] = json.loads(request.content)
            return httpx.Response(200, json={"data": {"id": "ses_terra"}})
        if request.method == "POST" and request.url.path.endswith("/prompt"):
            return httpx.Response(200, json={"data": {"id": "inbox_1"}})
        if request.method == "POST" and request.url.path.endswith("/wait"):
            return httpx.Response(204)
        if request.method == "GET" and request.url.path.endswith("/message"):
            return httpx.Response(
                200,
                json={"data": [{"type": "assistant", "content": [{"type": "text", "text": "{}"}]}]},
            )
        if request.method == "DELETE":
            return httpx.Response(204)
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    assistant = model(httpx.MockTransport(handler))
    try:
        await assistant.complete(
            [AssistantMessage(role="user", content="Return JSON")],
            json_mode=True,
            model_id="gpt-6.1-terra",
        )
    finally:
        await assistant.aclose()

    session = captured["session"]
    assert isinstance(session, dict)
    assert session["model"] == {
        "providerID": "openai",
        "id": "gpt-6.1-terra",
        "variant": "low",
    }
    assert session["permissions"] == [{"action": "*", "resource": "*", "effect": "deny"}]


@pytest.mark.asyncio
async def test_opencode_maps_free_limit_to_quota_error() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/api/session":
            return httpx.Response(200, json={"data": {"id": "ses_quota"}})
        if request.method == "POST":
            return httpx.Response(204)
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "type": "assistant",
                            "content": [],
                            "error": {
                                "type": "provider.free-limit",
                                "status": 429,
                                "retryAfterMs": 61_001,
                            },
                        }
                    ]
                },
            )
        if request.method == "DELETE":
            return httpx.Response(204)
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    assistant = model(httpx.MockTransport(handler))
    try:
        with pytest.raises(AssistantProviderQuotaExceededError) as exc_info:
            await assistant.complete(
                [AssistantMessage(role="user", content="Return JSON")],
                json_mode=True,
            )
    finally:
        await assistant.aclose()

    assert exc_info.value.details == {"retryAfterSeconds": 62}


@pytest.mark.asyncio
async def test_opencode_maps_http_timeout_separately() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow model", request=request)

    assistant = model(httpx.MockTransport(handler))
    try:
        with pytest.raises(AssistantProviderTimeoutError):
            await assistant.complete(
                [AssistantMessage(role="user", content="Return JSON")],
                json_mode=True,
            )
    finally:
        await assistant.aclose()


@pytest.mark.asyncio
async def test_factory_defaults_opencode_to_gpt_terra(
    test_settings: Settings,
    engine: object,
    session_factory: object,
    fake_auth_provider: object,
) -> None:
    settings = test_settings.model_copy(
        update={
            "assistant_mode": "local",
            "assistant_provider": "opencode",
            "assistant_enabled_providers": "opencode",
            "opencode_password": SecretStr("test-password"),
        }
    )
    app = create_app(
        settings=settings,
        auth_provider=fake_auth_provider,  # type: ignore[arg-type]
        engine=engine,  # type: ignore[arg-type]
        session_factory=session_factory,  # type: ignore[arg-type]
    )

    async with LifespanManager(app):
        assistant = app.state.assistant_models["opencode"]
        assert isinstance(assistant, OpenCodeAssistantModel)
        assert assistant.default_model_id == "gpt-6.1-terra"
        assert assistant.default_model.variant == "high"
