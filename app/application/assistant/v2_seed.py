"""Bounded seed-record projection for accepted V2 assistant proposals."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from app.application.contracts.assistant_v2 import AppBlueprintV2
from app.domain.entities.app_data import DataValue

SENSITIVE_KEY_PATTERN = re.compile(r"(secret|token|password|apikey|api_key|privatekey)", re.I)
MAX_SEED_RECORDS_PER_COLLECTION = 50
MAX_SEED_RECORDS_TOTAL = 200


@dataclass(frozen=True, slots=True)
class CompiledSeedData:
    records: dict[str, tuple[dict[str, DataValue], ...]]
    exclusions: tuple[str, ...]
    count: int

    def preview(self) -> dict[str, list[dict[str, DataValue]]]:
        return {
            collection: [dict(values) for values in records]
            for collection, records in self.records.items()
        }


def project_seed_data(blueprint: AppBlueprintV2) -> CompiledSeedData:
    """Validate and sanitize seed records without mutating the blueprint."""
    fields_by_collection = {
        collection.key: {field.key: field for field in collection.fields}
        for collection in blueprint.collections
    }
    records: dict[str, tuple[dict[str, DataValue], ...]] = {}
    exclusions: list[str] = []
    total = 0
    for collection_key, candidates in blueprint.seedRecords.items():
        fields = fields_by_collection[collection_key]
        accepted: list[dict[str, DataValue]] = []
        for record in candidates:
            values = dict(record.values)
            dropped = [key for key in values if SENSITIVE_KEY_PATTERN.search(key)]
            for key in dropped:
                values.pop(key)
                exclusions.append(
                    f"{collection_key}.{key} was excluded from automatic seeding because it looks "
                    "like a credential or token."
                )
            missing_required = [
                key for key, field in fields.items() if field.required and key not in values
            ]
            if missing_required:
                exclusions.append(
                    f"A {collection_key} seed record was excluded because required field "
                    f"{missing_required[0]!r} was removed or missing."
                )
                continue
            if set(values) - set(fields):
                exclusions.append(
                    f"A {collection_key} seed record was excluded because it used an unknown field."
                )
                continue
            validate_seed_values(collection_key, values, fields)
            accepted.append(values)
        total += len(accepted)
        records[collection_key] = tuple(accepted)
    if total > MAX_SEED_RECORDS_TOTAL:
        raise ValueError(f"Seed records are limited to {MAX_SEED_RECORDS_TOTAL} per proposal.")
    return CompiledSeedData(records=records, exclusions=tuple(exclusions), count=total)


def assistant_record_id(
    project_id: str,
    collection_id: str,
    index: int,
    values: dict[str, DataValue],
) -> str:
    """Derive a backend-owned immutable record id for one seed row."""
    canonical = json.dumps(values, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    digest = hashlib.sha256(
        f"{project_id}:{collection_id}:{index}:{canonical}".encode()
    ).hexdigest()[:24]
    return f"assistant_record_{digest}"


def validate_seed_values(
    collection_key: str,
    values: dict[str, DataValue],
    fields: dict[str, Any],
) -> None:
    for key, value in values.items():
        field_type = fields[key].type
        if value is None:
            continue
        if field_type == "text" and not isinstance(value, str):
            raise ValueError(f"{collection_key}.{key} must be text.")
        if field_type == "number" and (
            isinstance(value, bool) or not isinstance(value, (int, float))
        ):
            raise ValueError(f"{collection_key}.{key} must be a number.")
        if field_type == "boolean" and not isinstance(value, bool):
            raise ValueError(f"{collection_key}.{key} must be a boolean.")
        if field_type == "date" and not (
            isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
        ):
            raise ValueError(f"{collection_key}.{key} must be an ISO date.")
