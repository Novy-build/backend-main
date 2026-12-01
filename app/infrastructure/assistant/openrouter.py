"""Optional direct OpenRouter adapter with pinned-model, no-fallback requests."""

from __future__ import annotations

import base64
from typing import Any

import httpx

from app.application.ports.assistant_model import (
    AssistantCapabilityResult,
    AssistantImage,
    AssistantMessage,
)
from app.domain.errors import (
    AssistantProviderTimeoutError,
    AssistantProviderUnavailableError,
    InvalidAssistantResponseError,
    ValidationError,
)


class OpenRouterAssistantModel:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_output_tokens: int,
        image_input: bool,
        max_images: int = 6,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._model = model
        self._image_input = image_input
        self._max_images = max_images if image_input else 0
        self._max_output_tokens = max_output_tokens
        self._client = httpx.AsyncClient(
            base_url="https://openrouter.ai/api/v1",
            timeout=httpx.Timeout(timeout_seconds),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://novy.app",
                "X-OpenRouter-Title": "Novy",
            },
            transport=transport,
        )

    async def complete(
        self,
        messages: list[AssistantMessage],
        *,
        json_mode: bool,
        json_schema: dict[str, Any] | None = None,
        variation: int = 0,
        images: list[AssistantImage] | None = None,
        model_id: str | None = None,
    ) -> str:
        del model_id
        if images and not self._image_input:
            raise ValidationError(
                "The selected OpenRouter model does not support image input."
            )
        if images and len(images) > self._max_images:
            raise ValidationError(
                f"The selected OpenRouter model supports at most {self._max_images} images."
            )
        request_messages: list[dict[str, Any]] = [
            {"role": message.role, "content": message.content} for message in messages
        ]
        if images:
            for message in reversed(request_messages):
                if message["role"] != "user":
                    continue
                text = str(message["content"])
                message["content"] = [
                    {"type": "text", "text": text},
                    *[
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": (
                                    f"data:{image.mime_type};base64,"
                                    f"{base64.b64encode(image.data).decode('ascii')}"
                                )
                            },
                        }
                        for image in images
                    ],
                ]
                break
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": request_messages,
            "stream": False,
            "temperature": 0 if variation == 0 else 0.3,
            "seed": variation,
            "max_tokens": self._max_output_tokens,
        }
        if json_mode:
            payload["response_format"] = (
                {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "novy_assistant_response",
                        "strict": True,
                        "schema": json_schema,
                    },
                }
                if json_schema is not None
                else {"type": "json_object"}
            )
        response = await self._request("POST", "/chat/completions", json=payload)
        body = _json_object(response)
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise InvalidAssistantResponseError()
        message = choices[0].get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise InvalidAssistantResponseError()
        return content.strip()

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        try:
            response = await self._request("GET", "/models")
        except AssistantProviderUnavailableError:
            return AssistantCapabilityResult(
                provider="openrouter",
                model=self._model,
                model_available=False,
                structured_output=None,
                image_input=self._image_input,
                location="remote",
                cost_warning=True,
                max_images=self._max_images,
            )
        data = _json_object(response).get("data")
        available = any(
            isinstance(item, dict) and item.get("id") == self._model
            for item in (data if isinstance(data, list) else [])
        )
        structured: bool | None = None
        if available and test_structured_output:
            try:
                structured = (
                    await self.complete(
                        [AssistantMessage(role="user", content='Return {"ok":true}.')],
                        json_mode=True,
                        json_schema={
                            "type": "object",
                            "properties": {"ok": {"type": "boolean", "const": True}},
                            "required": ["ok"],
                            "additionalProperties": False,
                        },
                    )
                ).strip() == '{"ok":true}'
            except (AssistantProviderUnavailableError, InvalidAssistantResponseError):
                structured = False
        return AssistantCapabilityResult(
            provider="openrouter",
            model=self._model,
            model_available=available,
            structured_output=structured,
            image_input=self._image_input,
            location="remote",
            cost_warning=True,
            max_images=self._max_images,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(
        self, method: str, path: str, *, json: dict[str, Any] | None = None
    ) -> httpx.Response:
        try:
            response = await self._client.request(method, path, json=json)
            response.raise_for_status()
            return response
        except httpx.TimeoutException as exc:
            raise AssistantProviderTimeoutError() from exc
        except httpx.HTTPError as exc:
            raise AssistantProviderUnavailableError() from exc


def _json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError as exc:
        raise InvalidAssistantResponseError() from exc
    if not isinstance(body, dict):
        raise InvalidAssistantResponseError()
    return body
