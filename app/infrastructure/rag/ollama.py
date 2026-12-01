"""Loopback-only Ollama adapter for generated-application RAG."""

from __future__ import annotations

import math
from typing import Any

import httpx

from app.domain.entities.rag import RagChatResult, RagMessage
from app.domain.errors import (
    RagEmbeddingInvalidError,
    RagProviderResponseInvalidError,
    RagProviderUnavailableError,
)


class OllamaRagProvider:
    def __init__(
        self,
        *,
        base_url: str,
        embedding_dimensions: int,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._embedding_dimensions = embedding_dimensions
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            transport=transport,
        )

    async def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        if not texts:
            return []
        response = await self._request(
            "/api/embed",
            {
                "model": model,
                "input": texts,
                "truncate": False,
                "dimensions": self._embedding_dimensions,
                "keep_alive": "5m",
            },
        )
        raw = response.get("embeddings")
        if not isinstance(raw, list) or len(raw) != len(texts):
            raise RagEmbeddingInvalidError()
        result: list[list[float]] = []
        for vector in raw:
            if not isinstance(vector, list) or len(vector) != self._embedding_dimensions:
                raise RagEmbeddingInvalidError()
            if not all(
                isinstance(value, int | float) and not isinstance(value, bool) for value in vector
            ):
                raise RagEmbeddingInvalidError()
            parsed = [float(value) for value in vector]
            if not all(math.isfinite(value) for value in parsed):
                raise RagEmbeddingInvalidError()
            result.append(parsed)
        return result

    async def complete(
        self,
        messages: list[RagMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> RagChatResult:
        body = await self._request(
            "/api/chat",
            {
                "model": model,
                "messages": [
                    {"role": message.role, "content": message.content} for message in messages
                ],
                "stream": False,
                "think": False,
                "options": {"temperature": temperature, "num_predict": max_tokens},
            },
        )
        message = body.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise RagProviderResponseInvalidError()
        return RagChatResult(
            content=content.strip(),
            finish_reason=str(body.get("done_reason") or "stop"),
            input_tokens=_optional_int(body.get("prompt_eval_count")),
            output_tokens=_optional_int(body.get("eval_count")),
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._client.post(path, json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise RagProviderUnavailableError() from exc
        try:
            body = response.json()
        except ValueError as exc:
            raise RagProviderResponseInvalidError() from exc
        if not isinstance(body, dict):
            raise RagProviderResponseInvalidError()
        return body


def _optional_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None
