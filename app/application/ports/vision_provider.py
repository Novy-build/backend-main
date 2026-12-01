"""Provider-neutral protected biometric processing boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class VisionMedia:
    content: bytes
    content_type: str


@dataclass(frozen=True, slots=True)
class LivenessResult:
    is_live: bool
    confidence: float
    reason: str


@dataclass(frozen=True, slots=True)
class EnrollmentResult:
    provider_reference: str
    quality_score: float


@dataclass(frozen=True, slots=True)
class VerificationResult:
    verified: bool
    confidence: float
    reason: str


class VisionProvider(Protocol):
    name: str

    async def check_liveness(self, media: VisionMedia) -> LivenessResult: ...

    async def enroll(self, *, subject_id: str, media: VisionMedia) -> EnrollmentResult: ...

    async def verify(
        self,
        *,
        provider_reference: str,
        media: VisionMedia,
        threshold: float,
    ) -> VerificationResult: ...

    async def delete_credential(self, provider_reference: str) -> None: ...

    async def aclose(self) -> None: ...
