"""Provider-neutral model boundary for builder assistant proposals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class AssistantMessage:
    role: str
    content: str


@dataclass(frozen=True, slots=True)
class AssistantImage:
    name: str
    mime_type: str
    data: bytes
    role: str = "design-reference"
    order: int = 0
    width: int = 0
    height: int = 0


@dataclass(frozen=True, slots=True)
class AssistantModelCapability:
    id: str
    name: str
    model: str
    available: bool
    image_input: bool
    location: str
    cost_warning: bool
    usage_note: str
    max_images: int = 0


@dataclass(frozen=True, slots=True)
class AssistantCapabilityResult:
    provider: str
    model: str
    model_available: bool
    structured_output: bool | None
    image_input: bool = False
    location: str = "local"
    cost_warning: bool = False
    default_model_id: str | None = None
    models: tuple[AssistantModelCapability, ...] = ()
    max_images: int = 0


class AssistantModel(Protocol):
    async def complete(
        self,
        messages: list[AssistantMessage],
        *,
        json_mode: bool,
        json_schema: dict[str, Any] | None = None,
        variation: int = 0,
        images: list[AssistantImage] | None = None,
        model_id: str | None = None,
    ) -> str: ...

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult: ...


class AssistantEmbeddingModel(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...
