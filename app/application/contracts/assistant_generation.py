"""Flat generation schema for constrained decoding.

The strict ``AppBlueprintV1`` contract uses a nine-branch discriminated union for
components and another for actions. Local grammar-constrained decoding does not
reliably select a branch from a union that large: every component collapses to
the branch with the fewest required properties, so a request for a notes app
yields only dividers.

This module derives a *flat* schema from the same strict contract. Each union
becomes a single object whose discriminator is an enum and whose branch-specific
properties are optional siblings. The model then chooses the discriminator
itself, while the strict contract remains the validation authority.
"""

from __future__ import annotations

from typing import Any

from app.application.contracts.assistant import AppBlueprintV1

_GENERATION_SCHEMA: dict[str, Any] | None = None


def build_generation_schema() -> dict[str, Any]:
    """Return the flat schema used for constrained decoding."""
    global _GENERATION_SCHEMA
    if _GENERATION_SCHEMA is None:
        strict = AppBlueprintV1.model_json_schema()
        definitions = strict.get("$defs", {})
        flat = _flatten(strict, definitions)
        flat.pop("$defs", None)
        _GENERATION_SCHEMA = flat
    return _GENERATION_SCHEMA


def _flatten(node: Any, definitions: dict[str, Any]) -> Any:
    if isinstance(node, list):
        return [_flatten(item, definitions) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        name = str(node["$ref"]).rsplit("/", 1)[-1]
        target = definitions.get(name)
        if target is None:
            return node
        merged = _flatten(target, definitions)
        return merged
    if "oneOf" in node or "anyOf" in node:
        merged = _merge_union(node, definitions)
        if merged is not None:
            return merged
    result: dict[str, Any] = {}
    for key, value in node.items():
        if key in {"$defs", "discriminator", "default"}:
            continue
        result[key] = _flatten(value, definitions)
    return result


def _merge_union(node: dict[str, Any], definitions: dict[str, Any]) -> dict[str, Any] | None:
    """Flatten a discriminated union into one object with an enum discriminator."""
    branches = node.get("oneOf") or node.get("anyOf")
    if not isinstance(branches, list) or not branches:
        return None
    discriminator = node.get("discriminator")
    if not isinstance(discriminator, dict):
        return None
    property_name = discriminator.get("propertyName")
    if not isinstance(property_name, str):
        return None

    resolved: list[dict[str, Any]] = []
    for branch in branches:
        if not isinstance(branch, dict):
            return None
        target = branch.get("$ref")
        if not isinstance(target, str):
            return None
        definition = definitions.get(target.rsplit("/", 1)[-1])
        if not isinstance(definition, dict):
            return None
        resolved.append(definition)
    if not resolved:
        return None

    discriminator_values: list[str] = []
    properties: dict[str, Any] = {}
    required_sets: list[set[str]] = []
    for definition in resolved:
        definition_properties = definition.get("properties")
        if not isinstance(definition_properties, dict):
            return None
        required = definition.get("required")
        required_sets.append(set(required) if isinstance(required, list) else set())
        for name, schema in definition_properties.items():
            if name == property_name:
                continue
            if name not in properties:
                properties[name] = _flatten(schema, definitions)
        discriminator_schema = definition_properties.get(property_name)
        if isinstance(discriminator_schema, dict):
            const = discriminator_schema.get("const")
            if isinstance(const, str):
                discriminator_values.append(const)
    if not discriminator_values:
        return None

    properties[property_name] = {"type": "string", "enum": discriminator_values}
    common_required: set[str] = set.intersection(*required_sets) if required_sets else set()
    common_required.add(property_name)
    return {
        "type": "object",
        "properties": properties,
        "required": sorted(common_required),
        "additionalProperties": False,
    }
