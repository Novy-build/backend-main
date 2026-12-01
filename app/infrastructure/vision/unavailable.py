"""Unavailable Computer Vision provider."""

from __future__ import annotations

from app.application.ports.vision_provider import VisionMedia
from app.domain.errors import VisionProviderUnavailableError


class UnavailableVisionProvider:
    name = "unavailable"

    async def check_liveness(self, media: VisionMedia) -> object:
        del media
        raise VisionProviderUnavailableError()

    async def enroll(self, *, subject_id: str, media: VisionMedia) -> object:
        del subject_id, media
        raise VisionProviderUnavailableError()

    async def verify(
        self,
        *,
        provider_reference: str,
        media: VisionMedia,
        threshold: float,
    ) -> object:
        del provider_reference, media, threshold
        raise VisionProviderUnavailableError()

    async def delete_credential(self, provider_reference: str) -> None:
        del provider_reference
        raise VisionProviderUnavailableError()

    async def aclose(self) -> None:
        return None
