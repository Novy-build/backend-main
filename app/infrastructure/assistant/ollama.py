"""Loopback-only Ollama adapter for local structured generation and embeddings."""

from __future__ import annotations

import asyncio
import base64
import json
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


class OllamaAssistantModel:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        embedding_model: str,
        timeout_seconds: float,
        context_length: int,
        max_output_tokens: int,
        embedding_dimensions: int,
        keep_alive: str,
        image_input: bool = False,
        max_images: int = 6,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._model = model
        self._embedding_model = embedding_model
        self._context_length = context_length
        self._max_output_tokens = max_output_tokens
        self._embedding_dimensions = embedding_dimensions
        self._keep_alive = keep_alive
        self._image_input = image_input
        self._max_images = max_images if image_input else 0
        self._operation_lock = asyncio.Lock()
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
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
                "The selected Ollama model does not support image input."
            )
        if images and len(images) > self._max_images:
            raise ValidationError(
                f"The selected Ollama model supports at most {self._max_images} images."
            )
        payload_messages: list[dict[str, Any]] = [
            {"role": message.role, "content": message.content} for message in messages
        ]
        if images:
            for prompt_message in reversed(payload_messages):
                if prompt_message["role"] == "user":
                    prompt_message["images"] = [
                        base64.b64encode(image.data).decode("ascii") for image in images
                    ]
                    break
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": payload_messages,
            "stream": False,
            "think": False,
            "keep_alive": self._keep_alive,
            "options": {
                "seed": variation,
                "temperature": 0 if variation == 0 else 0.3,
                "num_ctx": self._context_length,
                "num_predict": self._max_output_tokens,
            },
        }
        if json_mode:
            payload["format"] = json_schema if json_schema is not None else "json"
        async with self._operation_lock:
            response = await self._request("POST", "/api/chat", json=payload)
        body = _json_object(response)
        response_message = body.get("message")
        if not isinstance(response_message, dict):
            raise InvalidAssistantResponseError()
        content = response_message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise InvalidAssistantResponseError()
        return content.strip()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        payload = {
            "model": self._embedding_model,
            "input": texts,
            "truncate": False,
            "dimensions": self._embedding_dimensions,
            "keep_alive": 0,
        }
        async with self._operation_lock:
            response = await self._request("POST", "/api/embed", json=payload)
        body = _json_object(response)
        raw_embeddings = body.get("embeddings")
        if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(texts):
            raise InvalidAssistantResponseError()
        embeddings: list[list[float]] = []
        for raw_embedding in raw_embeddings:
            if (
                not isinstance(raw_embedding, list)
                or len(raw_embedding) != self._embedding_dimensions
            ):
                raise InvalidAssistantResponseError()
            if not all(isinstance(value, int | float) for value in raw_embedding):
                raise InvalidAssistantResponseError()
            embeddings.append([float(value) for value in raw_embedding])
        return embeddings

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        try:
            response = await self._request("GET", "/api/tags")
        except AssistantProviderUnavailableError:
            return AssistantCapabilityResult(
                provider="ollama",
                model=self._model,
                model_available=False,
                structured_output=None,
                image_input=self._image_input,
                location="local",
                cost_warning=False,
                max_images=self._max_images,
            )
        body = _json_object(response)
        raw_models = body.get("models")
        names = (
            {item.get("name") for item in raw_models if isinstance(item, dict)}
            if isinstance(raw_models, list)
            else set()
        )
        model_available = self._model in names
        structured_output: bool | None = None
        if test_structured_output and model_available:
            try:
                content = await self.complete(
                    [
                        AssistantMessage(
                            role="user",
                            content='Return exactly one JSON object: {"ok":true}',
                        )
                    ],
                    json_mode=True,
                    json_schema={
                        "type": "object",
                        "properties": {"ok": {"type": "boolean", "const": True}},
                        "required": ["ok"],
                        "additionalProperties": False,
                    },
                )
                structured_output = json.loads(content) == {"ok": True}
            except (
                AssistantProviderUnavailableError,
                InvalidAssistantResponseError,
                json.JSONDecodeError,
            ):
                structured_output = False
        return AssistantCapabilityResult(
            provider="ollama",
            model=self._model,
            model_available=model_available,
            structured_output=structured_output,
            image_input=self._image_input,
            location="local",
            cost_warning=False,
            max_images=self._max_images,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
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
