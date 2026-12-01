from __future__ import annotations

import asyncio
import base64
import math
import time
from dataclasses import replace

import pytest
from app.application.ports.vision_provider import VisionMedia
from app.domain.errors import VisionProviderUnavailableError
from app.infrastructure.vision.deepface import (
    DeepFaceVisionProvider,
    EmbeddingAnalysis,
    FaceAnalysis,
    VisionMediaError,
    VisionTemplateCipher,
    VisionTemplateError,
)


def _embedding(index: int = 0) -> tuple[float, ...]:
    return tuple(1.0 if position == index else 0.0 for position in range(128))


class FakeEngine:
    def __init__(self) -> None:
        self.initializations = 0
        self.face = FaceAnalysis(is_live=True, liveness_score=0.93, quality_score=0.88)
        self.embedding = EmbeddingAnalysis(_embedding(), 0.88)
        self.media_error: str | None = None

    def initialize(self) -> None:
        self.initializations += 1

    def analyze(self, media: VisionMedia) -> FaceAnalysis:
        del media
        if self.media_error:
            raise VisionMediaError(self.media_error)
        return self.face

    def represent(self, media: VisionMedia) -> EmbeddingAnalysis:
        del media
        if self.media_error:
            raise VisionMediaError(self.media_error)
        return self.embedding


def _provider(engine: FakeEngine, *, concurrency: int = 1) -> DeepFaceVisionProvider:
    return DeepFaceVisionProvider(
        cipher=VisionTemplateCipher(b"k" * 32),
        liveness_threshold=0.8,
        inference_concurrency=concurrency,
        engine=engine,
    )


@pytest.mark.unit
def test_template_cipher_round_trip_is_versioned_and_normalized() -> None:
    cipher = VisionTemplateCipher(b"a" * 32)
    reference = cipher.encrypt(tuple(value * 2 for value in _embedding()))

    assert reference.startswith("deepface:v1:SFace:")
    assert cipher.decrypt(reference) == _embedding()
    assert len(reference) > 500


@pytest.mark.unit
def test_template_cipher_rejects_tampering_wrong_key_and_invalid_vectors() -> None:
    cipher = VisionTemplateCipher(b"a" * 32)
    reference = cipher.encrypt(_embedding())
    position = len(reference) // 2
    tampered = (
        reference[:position]
        + ("A" if reference[position] != "A" else "B")
        + reference[position + 1 :]
    )

    with pytest.raises(VisionTemplateError):
        cipher.decrypt(tampered)
    with pytest.raises(VisionTemplateError):
        VisionTemplateCipher(b"b" * 32).decrypt(reference)
    with pytest.raises(VisionTemplateError):
        cipher.encrypt((math.nan, *_embedding()[1:]))
    with pytest.raises(VisionTemplateError):
        cipher.encrypt((0.0,) * 128)


@pytest.mark.unit
async def test_provider_enrolls_and_compares_server_side_embeddings() -> None:
    engine = FakeEngine()
    provider = _provider(engine)
    media = VisionMedia(b"not-read-by-fake", "image/jpeg")

    liveness = await provider.check_liveness(media)
    enrollment = await provider.enroll(subject_id="runtime-user", media=media)
    same = await provider.verify(
        provider_reference=enrollment.provider_reference,
        media=media,
        threshold=0.9,
    )
    engine.embedding = replace(engine.embedding, embedding=_embedding(1))
    different = await provider.verify(
        provider_reference=enrollment.provider_reference,
        media=media,
        threshold=0.9,
    )

    assert liveness.is_live is True
    assert liveness.reason == "live"
    assert enrollment.quality_score == 0.88
    assert same.verified is True
    assert same.confidence == pytest.approx(1.0)
    assert different.verified is False
    assert different.confidence == pytest.approx(0.0)
    assert engine.initializations == 1


@pytest.mark.unit
async def test_provider_returns_stable_media_and_spoof_results() -> None:
    engine = FakeEngine()
    provider = _provider(engine)
    media = VisionMedia(b"capture", "image/jpeg")

    engine.face = replace(engine.face, is_live=False, liveness_score=0.97)
    spoof = await provider.check_liveness(media)
    engine.media_error = "multiple_faces"
    invalid = await provider.check_liveness(media)

    assert spoof.is_live is False
    assert spoof.reason == "spoof_detected"
    assert invalid.is_live is False
    assert invalid.reason == "multiple_faces"
    assert invalid.confidence == 0.0


@pytest.mark.unit
async def test_corrupt_reference_fails_verification_without_inference() -> None:
    engine = FakeEngine()
    provider = _provider(engine)

    result = await provider.verify(
        provider_reference="deepface:v1:SFace:not-valid",
        media=VisionMedia(b"capture", "image/jpeg"),
        threshold=0.5,
    )

    assert result.verified is False
    assert result.reason == "not_verified"
    assert engine.initializations == 0


class FailingEngine(FakeEngine):
    def initialize(self) -> None:
        raise RuntimeError("models missing")


@pytest.mark.unit
async def test_engine_initialization_failure_is_fail_closed() -> None:
    provider = _provider(FailingEngine())

    with pytest.raises(VisionProviderUnavailableError):
        await provider.check_liveness(VisionMedia(b"capture", "image/jpeg"))


class ConcurrentEngine(FakeEngine):
    def __init__(self) -> None:
        super().__init__()
        self.active = 0
        self.maximum_active = 0

    def analyze(self, media: VisionMedia) -> FaceAnalysis:
        del media
        self.active += 1
        self.maximum_active = max(self.maximum_active, self.active)
        time.sleep(0.03)
        self.active -= 1
        return self.face


@pytest.mark.unit
async def test_provider_bounds_synchronous_inference_concurrency() -> None:
    engine = ConcurrentEngine()
    provider = _provider(engine, concurrency=1)

    await asyncio.gather(
        provider.check_liveness(VisionMedia(b"one", "image/jpeg")),
        provider.check_liveness(VisionMedia(b"two", "image/jpeg")),
    )

    assert engine.maximum_active == 1


@pytest.mark.unit
def test_key_fixture_is_valid_base64url() -> None:
    encoded = base64.urlsafe_b64encode(b"k" * 32).rstrip(b"=").decode("ascii")
    assert len(encoded) == 43
