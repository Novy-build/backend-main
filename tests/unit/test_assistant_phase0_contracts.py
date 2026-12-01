from __future__ import annotations

from datetime import UTC, datetime

import pytest
from app.application.assistant.versions import (
    APP_BLUEPRINT_V1_CONTRACT_VERSION,
    APP_BLUEPRINT_V2_CONTRACT_VERSION,
    BASELINE_GENERATED_LAYOUT_VERSION,
    BASELINE_GENERATED_MANIFEST_VERSION,
    BASELINE_PROJECT_SCHEMA_VERSION,
    BENCHMARK_RESULT_CONTRACT_VERSION,
    CAPABILITY_CATALOG_CONTRACT_VERSION,
    CURRENT_ASSISTANT_PIPELINE_VERSION,
    DESIGN_INTENT_CONTRACT_VERSION,
    EXPERIMENTAL_ASSISTANT_PIPELINE_VERSION,
    FEASIBILITY_REPORT_CONTRACT_VERSION,
    REFERENCE_ANALYSIS_CONTRACT_VERSION,
    VISUAL_CRITIQUE_CONTRACT_VERSION,
)
from app.application.contracts.assistant_benchmark import AssistantDesignBenchmarkResultV1
from pydantic import ValidationError


def benchmark_payload() -> dict[str, object]:
    return {
        "version": 1,
        "fixtureId": "task-board-reference",
        "recordedAt": datetime(2026, 11, 24, tzinfo=UTC),
        "pipelineVersion": 1,
        "projectSchemaVersion": 14,
        "manifestVersion": 2,
        "layoutVersion": 2,
        "providerId": "recorded-baseline",
        "modelId": "v1-deterministic-compiler",
        "status": "review-incomplete",
        "overallScore": 0,
        "categoryScores": {
            "productCompleteness": 0,
            "composition": 0,
            "alignmentAndSpacing": 0,
            "typographyAndHierarchy": 0,
            "componentProportionsAndStates": 0,
            "colorSurfacesAndIcons": 0,
            "responsiveStrategy": 0,
            "referenceFidelity": 0,
        },
        "issueCounts": {"unsupported": 6},
        "stageDurationsMs": {"total": 0},
        "referenceCount": 1,
        "referenceBytes": 50_223,
        "referencePixels": 897 * 638,
    }


@pytest.mark.unit
def test_phase0_version_lock_matches_canonical_contracts() -> None:
    assert (
        CURRENT_ASSISTANT_PIPELINE_VERSION,
        EXPERIMENTAL_ASSISTANT_PIPELINE_VERSION,
    ) == (1, 2)
    assert (
        REFERENCE_ANALYSIS_CONTRACT_VERSION,
        DESIGN_INTENT_CONTRACT_VERSION,
        CAPABILITY_CATALOG_CONTRACT_VERSION,
        FEASIBILITY_REPORT_CONTRACT_VERSION,
        APP_BLUEPRINT_V1_CONTRACT_VERSION,
        APP_BLUEPRINT_V2_CONTRACT_VERSION,
        VISUAL_CRITIQUE_CONTRACT_VERSION,
        BENCHMARK_RESULT_CONTRACT_VERSION,
    ) == (1, 1, 1, 1, 1, 2, 1, 1)
    assert (
        BASELINE_PROJECT_SCHEMA_VERSION,
        BASELINE_GENERATED_MANIFEST_VERSION,
        BASELINE_GENERATED_LAYOUT_VERSION,
    ) == (14, 2, 2)


@pytest.mark.unit
def test_benchmark_result_accepts_aggregate_metrics() -> None:
    result = AssistantDesignBenchmarkResultV1.model_validate(benchmark_payload())

    assert result.fixtureId == "task-board-reference"
    assert result.referencePixels == 572_286
    assert result.issueCounts.unsupported == 6


@pytest.mark.unit
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("prompt", "Build the attached app"),
        ("contentBase64", "aW1hZ2U="),
        ("blueprint", {"version": 1}),
        ("providerResponse", "raw response"),
        ("ocrText", "visible user content"),
    ],
)
def test_benchmark_result_rejects_content_fields(field: str, value: object) -> None:
    payload = benchmark_payload()
    payload[field] = value

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AssistantDesignBenchmarkResultV1.model_validate(payload)
