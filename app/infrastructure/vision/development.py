"""Deterministic development-only biometric adapter.

This adapter is deliberately rejected by production configuration. It exists
to exercise protected contracts without claiming real liveness or matching.
"""

from __future__ import annotations

import hashlib

from app.application.ports.vision_provider import (
    EnrollmentResult,
    LivenessResult,
    VerificationResult,
    VisionMedia,
)


class DevelopmentVisionProvider:
    name = "development"

    async def check_liveness(self, media: VisionMedia) -> LivenessResult:
        return LivenessResult(
            is_live=bool(media.content),
            confidence=0.99 if media.content else 0.0,
            reason="development_simulation",
        )

    async def enroll(self, *, subject_id: str, media: VisionMedia) -> EnrollmentResult:
        del subject_id
        digest = hashlib.sha256(media.content).hexdigest()
        return EnrollmentResult(provider_reference=f"dev:{digest}", quality_score=0.95)

    async def verify(
        self,
        *,
        provider_reference: str,
        media: VisionMedia,
        threshold: float,
    ) -> VerificationResult:
        del threshold
        expected = provider_reference.removeprefix("dev:")
        media_digest = hashlib.sha256(media.content).hexdigest()
        verified = expected == media_digest
        return VerificationResult(
            verified=verified,
            confidence=0.98 if verified else 0.0,
            reason="development_simulation" if verified else "not_matched",
        )

    async def delete_credential(self, provider_reference: str) -> None:
        del provider_reference

    async def aclose(self) -> None:
        return None
