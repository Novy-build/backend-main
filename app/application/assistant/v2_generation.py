"""Bounded V2 blueprint authoring and deterministic semantic repair."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.application.assistant.v2_blueprint import compile_v2_blueprint
from app.application.assistant.v2_normalization import align_screen_intents
from app.application.assistant.v2_seed import project_seed_data
from app.application.assistant.verification import verify_compiled_blueprint
from app.application.contracts.assistant_v2 import AppBlueprintV2
from app.domain.entities.project import Project
from app.domain.errors import InvalidAssistantProposalError, InvalidAssistantResponseError


def build_v2_generation_schema() -> dict[str, Any]:
    """Return the V2 JSON schema with the V1 component unions flattened."""
    from app.application.contracts.assistant_generation import build_generation_schema

    schema = build_generation_schema()
    strict = AppBlueprintV2.model_json_schema()
    properties = dict(schema.get("properties", {}))
    for key in ("designSystem", "screenIntents", "seedRecords", "rationale"):
        if key in strict.get("properties", {}):
            properties[key] = strict["properties"][key]
    result = {**schema, "properties": properties}
    extra_required = {"designSystem", "screenIntents", "seedRecords", "rationale"}
    result["required"] = sorted(set(schema.get("required", [])) | extra_required)
    return result


def finalize_v2_blueprint(
    payload: dict[str, Any],
    *,
    project: Project,
    base_revision: int,
) -> tuple[AppBlueprintV2, Any, tuple[str, ...], tuple[str, ...]]:
    """Validate, compile, and verify a V2 draft.

    Returns the blueprint, deterministic compilation, seed exclusions, and a
    bounded list of machine-readable issues. Draft model bodies never leave
    this function.
    """
    try:
        blueprint = AppBlueprintV2.model_validate(payload)
    except (PydanticValidationError, ValueError) as exc:
        raise InvalidAssistantResponseError(
            "The assistant returned an invalid V2 app proposal.",
            details={"stage": "blueprint", "issues": [{"message": str(exc)[:300]}]},
        ) from exc
    if not blueprint.screens or any(not screen.components for screen in blueprint.screens):
        raise InvalidAssistantProposalError("Every proposed screen must contain components.")
    seed_data = project_seed_data(blueprint)
    compiled_v2 = compile_v2_blueprint(
        blueprint,
        project_id=project.id,
        project_name=project.name,
        project_type=project.project_type,
        base_revision=base_revision,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )
    verification = verify_compiled_blueprint(compiled_v2.compiled)
    issues: list[str] = []
    if not verification.passed:
        issues.extend(issue.message for issue in verification.issues[:8])
    if not issues:
        return (
            compiled_v2.blueprint,
            compiled_v2.compiled,
            seed_data.exclusions,
            (),
        )
    return blueprint, compiled_v2.compiled, seed_data.exclusions, tuple(issues)


def merge_v2_repair_payload(
    baseline: AppBlueprintV2,
    revision: dict[str, Any],
) -> dict[str, Any]:
    """Keep validated semantic content; apply only bounded V2 design changes."""
    baseline_payload: dict[str, Any] = json.loads(baseline.model_dump_json(exclude_none=True))
    payload: dict[str, Any] = deepcopy(baseline_payload)
    for key in ("designSystem", "screenIntents", "seedRecords", "rationale"):
        if key in revision:
            payload[key] = revision[key]
    align_screen_intents(payload, fallback=baseline_payload)
    return payload

