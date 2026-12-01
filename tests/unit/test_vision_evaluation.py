from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.tools.vision_evaluation import (
    SampleObservation,
    build_aggregate_report,
    discover_samples,
)


def _embedding(index: int) -> tuple[float, ...]:
    return tuple(1.0 if position == index else 0.0 for position in range(128))


@pytest.mark.unit
def test_discover_samples_requires_phase_seven_minimums(tmp_path: Path) -> None:
    for participant in ("p01", "p02", "p03"):
        root = tmp_path / participant
        for category, count in (("genuine", 5), ("screen_replay", 1)):
            directory = root / category
            directory.mkdir(parents=True)
            for index in range(count):
                (directory / f"{index + 1:04d}.jpg").write_bytes(b"local-test-placeholder")

    samples = discover_samples(tmp_path)

    assert len(samples) == 18
    assert sum(sample.is_enrollment for sample in samples) == 3


@pytest.mark.unit
def test_discover_samples_allows_single_developer_prototype(tmp_path: Path) -> None:
    for category, count in (("genuine", 5), ("screen_replay", 1)):
        directory = tmp_path / "p01" / category
        directory.mkdir(parents=True)
        for index in range(count):
            (directory / f"{index + 1:04d}.jpg").write_bytes(b"placeholder")

    samples = discover_samples(tmp_path)

    assert len(samples) == 6
    assert sum(sample.is_enrollment for sample in samples) == 1


@pytest.mark.unit
def test_discover_samples_rejects_too_few_genuine_captures(tmp_path: Path) -> None:
    for participant in ("p01", "p02", "p03"):
        for category in ("genuine", "screen_replay"):
            directory = tmp_path / participant / category
            directory.mkdir(parents=True)
            (directory / "0001.jpg").write_bytes(b"placeholder")

    with pytest.raises(ValueError, match="at least five genuine"):
        discover_samples(tmp_path)


@pytest.mark.unit
def test_aggregate_report_selects_thresholds_without_identity_or_embeddings() -> None:
    observations: list[SampleObservation] = []
    for participant_index, participant in enumerate(("p01", "p02", "p03")):
        embedding = _embedding(participant_index)
        observations.append(
            SampleObservation(
                participant,
                "genuine",
                True,
                True,
                0.9,
                embedding,
                10.0,
                False,
            )
        )
        observations.extend(
            SampleObservation(
                participant,
                "genuine",
                False,
                True,
                0.9,
                embedding,
                12.0,
                False,
            )
            for _ in range(4)
        )
        observations.append(
            SampleObservation(
                participant,
                "screen_replay",
                False,
                False,
                0.97,
                None,
                9.0,
                False,
            )
        )

    report = build_aggregate_report(
        tuple(observations),
        baseline_liveness_threshold=0.8,
        baseline_recognition_threshold=0.55,
    )
    serialized = json.dumps(report)

    assert report["participantCount"] == 3
    assert report["comparisonCounts"] == {"sameUser": 12, "differentUser": 24}
    assert report["failureToAcquireCount"] == 0
    assert report["suggestedThresholds"] == {"liveness": 0.9, "recognition": 1.0}
    assert report["baselineMetrics"] == {
        "genuineAcceptanceRate": 1.0,
        "genuineAcceptanceRateAfterAcquisition": 1.0,
        "differentUserRejectionRate": 1.0,
        "screenReplayRejectionRate": 1.0,
    }
    assert "p01" not in serialized
    assert "embedding" not in serialized.lower()


@pytest.mark.unit
def test_single_developer_report_marks_impostor_metrics_unavailable() -> None:
    embedding = _embedding(0)
    observations = (
        SampleObservation("p01", "genuine", True, True, 0.9, embedding, 10.0, False),
        SampleObservation("p01", "genuine", False, True, 0.9, embedding, 11.0, False),
        SampleObservation("p01", "screen_replay", False, False, 0.95, None, 8.0, False),
    )

    report = build_aggregate_report(
        observations,
        baseline_liveness_threshold=0.8,
        baseline_recognition_threshold=0.55,
    )

    assert report["comparisonCounts"] == {"sameUser": 1, "differentUser": 0}
    assert report["suggestedThresholds"] == {"liveness": 0.9, "recognition": None}
    assert report["baselineMetrics"] == {
        "genuineAcceptanceRate": 1.0,
        "genuineAcceptanceRateAfterAcquisition": 1.0,
        "differentUserRejectionRate": None,
        "screenReplayRejectionRate": 1.0,
    }
    assert report["limitations"]


@pytest.mark.unit
def test_genuine_acceptance_includes_failed_acquisitions() -> None:
    embedding = _embedding(0)
    observations = (
        SampleObservation("p01", "genuine", True, True, 0.9, embedding, 10.0, False),
        SampleObservation("p01", "genuine", False, True, 0.9, embedding, 11.0, False),
        SampleObservation("p01", "genuine", False, None, None, None, 0.0, True),
        SampleObservation("p01", "screen_replay", False, False, 0.95, None, 8.0, False),
    )

    report = build_aggregate_report(
        observations,
        baseline_liveness_threshold=0.8,
        baseline_recognition_threshold=0.55,
    )

    assert report["attemptCounts"] == {"genuineVerification": 2}
    assert report["comparisonCounts"] == {"sameUser": 1, "differentUser": 0}
    assert report["failureToAcquireByCategory"] == {"genuine": 1, "screen_replay": 0}
    assert report["baselineMetrics"]["genuineAcceptanceRate"] == 0.5  # type: ignore[index]
    assert report["baselineMetrics"]["genuineAcceptanceRateAfterAcquisition"] == 1.0  # type: ignore[index]
