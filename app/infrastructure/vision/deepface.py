"""University-only DeepFace/SFace and MiniFASNet vision adapter.

This local adapter is experimental. It is not certified biometric security and
is deliberately rejected by production configuration.
"""

from __future__ import annotations

import asyncio
import base64
import importlib
import logging
import math
import os
import struct
import threading
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Protocol, TypeVar

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.application.ports.vision_provider import (
    EnrollmentResult,
    LivenessResult,
    VerificationResult,
    VisionMedia,
)
from app.domain.errors import InvalidRuntimeInputError, VisionProviderUnavailableError
from app.infrastructure.vision.model_files import invalid_model_artifacts

logger = logging.getLogger(__name__)

_SUPPORTED_MEDIA_TYPES = {"image/jpeg", "image/png", "image/webp"}
_TEMPLATE_PREFIX = "deepface:v1:SFace:"
_TEMPLATE_AAD = b"novy-vision:v1:SFace"
_TEMPLATE_VERSION = 1
_NONCE_BYTES = 12
_SFACE_DIMENSION = 128
_T = TypeVar("_T")


class VisionMediaError(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class VisionTemplateError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class FaceAnalysis:
    is_live: bool
    liveness_score: float
    quality_score: float


@dataclass(frozen=True, slots=True)
class EmbeddingAnalysis:
    embedding: tuple[float, ...]
    quality_score: float


class DeepFaceEngine(Protocol):
    def initialize(self) -> None: ...

    def analyze(self, media: VisionMedia) -> FaceAnalysis: ...

    def represent(self, media: VisionMedia) -> EmbeddingAnalysis: ...


class VisionTemplateCipher:
    """Versioned AES-256-GCM protection for normalized SFace templates."""

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("Vision template encryption requires a 32-byte key.")
        self._cipher = AESGCM(key)

    def encrypt(self, embedding: tuple[float, ...]) -> str:
        normalized = _normalize_embedding(embedding)
        payload = struct.pack(
            f">BH{len(normalized)}f", _TEMPLATE_VERSION, len(normalized), *normalized
        )
        nonce = os.urandom(_NONCE_BYTES)
        encrypted = self._cipher.encrypt(nonce, payload, _TEMPLATE_AAD)
        encoded = base64.urlsafe_b64encode(nonce + encrypted).rstrip(b"=").decode("ascii")
        return _TEMPLATE_PREFIX + encoded

    def decrypt(self, provider_reference: str) -> tuple[float, ...]:
        if not provider_reference.startswith(_TEMPLATE_PREFIX):
            raise VisionTemplateError("Unsupported vision template format.")
        encoded = provider_reference.removeprefix(_TEMPLATE_PREFIX)
        try:
            raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            if len(raw) != _NONCE_BYTES + 1 + 2 + (_SFACE_DIMENSION * 4) + 16:
                raise VisionTemplateError("Invalid vision template size.")
            payload = self._cipher.decrypt(raw[:_NONCE_BYTES], raw[_NONCE_BYTES:], _TEMPLATE_AAD)
            version, dimension = struct.unpack(">BH", payload[:3])
            if version != _TEMPLATE_VERSION or dimension != _SFACE_DIMENSION:
                raise VisionTemplateError("Unsupported vision template metadata.")
            expected_size = 3 + (dimension * 4)
            if len(payload) != expected_size:
                raise VisionTemplateError("Invalid vision template payload.")
            values = struct.unpack(f">{dimension}f", payload[3:])
            return _normalize_embedding(tuple(values))
        except (InvalidTag, ValueError, struct.error) as exc:
            if isinstance(exc, VisionTemplateError):
                raise
            raise VisionTemplateError("Invalid vision template.") from exc


class InstalledDeepFaceEngine:
    """Lazy synchronous engine backed by the pinned optional ML packages."""

    def __init__(
        self,
        *,
        model_home: Path,
        detector: str,
        max_media_bytes: int,
        max_image_pixels: int,
        min_face_ratio: float,
        min_detector_confidence: float,
    ) -> None:
        self._model_home = model_home.expanduser().resolve()
        self._detector = detector
        self._max_media_bytes = max_media_bytes
        self._max_image_pixels = max_image_pixels
        self._min_face_ratio = min_face_ratio
        self._min_detector_confidence = min_detector_confidence
        self._deepface: Any = None
        self._cv2: Any = None
        self._np: Any = None
        self._image_module: Any = None

    def initialize(self) -> None:
        invalid = invalid_model_artifacts(self._model_home)
        if invalid:
            raise RuntimeError("Required verified vision model files are unavailable.")
        os.environ["DEEPFACE_HOME"] = str(self._model_home)
        os.environ["DEEPFACE_BACKEND_ENGINE"] = "pytorch"
        try:
            self._cv2 = importlib.import_module("cv2")
            self._np = importlib.import_module("numpy")
            self._image_module = importlib.import_module("PIL.Image")
            self._deepface = importlib.import_module("deepface.DeepFace")
            self._deepface.build_model("SFace")
            self._deepface.build_model("Fasnet", task="spoofing")
            self._deepface.build_model(self._detector, task="face_detector")
        except (ImportError, AttributeError, TypeError, ValueError) as exc:
            raise RuntimeError(
                "The experimental local vision engine could not initialize."
            ) from exc

    def analyze(self, media: VisionMedia) -> FaceAnalysis:
        image = self._decode(media)
        try:
            faces = self._deepface.extract_faces(
                image,
                detector_backend=self._detector,
                enforce_detection=True,
                align=True,
                anti_spoofing=True,
            )
        except Exception as exc:
            self._translate_deepface_error(exc)
        if len(faces) != 1:
            raise VisionMediaError("multiple_faces" if faces else "no_face")
        face = faces[0]
        quality = self._quality(face, image)
        score = _bounded_score(face.get("antispoof_score"))
        return FaceAnalysis(bool(face.get("is_real")), score, quality)

    def represent(self, media: VisionMedia) -> EmbeddingAnalysis:
        image = self._decode(media)
        try:
            representations = self._deepface.represent(
                image,
                model_name="SFace",
                detector_backend=self._detector,
                enforce_detection=True,
                align=True,
                normalization="base",
            )
        except Exception as exc:
            self._translate_deepface_error(exc)
        if len(representations) != 1:
            raise VisionMediaError("multiple_faces" if representations else "no_face")
        representation = representations[0]
        quality = self._quality(
            {
                "confidence": representation.get("face_confidence"),
                "facial_area": representation.get("facial_area"),
            },
            image,
        )
        raw_embedding = representation.get("embedding")
        if raw_embedding is None:
            raise RuntimeError("SFace returned no embedding.")
        return EmbeddingAnalysis(
            _normalize_embedding(tuple(float(v) for v in raw_embedding)), quality
        )

    def _decode(self, media: VisionMedia) -> Any:
        if media.content_type not in _SUPPORTED_MEDIA_TYPES:
            raise VisionMediaError("invalid_media")
        if not media.content or len(media.content) > self._max_media_bytes:
            raise VisionMediaError("invalid_media")
        try:
            expected_format = {
                "image/jpeg": "JPEG",
                "image/png": "PNG",
                "image/webp": "WEBP",
            }[media.content_type]
            with self._image_module.open(BytesIO(media.content)) as header:
                if header.format != expected_format:
                    raise VisionMediaError("invalid_media")
                width, height = header.size
            if width <= 0 or height <= 0 or width * height > self._max_image_pixels:
                raise VisionMediaError("invalid_media")
            encoded = self._np.frombuffer(media.content, dtype=self._np.uint8)
            image = self._cv2.imdecode(encoded, self._cv2.IMREAD_COLOR)
        except VisionMediaError:
            raise
        except Exception as exc:
            raise VisionMediaError("invalid_media") from exc
        if image is None or len(image.shape) != 3 or image.shape[2] != 3:
            raise VisionMediaError("invalid_media")
        return image

    def _quality(self, face: dict[str, Any], image: Any) -> float:
        confidence = _bounded_score(face.get("confidence"))
        area = face.get("facial_area")
        if not isinstance(area, dict):
            raise VisionMediaError("low_quality")
        width = _positive_number(area.get("w"))
        height = _positive_number(area.get("h"))
        image_area = float(image.shape[0] * image.shape[1])
        ratio = (width * height) / image_area
        if confidence < self._min_detector_confidence or ratio < self._min_face_ratio:
            raise VisionMediaError("low_quality")
        return min(1.0, max(0.0, (confidence + min(1.0, ratio / 0.25)) / 2))

    @staticmethod
    def _translate_deepface_error(exc: Exception) -> None:
        name = type(exc).__name__
        if name in {"FaceNotDetected", "ImgNotFound"}:
            raise VisionMediaError("no_face") from exc
        if name == "SpoofDetected":
            raise VisionMediaError("spoof_detected") from exc
        raise RuntimeError("DeepFace inference failed.") from exc


class DeepFaceVisionProvider:
    """Asynchronous provider wrapper with bounded in-process inference."""

    name = "deepface"

    def __init__(
        self,
        *,
        cipher: VisionTemplateCipher,
        liveness_threshold: float,
        inference_concurrency: int,
        engine: DeepFaceEngine,
    ) -> None:
        self._cipher = cipher
        self._liveness_threshold = liveness_threshold
        self._engine = engine
        self._semaphore = asyncio.Semaphore(inference_concurrency)
        self._initialize_lock = threading.Lock()
        self._initialized = False

    async def check_liveness(self, media: VisionMedia) -> LivenessResult:
        try:
            analysis = await self._run(self._engine.analyze, media)
        except VisionMediaError as exc:
            return LivenessResult(False, 0.0, exc.reason)
        is_live = analysis.is_live and analysis.liveness_score >= self._liveness_threshold
        return LivenessResult(
            is_live,
            analysis.liveness_score,
            "live" if is_live else "spoof_detected",
        )

    async def enroll(self, *, subject_id: str, media: VisionMedia) -> EnrollmentResult:
        del subject_id
        try:
            analysis = await self._run(self._engine.represent, media)
        except VisionMediaError as exc:
            raise InvalidRuntimeInputError("Camera media could not be enrolled.") from exc
        try:
            provider_reference = self._cipher.encrypt(analysis.embedding)
        except VisionTemplateError as exc:
            logger.error("Experimental vision template creation failed: %s", type(exc).__name__)
            raise VisionProviderUnavailableError() from exc
        return EnrollmentResult(provider_reference, analysis.quality_score)

    async def verify(
        self,
        *,
        provider_reference: str,
        media: VisionMedia,
        threshold: float,
    ) -> VerificationResult:
        try:
            enrolled = self._cipher.decrypt(provider_reference)
            analysis = await self._run(self._engine.represent, media)
        except (VisionMediaError, VisionTemplateError):
            return VerificationResult(False, 0.0, "not_verified")
        try:
            similarity = _cosine_similarity(enrolled, analysis.embedding)
        except VisionTemplateError:
            return VerificationResult(False, 0.0, "not_verified")
        return VerificationResult(
            similarity >= threshold,
            similarity,
            "verified" if similarity >= threshold else "not_verified",
        )

    async def delete_credential(self, provider_reference: str) -> None:
        del provider_reference

    async def aclose(self) -> None:
        self._initialized = False

    async def _run(self, operation: Any, *args: Any) -> Any:
        async with self._semaphore:
            try:
                return await asyncio.to_thread(self._call, operation, *args)
            except (VisionMediaError, VisionTemplateError, InvalidRuntimeInputError):
                raise
            except Exception as exc:
                logger.error("Experimental vision inference failed: %s", type(exc).__name__)
                raise VisionProviderUnavailableError() from exc

    def _call(self, operation: Any, *args: Any) -> Any:
        if not self._initialized:
            with self._initialize_lock:
                if not self._initialized:
                    self._engine.initialize()
                    self._initialized = True
        return operation(*args)


def decode_template_key(value: str) -> bytes:
    try:
        encoded = value.strip()
        return base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
    except ValueError as exc:
        raise ValueError("Vision template encryption key must be base64url.") from exc


def _normalize_embedding(values: tuple[float, ...]) -> tuple[float, ...]:
    if len(values) != _SFACE_DIMENSION or any(not math.isfinite(value) for value in values):
        raise VisionTemplateError("Invalid SFace embedding.")
    magnitude = math.sqrt(sum(value * value for value in values))
    if not math.isfinite(magnitude) or magnitude <= 1e-12:
        raise VisionTemplateError("Invalid SFace embedding magnitude.")
    return tuple(value / magnitude for value in values)


def _cosine_similarity(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    if len(left) != len(right):
        raise VisionTemplateError("Vision template dimensions do not match.")
    similarity = sum(a * b for a, b in zip(left, right, strict=True))
    if not math.isfinite(similarity):
        raise VisionTemplateError("Vision similarity is invalid.")
    return min(1.0, max(-1.0, similarity))


def _bounded_score(value: object) -> float:
    try:
        score = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise VisionMediaError("low_quality") from exc
    if not math.isfinite(score):
        raise VisionMediaError("low_quality")
    return min(1.0, max(0.0, score))


def _positive_number(value: object) -> float:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise VisionMediaError("low_quality") from exc
    if not math.isfinite(number) or number <= 0:
        raise VisionMediaError("low_quality")
    return number
