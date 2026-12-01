from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from app.application.assistant.compiler import CompiledBlueprint, compile_blueprint
from app.application.assistant.verification import verify_compiled_blueprint
from app.application.contracts.assistant import AppBlueprintV1
from app.application.contracts.assistant_benchmark import AssistantDesignBenchmarkResultV1
from app.application.projects.validation import validate_project_document

FIXTURES = Path(__file__).parents[1] / "fixtures" / "assistant_design"


def _json_value(value: Any) -> Any:
    return json.loads(
        json.dumps(
            value,
            default=lambda item: item.isoformat().replace("+00:00", "Z"),
        )
    )


def _compile_recorded_blueprint() -> CompiledBlueprint:
    baseline = FIXTURES / "v1"
    blueprint = AppBlueprintV1.model_validate_json(
        (baseline / "task-board.blueprint.json").read_text(encoding="utf-8")
    )
    context = json.loads((baseline / "task-board.compiler-context.json").read_text("utf-8"))
    return compile_blueprint(
        blueprint,
        project_id=context["projectId"],
        project_name=context["projectName"],
        project_type=context["projectType"],
        base_revision=context["baseRevision"],
        created_at=datetime.fromisoformat(context["createdAt"].replace("Z", "+00:00")),
        updated_at=datetime.fromisoformat(context["updatedAt"].replace("Z", "+00:00")),
    )


@pytest.mark.unit
def test_task_board_reference_matches_approved_provenance() -> None:
    reference = FIXTURES / "references" / "task-board.jpg"
    provenance = json.loads(
        (FIXTURES / "references" / "task-board.provenance.json").read_text("utf-8")
    )

    data = reference.read_bytes()
    assert len(data) == provenance["bytes"] == 50_223
    assert hashlib.sha256(data).hexdigest() == provenance["sha256"]
    assert data.startswith(b"\xff\xd8\xff")


@pytest.mark.unit
def test_recorded_v1_task_board_baseline_is_deterministic_and_valid() -> None:
    compiled = _compile_recorded_blueprint()
    expected = json.loads(
        (FIXTURES / "v1" / "task-board.compiled.json").read_text(encoding="utf-8")
    )
    actual = {
        "document": _json_value(compiled.document),
        "collections": [
            {
                "id": collection.id,
                "key": collection.key,
                "name": collection.name,
                "identifier": {
                    "key": collection.identifier.key,
                    "type": collection.identifier.type,
                    "generation": collection.identifier.generation,
                },
                "fields": [
                    {
                        "id": field.id,
                        "key": field.key,
                        "label": field.label,
                        "type": field.type,
                        "required": field.required,
                    }
                    for field in collection.fields
                ],
            }
            for collection in compiled.collections
        ],
    }

    assert actual == expected
    assert compiled.document["schemaVersion"] == 14
    validate_project_document(
        compiled.document,
        project_id="project_phase0_task_board",
        name="Task Board Baseline",
        created_at=datetime.fromisoformat("2026-11-24T00:00:00+00:00"),
        updated_at=datetime.fromisoformat("2026-11-24T00:00:00+00:00"),
    )
    report = verify_compiled_blueprint(compiled)
    assert report.passed is True
    assert report.issues == ()


@pytest.mark.unit
def test_v1_baseline_records_known_capability_gaps_without_fixture_specific_rules() -> None:
    observation = json.loads(
        (FIXTURES / "references" / "task-board.observation.json").read_text("utf-8")
    )
    blueprint = json.loads(
        (FIXTURES / "v1" / "task-board.blueprint.json").read_text(encoding="utf-8")
    )

    assert observation["expectedFrameCount"] == 3
    assert [screen["key"] for screen in blueprint["screens"]] == ["home", "create", "detail"]
    assert "seed-data" in observation["genericCapabilities"]
    assert "seedRecords" not in blueprint
    assert all("defaultTheme" not in screen for screen in blueprint["screens"])


@pytest.mark.unit
def test_recorded_v1_benchmark_is_aggregate_only() -> None:
    raw = (FIXTURES / "v1" / "task-board.benchmark.json").read_text(encoding="utf-8")
    result = AssistantDesignBenchmarkResultV1.model_validate_json(raw)

    assert result.status == "review-incomplete"
    assert result.pipelineVersion == 1
    assert result.referenceBytes == 50_223
    content_fields = {"prompt", "contentBase64", "blueprint", "providerResponse", "ocrText"}
    assert not (content_fields & set(json.loads(raw)))
