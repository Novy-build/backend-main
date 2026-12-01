"""Aggregate-only evaluation helpers for the university vision demonstration."""

from __future__ import annotations

import math
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from app.application.ports.vision_provider import VisionMedia
from app.infrastructure.vision.deepface import (
    DeepFaceEngine,
    EmbeddingAnalysis,
    FaceAnalysis,
    VisionMediaError,
)

SampleCategory = Literal["genuine", "screen_replay"]
_CATEGORIES: tuple[SampleCategory, ...] = ("genuine", "screen_replay")
_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@dataclass(frozen=True, slots=True)
class EvaluationSample:
    participant_id: str
    category: SampleCategory
    path: Path
    is_enrollment: bool


@dataclass(frozen=True, slots=True)
class SampleObservation:
    participant_id: str
    category: SampleCategory
    is_enrollment: bool
    is_real: bool | None
    liveness_score: float | None
    embedding: tuple[float, ...] | None
    latency_ms: float
    acquisition_failed: bool


class EvaluationProgress(Protocol):
    def __call__(self, completed: int, total: int) -> None: ...


def discover_samples(dataset: Path) -> tuple[EvaluationSample, ...]:
    requested_root = dataset.expanduser().absolute()
    if requested_root.is_symlink():
        raise ValueError("The evaluation dataset directory does not exist or is unsafe.")
    root = requested_root.resolve()
    if not root.is_dir():
        raise ValueError("The evaluation dataset directory does not exist or is unsafe.")
    samples: list[EvaluationSample] = []
    participants = sorted(
        path for path in root.iterdir() if path.is_dir() and not path.is_symlink()
    )
    if not participants:
        raise ValueError("Phase 7 requires at least one pseudonymous developer directory.")
    for participant in participants:
        genuine_files: list[Path] = []
        for category in _CATEGORIES:
            category_dir = participant / category
            if not category_dir.is_dir() or category_dir.is_symlink():
                raise ValueError(
                    f"Participant {participant.name!r} is missing the {category!r} directory."
                )
            files = sorted(
                path
                for path in category_dir.iterdir()
                if path.is_file()
                and not path.is_symlink()
                and path.suffix.lower() in _CONTENT_TYPES
            )
            if category == "genuine":
                genuine_files = files
                if len(files) < 5:
                    raise ValueError(
                        f"Participant {participant.name!r} requires at least five genuine captures."
                    )
            elif not files:
                raise ValueError(
                    f"Participant {participant.name!r} requires at least one {category} capture."
                )
            samples.extend(
                EvaluationSample(
                    participant_id=participant.name,
                    category=category,
                    path=path,
                    is_enrollment=category == "genuine" and path == genuine_files[0],
                )
                for path in files
            )
    return tuple(samples)


def collect_observations(
    samples: tuple[EvaluationSample, ...],
    engine: DeepFaceEngine,
    progress: EvaluationProgress | None = None,
) -> tuple[SampleObservation, ...]:
    engine.initialize()
    observations: list[SampleObservation] = []
    for index, sample in enumerate(samples, start=1):
        started: float | None = None
        is_real: bool | None = None
        liveness_score: float | None = None
        embedding: tuple[float, ...] | None = None
        failed = False
        try:
            media = VisionMedia(
                sample.path.read_bytes(), _CONTENT_TYPES[sample.path.suffix.lower()]
            )
            started = time.perf_counter()
            liveness: FaceAnalysis = engine.analyze(media)
            is_real = liveness.is_live
            liveness_score = liveness.liveness_score
            if sample.category == "genuine":
                representation: EmbeddingAnalysis = engine.represent(media)
                embedding = representation.embedding
        except (OSError, VisionMediaError, RuntimeError, ValueError):
            failed = True
        observations.append(
            SampleObservation(
                participant_id=sample.participant_id,
                category=sample.category,
                is_enrollment=sample.is_enrollment,
                is_real=is_real,
                liveness_score=liveness_score,
                embedding=embedding,
                latency_ms=(time.perf_counter() - started) * 1000 if started is not None else 0.0,
                acquisition_failed=failed,
            )
        )
        if progress is not None:
            progress(index, len(samples))
    return tuple(observations)


def build_aggregate_report(
    observations: tuple[SampleObservation, ...],
    *,
    baseline_liveness_threshold: float,
    baseline_recognition_threshold: float,
) -> dict[str, object]:
    if not observations:
        raise ValueError("At least one observation is required.")
    participant_ids = {item.participant_id for item in observations}
    genuine_verification_count = sum(
        item.category == "genuine" and not item.is_enrollment for item in observations
    )
    enrollments = {
        item.participant_id: item.embedding
        for item in observations
        if item.category == "genuine" and item.is_enrollment and item.embedding is not None
    }
    genuine_attempts: list[tuple[bool, float, float]] = []
    impostor_attempts: list[tuple[bool, float, float]] = []
    for item in observations:
        if (
            item.category != "genuine"
            or item.is_enrollment
            or item.embedding is None
            or item.is_real is None
            or item.liveness_score is None
        ):
            continue
        own_enrollment = enrollments.get(item.participant_id)
        if own_enrollment is not None:
            genuine_attempts.append(
                (
                    item.is_real,
                    item.liveness_score,
                    cosine_similarity(own_enrollment, item.embedding),
                )
            )
        for participant_id, enrolled_embedding in enrollments.items():
            if participant_id != item.participant_id:
                impostor_attempts.append(
                    (
                        item.is_real,
                        item.liveness_score,
                        cosine_similarity(enrolled_embedding, item.embedding),
                    )
                )

    replay_observations = tuple(
        item
        for item in observations
        if item.category == "screen_replay"
        and item.is_real is not None
        and item.liveness_score is not None
    )
    live_observations = tuple(
        item
        for item in observations
        if item.category == "genuine"
        and item.is_real is not None
        and item.liveness_score is not None
    )
    suggested_liveness = select_liveness_threshold(live_observations, replay_observations)
    suggested_recognition = (
        select_recognition_threshold(genuine_attempts, impostor_attempts)
        if genuine_attempts and impostor_attempts
        else None
    )
    baseline_metrics = _metrics(
        observations,
        genuine_attempts,
        impostor_attempts,
        genuine_verification_count,
        baseline_liveness_threshold,
        baseline_recognition_threshold,
    )
    suggested_metrics = _metrics(
        observations,
        genuine_attempts,
        impostor_attempts,
        genuine_verification_count,
        suggested_liveness,
        (
            suggested_recognition
            if suggested_recognition is not None
            else baseline_recognition_threshold
        ),
    )
    latencies = [item.latency_ms for item in observations]
    return {
        "schemaVersion": 2,
        "classification": "experimental_university_demonstration_only",
        "participantCount": len(participant_ids),
        "sampleCounts": {
            category: sum(item.category == category for item in observations)
            for category in _CATEGORIES
        },
        "comparisonCounts": {
            "sameUser": len(genuine_attempts),
            "differentUser": len(impostor_attempts),
        },
        "attemptCounts": {"genuineVerification": genuine_verification_count},
        "failureToAcquireCount": sum(item.acquisition_failed for item in observations),
        "failureToAcquireByCategory": {
            category: sum(
                item.acquisition_failed and item.category == category for item in observations
            )
            for category in _CATEGORIES
        },
        "latencyMs": {
            "median": round(statistics.median(latencies), 2),
            "worst": round(max(latencies), 2),
        },
        "baselineThresholds": {
            "liveness": baseline_liveness_threshold,
            "recognition": baseline_recognition_threshold,
        },
        "baselineMetrics": baseline_metrics,
        "suggestedThresholds": {
            "liveness": suggested_liveness,
            "recognition": suggested_recognition,
        },
        "suggestedMetrics": suggested_metrics,
        "limitations": (
            []
            if impostor_attempts
            else [
                "Different-developer rejection and recognition-threshold selection are unavailable "
                "because the dataset contains only one developer."
            ]
        ),
        "warning": (
            "This small developer-only sample cannot establish production security, fairness, "
            "certification, or resistance to advanced presentation attacks."
        ),
    }


def select_liveness_threshold(
    genuine: tuple[SampleObservation, ...],
    replays: tuple[SampleObservation, ...],
) -> float:
    if not genuine or not replays:
        raise ValueError("Threshold selection requires genuine and replay liveness observations.")
    return max(
        (_threshold(index) for index in range(101)),
        key=lambda threshold: (
            _balanced_rate(
                sum(_is_live(item, threshold) for item in genuine),
                len(genuine),
                sum(not _is_live(item, threshold) for item in replays),
                len(replays),
            ),
            threshold,
        ),
    )


def select_recognition_threshold(
    genuine_attempts: list[tuple[bool, float, float]],
    impostor_attempts: list[tuple[bool, float, float]],
) -> float:
    if not genuine_attempts or not impostor_attempts:
        raise ValueError("Threshold selection requires same-user and different-user comparisons.")
    return max(
        (_threshold(index) for index in range(101)),
        key=lambda threshold: (
            _balanced_rate(
                sum(similarity >= threshold for _, _, similarity in genuine_attempts),
                len(genuine_attempts),
                sum(similarity < threshold for _, _, similarity in impostor_attempts),
                len(impostor_attempts),
            ),
            threshold,
        ),
    )


def cosine_similarity(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    if len(left) != len(right) or not left:
        raise ValueError("Embedding dimensions do not match.")
    similarity = sum(a * b for a, b in zip(left, right, strict=True))
    if not math.isfinite(similarity):
        raise ValueError("Embedding similarity is not finite.")
    return min(1.0, max(-1.0, similarity))


def _metrics(
    observations: tuple[SampleObservation, ...],
    genuine_attempts: list[tuple[bool, float, float]],
    impostor_attempts: list[tuple[bool, float, float]],
    genuine_verification_count: int,
    liveness_threshold: float,
    recognition_threshold: float,
) -> dict[str, float | None]:
    screen = tuple(item for item in observations if item.category == "screen_replay")
    return {
        "genuineAcceptanceRate": _rate(
            sum(
                is_real and liveness >= liveness_threshold and similarity >= recognition_threshold
                for is_real, liveness, similarity in genuine_attempts
            ),
            genuine_verification_count,
        ),
        "genuineAcceptanceRateAfterAcquisition": _rate(
            sum(
                is_real and liveness >= liveness_threshold and similarity >= recognition_threshold
                for is_real, liveness, similarity in genuine_attempts
            ),
            len(genuine_attempts),
        ),
        "differentUserRejectionRate": (
            _rate(
                sum(
                    not (
                        is_real
                        and liveness >= liveness_threshold
                        and similarity >= recognition_threshold
                    )
                    for is_real, liveness, similarity in impostor_attempts
                ),
                len(impostor_attempts),
            )
            if impostor_attempts
            else None
        ),
        "screenReplayRejectionRate": _rate(
            sum(not _is_live(item, liveness_threshold) for item in screen), len(screen)
        ),
    }


def _is_live(item: SampleObservation, threshold: float) -> bool:
    return bool(
        item.is_real
        and item.liveness_score is not None
        and item.liveness_score >= threshold
        and not item.acquisition_failed
    )


def _balanced_rate(successes_a: int, total_a: int, successes_b: int, total_b: int) -> float:
    return (_rate(successes_a, total_a) + _rate(successes_b, total_b)) / 2


def _rate(successes: int, total: int) -> float:
    return round(successes / total, 4) if total else 0.0


def _threshold(index: int) -> float:
    return round(index / 100, 2)
