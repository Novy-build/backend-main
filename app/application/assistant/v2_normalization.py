"""Canonical normalization for V2 blueprint intent payloads."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def align_screen_intents(
    payload: dict[str, Any], *, fallback: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Make screen intents match blueprint screens exactly in order and count.

    Model-authored or repaired ``screenIntents`` may arrive reordered, incomplete,
    or with extra keys. Blueprint screens are authoritative: matching intents are
    reused in blueprint order, missing ones come from ``fallback``, and unknown
    intents are dropped. This is structural normalization only; field-level
    validity remains the strict contract's responsibility.
    """
    screens = payload.get("screens")
    intents = payload.get("screenIntents")
    if not isinstance(screens, list) or not isinstance(intents, list):
        return payload

    screen_keys: list[str] = []
    for screen in screens:
        if isinstance(screen, dict) and isinstance(screen.get("key"), str):
            screen_keys.append(screen["key"])
    candidates: dict[str, list[dict[str, Any]]] = {}
    for item in intents:
        if isinstance(item, dict) and isinstance(item.get("key"), str):
            candidates.setdefault(item["key"], []).append(item)

    fallback_by_key: dict[str, dict[str, Any]] = {}
    if isinstance(fallback, dict) and isinstance(fallback.get("screenIntents"), list):
        for item in fallback["screenIntents"]:
            if isinstance(item, dict) and isinstance(item.get("key"), str):
                fallback_by_key.setdefault(item["key"], item)

    aligned: list[dict[str, Any]] = []
    for key in screen_keys:
        queue = candidates.get(key, [])
        match = queue.pop(0) if queue else fallback_by_key.get(key)
        if match is not None:
            aligned.append(deepcopy(match))
    payload["screenIntents"] = aligned
    return payload


def canonicalize_v2_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Impose a stable ordering so equivalent V2 inputs compile identically.

    This does not reinterpret intent: it only orders sibling declarations by
    their declared order/key. The strict ``AppBlueprintV2`` validation remains
    the authority for references, types, and bounds.
    """
    align_screen_intents(payload)
    intents = payload.get("screenIntents")
    if not isinstance(intents, list):
        return payload
    for intent in intents:
        if not isinstance(intent, dict):
            continue
        for field in ("layoutGroups", "placements", "repeatedRows", "textBindings"):
            items = intent.get(field)
            if isinstance(items, list):
                intent[field] = sorted(
                    (item for item in items if isinstance(item, dict)),
                    key=lambda item: (
                        item.get("order", 0) if isinstance(item.get("order", 0), int) else 0,
                        str(item.get("key", item.get("componentKey", ""))),
                    ),
                )
    return payload
