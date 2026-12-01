"""Fail-closed assistant adapter used when live mode is disabled."""

from __future__ import annotations

from typing import Any

from app.application.ports.assistant_model import (
    AssistantCapabilityResult,
    AssistantImage,
    AssistantMessage,
)
from app.domain.errors import AssistantNotConfiguredError


class UnavailableAssistantModel:
    def __init__(
        self,
        *,
        provider: str = "unavailable",
        model: str = "",
        image_input: bool = False,
        location: str = "remote",
        cost_warning: bool = False,
        max_images: int = 6,
    ) -> None:
        self._provider = provider
        self._model = model
        self._image_input = image_input
        self._location = location
        self._cost_warning = cost_warning
        self._max_images = max_images if image_input else 0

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
        del messages, json_mode, json_schema, variation, images, model_id
        raise AssistantNotConfiguredError()

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        del test_structured_output
        return AssistantCapabilityResult(
            provider=self._provider,
            model=self._model,
            model_available=False,
            structured_output=None,
            image_input=self._image_input,
            location=self._location,
            cost_warning=self._cost_warning,
            max_images=self._max_images,
        )
