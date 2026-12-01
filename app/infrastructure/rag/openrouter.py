"""Explicit, no-fallback OpenRouter chat adapter for generated-app RAG."""

from __future__ import annotations

import httpx

from app.domain.entities.rag import RagChatResult, RagMessage
from app.domain.errors import RagProviderResponseInvalidError, RagProviderUnavailableError


class OpenRouterRagChatProvider:
    def __init__(
        self,
        *,
        api_key: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url="https://openrouter.ai/api/v1",
            timeout=httpx.Timeout(timeout_seconds),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://novy.app",
                "X-OpenRouter-Title": "Novy Generated Apps",
            },
            transport=transport,
        )

    async def complete(
        self,
        messages: list[RagMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> RagChatResult:
        payload = {
            "model": model,
            "messages": [
                {"role": message.role, "content": message.content} for message in messages
            ],
            "stream": False,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "provider": {
                "allow_fallbacks": False,
                "require_parameters": True,
                "data_collection": "deny",
            },
        }
        try:
            response = await self._client.post("/chat/completions", json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise RagProviderUnavailableError() from exc
        try:
            body = response.json()
        except ValueError as exc:
            raise RagProviderResponseInvalidError() from exc
        if not isinstance(body, dict):
            raise RagProviderResponseInvalidError()
        choices = body.get("choices")
        first = choices[0] if isinstance(choices, list) and choices else None
        if not isinstance(first, dict):
            raise RagProviderResponseInvalidError()
        message = first.get("message") if isinstance(first, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise RagProviderResponseInvalidError()
        usage = body.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        return RagChatResult(
            content=content.strip(),
            finish_reason=str(first.get("finish_reason") or "stop"),
            provider_request_id=str(body.get("id")) if body.get("id") else None,
            input_tokens=_optional_int(usage.get("prompt_tokens")),
            output_tokens=_optional_int(usage.get("completion_tokens")),
        )

    async def aclose(self) -> None:
        await self._client.aclose()


def _optional_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None
