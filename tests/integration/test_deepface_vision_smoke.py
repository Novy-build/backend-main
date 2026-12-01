from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from app.application.ports.vision_provider import VisionMedia
from app.infrastructure.vision.deepface import (
    DeepFaceVisionProvider,
    InstalledDeepFaceEngine,
    VisionTemplateCipher,
)

MODEL_HOME = os.getenv("NOVY_TEST_VISION_MODEL_HOME")
SAMPLE_IMAGE = os.getenv("NOVY_TEST_VISION_SAMPLE_IMAGE")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not MODEL_HOME or not SAMPLE_IMAGE,
        reason=(
            "Set NOVY_TEST_VISION_MODEL_HOME and NOVY_TEST_VISION_SAMPLE_IMAGE to run the "
            "developer-only local-model smoke test."
        ),
    ),
]


async def test_real_models_create_and_compare_an_encrypted_template() -> None:
    assert MODEL_HOME is not None
    assert SAMPLE_IMAGE is not None
    provider = DeepFaceVisionProvider(
        cipher=VisionTemplateCipher(b"k" * 32),
        liveness_threshold=0.0,
        inference_concurrency=1,
        engine=InstalledDeepFaceEngine(
            model_home=Path(MODEL_HOME),
            detector="opencv",
            max_media_bytes=5_242_880,
            max_image_pixels=12_000_000,
            min_face_ratio=0.01,
            min_detector_confidence=0.0,
        ),
    )
    sample_path = Path(SAMPLE_IMAGE)
    media = VisionMedia(await asyncio.to_thread(sample_path.read_bytes), "image/jpeg")

    enrollment = await provider.enroll(subject_id="local-smoke", media=media)
    verification = await provider.verify(
        provider_reference=enrollment.provider_reference,
        media=media,
        threshold=0.99,
    )

    assert enrollment.provider_reference.startswith("deepface:v1:SFace:")
    assert verification.verified is True
