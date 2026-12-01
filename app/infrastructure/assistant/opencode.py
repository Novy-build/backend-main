"""OpenCode V2 session adapter for restricted Novy assistant generation."""

from __future__ import annotations

import asyncio
import base64
import json
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.application.ports.assistant_model import (
    AssistantCapabilityResult,
    AssistantImage,
    AssistantMessage,
    AssistantModelCapability,
)
from app.domain.errors import (
    AssistantProviderQuotaExceededError,
    AssistantProviderTimeoutError,
    AssistantProviderUnavailableError,
    InvalidAssistantResponseError,
    ValidationError,
)


@dataclass(frozen=True, slots=True)
class OpenCodeModelConfig:
    id: str
    name: str
    provider_id: str
    model_id: str
    require_zero_cost: bool
    cost_warning: bool
    usage_note: str
    variant: str | None = None
    image_input: bool = True
    max_images: int = 6


class OpenCodeAssistantModel:
    def __init__(
        self,
        *,
        base_url: str,
        username: str,
        password: str,
        models: tuple[OpenCodeModelConfig, ...],
        default_model_id: str,
        agent_id: str,
        directory: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._models = {model.id: model for model in models}
        if default_model_id not in self._models:
            raise ValueError("The default OpenCode model must be in the model allowlist.")
        self._default_model_id = default_model_id
        self._agent_id = agent_id
        self._directory = str(Path(directory).resolve())
        self._operation_lock = asyncio.Lock()
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            auth=httpx.BasicAuth(username, password),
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
        selected_model = self._selected_model(model_id)
        if images and not selected_model.image_input:
            raise ValidationError("The selected assistant model does not support image input.")
        if images and len(images) > selected_model.max_images:
            raise ValidationError(
                f"The selected assistant model supports at most {selected_model.max_images} images."
            )
        prompt = _prompt_text(messages, json_mode=json_mode, json_schema=json_schema)
        files = [
            {
                "uri": (
                    f"data:{image.mime_type};base64,{base64.b64encode(image.data).decode('ascii')}"
                ),
                "name": image.name,
            }
            for image in (images or [])
        ]
        del variation
        async with self._operation_lock:
            session_id: str | None = None
            try:
                created = _json_object(
                    await self._request(
                        "POST",
                        "/api/session",
                        json={
                            "title": "Novy assistant request",
                            "agent": self._agent_id,
                            "model": {
                                "providerID": selected_model.provider_id,
                                "id": selected_model.model_id,
                                **(
                                    {"variant": selected_model.variant}
                                    if selected_model.variant is not None
                                    else {}
                                ),
                            },
                            "location": {"directory": self._directory},
                            "permissions": [{"action": "*", "resource": "*", "effect": "deny"}],
                        },
                    )
                )
                data = created.get("data")
                session_id = data.get("id") if isinstance(data, dict) else None
                if not isinstance(session_id, str):
                    raise InvalidAssistantResponseError()
                await self._request(
                    "POST",
                    f"/api/session/{session_id}/prompt",
                    json={"text": prompt, "files": files, "resume": True},
                )
                await self._request("POST", f"/api/experimental/session/{session_id}/wait")
                response = await self._request(
                    "GET",
                    f"/api/session/{session_id}/message",
                    params={"type": "assistant", "order": "desc", "limit": "1"},
                )
                return _assistant_text(_json_object(response))
            finally:
                if session_id is not None:
                    with suppress(AssistantProviderUnavailableError):
                        await self._request("DELETE", f"/api/session/{session_id}")

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        default_model = self._models[self._default_model_id]
        try:
            await self._request("GET", "/api/info")
            body = _json_object(await self._request("GET", "/api/model"))
        except AssistantProviderUnavailableError:
            return AssistantCapabilityResult(
                provider="opencode",
                model=f"{default_model.provider_id}/{default_model.model_id}",
                model_available=False,
                structured_output=None,
                image_input=default_model.image_input,
                location="remote",
                cost_warning=default_model.cost_warning,
                default_model_id=self._default_model_id,
                models=tuple(_unavailable_capability(model) for model in self._models.values()),
                max_images=default_model.max_images if default_model.image_input else 0,
            )
        raw_models = body.get("data")
        catalog = raw_models if isinstance(raw_models, list) else []
        model_capabilities = tuple(
            _model_capability(model, catalog) for model in self._models.values()
        )
        selected = next(model for model in model_capabilities if model.id == self._default_model_id)
        structured: bool | None = None
        if selected.available and test_structured_output:
            try:
                structured = json.loads(
                    await self.complete(
                        [AssistantMessage(role="user", content='Return exactly {"ok":true}.')],
                        json_mode=True,
                        json_schema={
                            "type": "object",
                            "properties": {"ok": {"type": "boolean", "const": True}},
                            "required": ["ok"],
                            "additionalProperties": False,
                        },
                        model_id=self._default_model_id,
                    )
                ) == {"ok": True}
            except (
                AssistantProviderQuotaExceededError,
                AssistantProviderUnavailableError,
                InvalidAssistantResponseError,
                ValueError,
            ):
                structured = False
        return AssistantCapabilityResult(
            provider="opencode",
            model=selected.model,
            model_available=selected.available,
            structured_output=structured,
            image_input=selected.image_input,
            location="remote",
            cost_warning=selected.cost_warning,
            default_model_id=self._default_model_id,
            models=model_capabilities,
            max_images=selected.max_images,
        )

    @property
    def default_model_id(self) -> str:
        return self._default_model_id

    @property
    def default_model(self) -> OpenCodeModelConfig:
        return self._models[self._default_model_id]

    def _selected_model(self, model_id: str | None) -> OpenCodeModelConfig:
        selected = self._models.get(model_id or self._default_model_id)
        if selected is None:
            raise ValidationError("The selected assistant model is not allowed.")
        return selected

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            response = await self._client.request(method, path, json=json, params=params)
            response.raise_for_status()
            return response
        except httpx.TimeoutException as exc:
            raise AssistantProviderTimeoutError() from exc
        except httpx.HTTPError as exc:
            raise AssistantProviderUnavailableError() from exc


def _prompt_text(
    messages: list[AssistantMessage], *, json_mode: bool, json_schema: dict[str, Any] | None
) -> str:
    sections = [f"<{message.role}>\n{message.content}\n</{message.role}>" for message in messages]
    if json_mode:
        sections.append("Return only one JSON object with no Markdown code fence.")
    if json_schema is not None:
        sections.append(
            "The JSON must validate against this schema:\n"
            + json.dumps(json_schema, ensure_ascii=True, separators=(",", ":"))
        )
    return "\n\n".join(sections)


def _assistant_text(body: dict[str, Any]) -> str:
    data = body.get("data")
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise InvalidAssistantResponseError()
    message = data[0]
    error = message.get("error")
    if isinstance(error, dict) and (
        error.get("status") == 429 or error.get("type") == "provider.free-limit"
    ):
        details: dict[str, int] = {}
        retry_after_ms = error.get("retryAfterMs")
        if isinstance(retry_after_ms, int) and retry_after_ms >= 0:
            details["retryAfterSeconds"] = (retry_after_ms + 999) // 1000
        raise AssistantProviderQuotaExceededError(details=details or None)
    if error is not None:
        raise AssistantProviderUnavailableError()
    content = message.get("content")
    if not isinstance(content, list):
        raise InvalidAssistantResponseError()
    text = "".join(
        part.get("text", "")
        for part in content
        if isinstance(part, dict) and part.get("type") == "text"
    ).strip()
    if not text:
        raise InvalidAssistantResponseError()
    return text


def _model_capability(
    configured: OpenCodeModelConfig, catalog: list[Any]
) -> AssistantModelCapability:
    selected = next(
        (
            item
            for item in catalog
            if isinstance(item, dict)
            and item.get("providerID") == configured.provider_id
            and item.get("id") == configured.model_id
            and item.get("enabled") is True
            and item.get("type", "chat") == "chat"
        ),
        None,
    )
    image_input = False
    zero_cost = True
    if selected is not None:
        capabilities = selected.get("capabilities")
        inputs = capabilities.get("input") if isinstance(capabilities, dict) else []
        image_input = isinstance(inputs, list) and "image" in inputs
        costs = selected.get("cost")
        if isinstance(costs, list):
            zero_cost = all(
                isinstance(cost, dict) and cost.get("input", 0) == 0 and cost.get("output", 0) == 0
                for cost in costs
            )
    return AssistantModelCapability(
        id=configured.id,
        name=configured.name,
        model=f"{configured.provider_id}/{configured.model_id}",
        available=selected is not None and (zero_cost or not configured.require_zero_cost),
        image_input=image_input,
        location="remote",
        cost_warning=configured.cost_warning,
        usage_note=configured.usage_note,
        max_images=configured.max_images if image_input else 0,
    )


def _unavailable_capability(configured: OpenCodeModelConfig) -> AssistantModelCapability:
    return AssistantModelCapability(
        id=configured.id,
        name=configured.name,
        model=f"{configured.provider_id}/{configured.model_id}",
        available=False,
        image_input=configured.image_input,
        location="remote",
        cost_warning=configured.cost_warning,
        usage_note=configured.usage_note,
        max_images=configured.max_images if configured.image_input else 0,
    )


def _json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError as exc:
        raise InvalidAssistantResponseError() from exc
    if not isinstance(body, dict):
        raise InvalidAssistantResponseError()
    return body
