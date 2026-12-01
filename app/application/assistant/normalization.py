"""Deterministic normalization of loosely generated blueprint payloads.

The flat generation schema lets the model choose any discriminator, which means
it can attach the wrong branch fields to a chosen type — a ``button`` carrying
``options``, a ``text`` carrying ``variant``, or a ``list`` missing its display
fields. These helpers repair the mechanical mistakes without changing intent,
and reject proposals that are structurally valid but functionally empty.

The allowed and required fields per variant are derived from the strict
``AppBlueprintV1`` contract, so this module cannot drift from it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from app.application.contracts.assistant import AppBlueprintV1

# Discriminator property names and their variant mapping, derived from the
# strict contract so the normalizer always agrees with the validator.
_VARIANTS: dict[str, dict[str, dict[str, Any]]] = {
    "type": {},
    "source": {},
}
_DISCRIMINATORS: dict[str, str] = {}


def _index_contract() -> None:
    definitions = AppBlueprintV1.model_json_schema().get("$defs", {})
    for name, body in definitions.items():
        if not isinstance(body, dict):
            continue
        properties = body.get("properties")
        if not isinstance(properties, dict):
            continue
        discriminator = properties.get("type")
        if not isinstance(discriminator, dict):
            continue
        const = discriminator.get("const")
        if not isinstance(const, str):
            continue
        allowed = set(properties.keys())
        required = set(body.get("required") or [])
        _VARIANTS["type"][const] = {"allowed": allowed, "required": required}
        _DISCRIMINATORS[name] = const


_index_contract()

# Content properties that may be renamed into a required one when the model
# picks a type but forgets the matching content property.
_CONTENT_ALTERNATES: dict[str, tuple[str, ...]] = {
    "text": ("label", "value", "content"),
    "label": ("text", "value"),
    "message": ("text", "value", "label"),
    "alt": ("text", "label"),
}

# Component types that carry no user-visible content of their own.
_INERT_COMPONENT_TYPES = frozenset({"divider", "icon"})


def normalize_blueprint_payload(
    payload: dict[str, Any],
    *,
    collection_fields: dict[str, list[str]] | None = None,
    available_rag_profiles: Mapping[str, tuple[str, ...]] | None = None,
) -> dict[str, Any]:
    """Repair mechanical field/type mismatches in a generated payload."""
    _normalize_design(payload)
    _normalize_rag_profiles(payload, available_rag_profiles or {})
    fields = collection_fields or {}
    screens = payload.get("screens")
    if not isinstance(screens, list):
        return payload
    for screen in screens:
        if not isinstance(screen, dict):
            continue
        _normalize_route_parameters(screen, fields)
        _normalize_record_fields(screen, fields)
        detail_key = _detail_screen_key(screens, screen)
        for component in _as_list(screen.get("components")):
            _normalize_component(component, fields, detail_key)
        for workflow in _as_list(screen.get("workflows")):
            for action in _as_list(workflow.get("actions")):
                _normalize_action(action, fields)
        _normalize_layout(screen)
    return payload


def _normalize_design(payload: dict[str, Any]) -> None:
    """Keep model-authored visual direction inside the allowlisted preset vocabulary."""
    defaults = {
        "style": "product",
        "palette": "indigo",
        "typography": "modern-sans",
        "radius": "soft",
        "density": "comfortable",
        "fieldStyle": "outline",
        "horizontalAlignment": "start",
        "verticalAlignment": "start",
        "surface": "plain",
    }
    allowed = {
        "style": {"product", "marketing", "editorial", "developer"},
        "palette": {
            "indigo",
            "ocean",
            "emerald",
            "amber",
            "rose",
            "violet",
            "slate",
            "monochrome",
        },
        "typography": {"modern-sans", "editorial-serif", "technical-mono"},
        "radius": {"sharp", "soft", "rounded", "pill"},
        "density": {"compact", "comfortable", "spacious"},
        "fieldStyle": {"outline", "underline", "filled"},
        "horizontalAlignment": {"start", "center"},
        "verticalAlignment": {"start", "center"},
        "surface": {"plain", "subtle", "outlined", "elevated"},
    }
    design = payload.get("design")
    if design is None:
        return
    if not isinstance(design, dict):
        payload["design"] = dict(defaults)
        return
    normalized: dict[str, str] = {}
    for name, default in defaults.items():
        value = design.get(name)
        normalized[name] = value if isinstance(value, str) and value in allowed[name] else default
    payload["design"] = normalized


def _normalize_layout(screen: dict[str, Any]) -> None:
    """Repair bounded mechanical mistakes in the flat layout declaration."""
    layout = screen.get("layout")
    if not isinstance(layout, list):
        return
    allowed_group = {
        "kind",
        "key",
        "layout",
        "parentKey",
        "order",
        "mainAxisAlignment",
        "crossAxisAlignment",
        "gap",
        "padding",
        "surface",
        "width",
    }
    allowed_component = {
        "kind",
        "key",
        "componentKey",
        "parentKey",
        "order",
        "width",
    }
    components = {
        item.get("key")
        for item in _as_list(screen.get("components"))
        if isinstance(item.get("key"), str)
    }
    cleaned: list[dict[str, Any]] = []
    for index, item in enumerate(layout[:200]):
        if not isinstance(item, dict):
            continue
        kind = item.get("kind")
        if kind not in {"group", "component"}:
            # Common model shorthand: a layout type denotes a group while a
            # componentKey denotes a component placement.
            kind = "component" if isinstance(item.get("componentKey"), str) else "group"
            item["kind"] = kind
        item.setdefault("order", index)
        if kind == "group":
            item.setdefault("layout", "column")
            _strip_disallowed(item, allowed_group)
        else:
            component_key = item.get("componentKey")
            if not isinstance(component_key, str) or component_key not in components:
                continue
            item.setdefault("key", f"place_{component_key}")
            _strip_disallowed(item, allowed_component)
        cleaned.append(item)
    screen["layout"] = cleaned


def _normalize_rag_profiles(
    payload: dict[str, Any],
    available: Mapping[str, tuple[str, ...]],
) -> None:
    """Keep explicit profile selections inside the configured allowlist.

    The model receives the same descriptors in its context; this is a mechanical
    guard against a hallucinated id or a capability mismatch. Empty selections are
    filled with the first available profile for that role so missing fields become
    a repairable quality issue instead of a hard contract failure.
    """
    if not available:
        return
    profiles = payload.get("ragProfiles")
    if not isinstance(profiles, dict):
        profiles = {}
    normalized: dict[str, str] = {}
    for role in ("embedding", "chat", "vector", "memory", "reranking"):
        candidates = available.get(role, ())
        if not candidates:
            continue
        value = profiles.get(role)
        if isinstance(value, str) and value in candidates:
            normalized[role] = value
        elif value is None and role in {"embedding", "chat", "vector"}:
            normalized[role] = candidates[0]
    if normalized:
        payload["ragProfiles"] = normalized


def _detail_screen_key(
    screens: list[dict[str, Any]],
    screen: dict[str, Any],
) -> str | None:
    """The screen that opens a single stored record, when there is exactly one."""
    screen_key = screen.get("key")
    candidates = [
        candidate.get("key")
        for candidate in screens
        if isinstance(candidate, dict)
        and candidate.get("key") != screen_key
        and _dynamic_segments(str(candidate.get("path", "")))
    ]
    return candidates[0] if len(candidates) == 1 else None


def _normalize_route_parameters(
    screen: dict[str, Any],
    collection_fields: dict[str, list[str]],
) -> None:
    """Point route parameters at a collection and segment that actually exist."""
    parameters = screen.get("routeParameters")
    if not isinstance(parameters, list):
        parameters = []
        screen["routeParameters"] = parameters
    segments = _dynamic_segments(str(screen.get("path", "")))
    for parameter in parameters:
        if not isinstance(parameter, dict):
            continue
        collection_key = parameter.get("collectionKey")
        if isinstance(collection_key, str) and collection_key not in collection_fields:
            resolved = _closest_collection_key(collection_key, collection_fields)
            if resolved is not None:
                parameter["collectionKey"] = resolved
        name = parameter.get("name")
        if not isinstance(name, str) or name in segments:
            continue
        # The model names the parameter after the collection rather than the
        # segment, so bind it to the segment the path actually declares.
        if len(segments) == 1:
            parameter["name"] = segments[0]
        else:
            for segment in segments:
                if segment.lower().startswith(name.lower()) or name.lower().startswith(
                    segment.lower()
                ):
                    parameter["name"] = segment
                    break
    if parameters or not segments:
        return
    # A screen that opens one record but declares no route parameter still
    # needs the segment bound, otherwise the detail screen can never show it.
    collection_key = _detail_collection_key(screen, collection_fields)
    if collection_key is None:
        return
    parameters.append(
        {
            "name": segments[0],
            "collectionKey": collection_key,
        }
    )


def _detail_collection_key(
    screen: dict[str, Any],
    collection_fields: dict[str, list[str]],
) -> str | None:
    """The collection a record-aware screen opens."""
    for component in _as_list(screen.get("components")):
        if component.get("type") != "list":
            continue
        collection_key = component.get("collectionKey")
        if isinstance(collection_key, str) and collection_key in collection_fields:
            return collection_key
    if len(collection_fields) == 1:
        return next(iter(collection_fields))
    return None


def _normalize_record_fields(
    screen: dict[str, Any],
    collection_fields: dict[str, list[str]],
) -> None:
    """Show the opened record's fields on a record-aware screen."""
    parameters = screen.get("routeParameters")
    if not isinstance(parameters, list) or not parameters:
        return
    collection_key = parameters[0].get("collectionKey") if isinstance(parameters[0], dict) else None
    if not isinstance(collection_key, str):
        return
    available = collection_fields.get(collection_key, [])
    if not available:
        return
    editable_fields: set[str] = set()
    for component in _as_list(screen.get("components")):
        if component.get("type") not in {"input", "dropdown"}:
            continue
        field_key = component.get("recordFieldKey")
        if not isinstance(field_key, str) or field_key not in available:
            field_key = _matching_editable_field(component, available)
            if field_key is not None:
                component["recordFieldKey"] = field_key
        if isinstance(field_key, str) and field_key in available:
            editable_fields.add(field_key)
    record_fields = screen.get("recordFields")
    if not isinstance(record_fields, list) or not record_fields:
        record_fields = []
        screen["recordFields"] = record_fields
    else:
        record_fields[:] = [
            field
            for field in record_fields
            if not isinstance(field, dict) or field.get("fieldKey") not in editable_fields
        ]
    known = {field.get("fieldKey") for field in record_fields if isinstance(field, dict)}
    for field_key in available:
        if field_key in known or field_key in editable_fields:
            continue
        record_fields.append({"key": f"record_{field_key}", "fieldKey": field_key})


def _matching_editable_field(component: dict[str, Any], available: list[str]) -> str | None:
    """Infer an editable route-field binding from conventional keys or labels."""
    candidates = [str(component.get("key") or ""), str(component.get("label") or "")]
    normalized_candidates = {
        _normalize_key(re.sub(r"^(edit|input|field)[_-]?", "", candidate, flags=re.IGNORECASE))
        for candidate in candidates
        if candidate
    }
    for field_key in available:
        if _normalize_key(field_key) in normalized_candidates:
            return field_key
    return None


def _closest_collection_key(
    collection_key: str,
    collection_fields: dict[str, list[str]],
) -> str | None:
    """Find the collection key a model most likely meant.

    Models frequently differ only by pluralization, so an exact match is tried
    first and a normalized comparison follows.
    """
    if not collection_fields:
        return None
    normalized = _normalize_key(collection_key)
    for candidate in collection_fields:
        if _normalize_key(candidate) == normalized:
            return candidate
    return None


def _normalize_key(value: str) -> str:
    simplified = value.replace("_", "").replace("-", "").lower()
    if simplified.endswith("ies") and len(simplified) > 3:
        return simplified[:-3] + "y"
    if simplified.endswith("s") and not simplified.endswith("ss") and len(simplified) > 1:
        return simplified[:-1]
    return simplified


def _normalize_component(
    component: dict[str, Any],
    collection_fields: dict[str, list[str]],
    detail_key: str | None = None,
) -> None:
    component_type = component.get("type")
    if not isinstance(component_type, str):
        return
    variant = _VARIANTS["type"].get(component_type)
    if variant is not None:
        if component_type == "list":
            _normalize_list(component, collection_fields, detail_key)
        elif component_type == "file-input":
            _normalize_file_input(component)
        elif component_type == "chat":
            _normalize_chat(component)
        _fill_required(component, variant["required"], component_type)
        _strip_disallowed(component, variant["allowed"])


_ALLOWED_FILE_TYPES = frozenset(
    {
        "text/plain",
        "text/markdown",
        "text/html",
        "application/pdf",
    }
)


def _normalize_file_input(component: dict[str, Any]) -> None:
    label = component.get("label")
    if not isinstance(label, str) or not label.strip():
        name = component.get("name")
        if isinstance(name, str) and name.strip():
            component["label"] = name
    accept = component.get("accept")
    if isinstance(accept, list):
        filtered = [
            value for value in accept if isinstance(value, str) and value in _ALLOWED_FILE_TYPES
        ]
        component["accept"] = filtered or sorted(_ALLOWED_FILE_TYPES)
    else:
        component["accept"] = sorted(_ALLOWED_FILE_TYPES)


def _normalize_chat(component: dict[str, Any]) -> None:
    title = component.get("title")
    if not isinstance(title, str) or not title.strip():
        name = component.get("name")
        if isinstance(name, str) and name.strip():
            component["title"] = name
    if not isinstance(component.get("showCitations"), bool):
        component["showCitations"] = True


def _normalize_list(
    component: dict[str, Any],
    collection_fields: dict[str, list[str]],
    detail_key: str | None = None,
) -> None:
    """Bind a list to its collection and make its display fields resolvable."""
    collection_key = component.get("collectionKey")
    if (not isinstance(collection_key, str) or not collection_key) and len(collection_fields) == 1:
        # A list with no collection can only be bound when exactly one exists.
        collection_key = next(iter(collection_fields))
        component["collectionKey"] = collection_key
    available = collection_fields.get(str(collection_key), [])
    display = component.get("displayFieldKeys")
    if not isinstance(display, list) or not display:
        # A list states its displayed fields as a plain list of field names.
        for alternate in ("fields", "displayFields", "fieldKeys"):
            candidate = component.get(alternate)
            if isinstance(candidate, list) and candidate:
                display = candidate
                break
    if isinstance(display, list) and display:
        filtered = [key for key in display if key in available]
        component["displayFieldKeys"] = filtered or list(available[:1])
    elif available:
        component["displayFieldKeys"] = list(available[:1])
    empty_text = component.get("emptyText")
    if not isinstance(empty_text, str) or not empty_text.strip():
        for alternate in ("placeholder", "emptyLabel"):
            candidate = component.get(alternate)
            if isinstance(candidate, str) and candidate.strip():
                component["emptyText"] = candidate
                break
    items = component.get("items")
    if isinstance(items, list) and items:
        for item in items:
            if not isinstance(item, dict):
                continue
            field_key = item.get("fieldKey")
            if available and field_key not in available:
                item["fieldKey"] = available[0]
            if detail_key and not item.get("onSelectScreenKey"):
                item["onSelectScreenKey"] = detail_key
    elif available:
        # A list with no row template renders nothing, so give it one row per
        # primary/secondary displayed field so the list shows useful records
        # without turning each repeated row into an unstructured wall of text.
        component["items"] = [
            {"key": f"item_{field_key}", "fieldKey": field_key} for field_key in list(available[:2])
        ]
        if detail_key:
            for item in component["items"]:
                item["onSelectScreenKey"] = detail_key


def _normalize_action(
    action: dict[str, Any],
    collection_fields: dict[str, list[str]],
) -> None:
    action_type = action.get("type")
    if not isinstance(action_type, str):
        return
    variant = _VARIANTS["type"].get(action_type)
    if variant is not None:
        if action_type == "ingest-document":
            _rename_first(
                action, "fileInputKey", ("componentKey", "fileInput", "targetComponentKey")
            )
        elif action_type in {"answer-with-documents", "chat-message"}:
            _rename_first(action, "chatKey", ("componentKey", "chat", "targetComponentKey"))
            if action_type == "chat-message":
                _rename_first(action, "text", ("message", "value", "label"))
        _fill_required(action, variant["required"], action_type)
        _strip_disallowed(action, variant["allowed"])
    if action_type in {"insert-record", "update-record"}:
        _normalize_record_values(action, collection_fields)


def _normalize_record_values(
    action: dict[str, Any],
    collection_fields: dict[str, list[str]],
) -> None:
    available = collection_fields.get(str(action.get("collectionKey")), [])
    values = action.get("values")
    if not isinstance(values, dict) or not available:
        return
    cleaned: dict[str, Any] = {}
    for field_key, value in values.items():
        if field_key not in available:
            continue
        cleaned[field_key] = value
    if cleaned:
        action["values"] = cleaned


def _strip_disallowed(container: dict[str, Any], allowed: set[str]) -> None:
    for name in list(container.keys()):
        if name in allowed:
            continue
        del container[name]


def _fill_required(
    container: dict[str, Any],
    required: set[str],
    variant: str,
) -> None:
    for name in required:
        if name in container:
            continue
        if name == "label":
            if not _rename_first(container, "label", ("text", "value")):
                options = container.get("options")
                if isinstance(options, list) and options:
                    first = options[0]
                    if isinstance(first, str) and first.strip():
                        container["label"] = first
        elif name == "text":
            _rename_first(container, "text", ("label", "value", "content"))
        elif name == "message":
            _rename_first(container, "message", ("text", "value", "label"))
        elif name == "alt":
            _rename_first(container, "alt", ("text", "label"))
        elif name == "options":
            label = container.get("label")
            if isinstance(label, str) and label.strip():
                container["options"] = [label]
        elif name == "variant" and variant == "button":
            container["variant"] = "solid"


def _rename_first(
    container: dict[str, Any],
    target: str,
    alternates: tuple[str, ...],
) -> bool:
    for alternate in alternates:
        value = container.get(alternate)
        if isinstance(value, str) and value.strip():
            container[target] = value
            del container[alternate]
            return True
    return False


def blueprint_semantic_issues(blueprint: Any) -> list[str]:
    """Return human-readable reasons a validated blueprint is not usable."""
    issues: list[str] = []
    screens = list(getattr(blueprint, "screens", []))
    screen_keys = {getattr(screen, "key", "") for screen in screens}
    for screen in screens:
        screen_key = getattr(screen, "key", "screen")
        components = list(getattr(screen, "components", []))
        if not components:
            issues.append(f"Screen '{screen_key}' has no components.")
            continue
        meaningful = [
            component
            for component in components
            if getattr(component, "type", "") not in _INERT_COMPONENT_TYPES
        ]
        if not meaningful:
            issues.append(
                f"Screen '{screen_key}' only contains dividers, so it renders as an empty app."
            )
        for component in components:
            if getattr(component, "type", "") != "list":
                continue
            if not getattr(component, "items", None):
                issues.append(
                    f"Screen '{screen_key}' has a list without an item template, "
                    "so the list renders no rows."
                )
        issues.extend(_rag_widget_issues(screen))
        bound = {parameter.name for parameter in getattr(screen, "routeParameters", []) or []}
        for segment in _dynamic_segments(getattr(screen, "path", "")):
            if segment not in bound:
                issues.append(
                    f"Screen '{screen_key}' uses route segment ':{segment}' without binding "
                    "it to a record. Add a route parameter for it."
                )
    if not screens:
        issues.append("The proposal has no screens.")
        return issues
    if len(screens) > 1:
        home = next((screen for screen in screens if getattr(screen, "path", "") == "/"), None)
        edges = _navigation_edges(blueprint, screen_keys)
        if home is None:
            issues.append("A multi-screen app needs one home screen at path '/'.")
        elif not any(edges.values()):
            issues.append(
                "The proposal has several screens but no workflow that navigates between them, "
                "so the user cannot reach the other screens."
            )
        else:
            reachable = _reachable_screens(getattr(home, "key", ""), edges)
            unreachable = sorted(screen_keys - reachable)
            if unreachable:
                issues.append(
                    "These screens are unreachable from the home screen: "
                    + ", ".join(f"'{key}'" for key in unreachable)
                    + ". Add navigation to them."
                )
    issues.extend(_required_insert_issues(blueprint))
    issues.extend(_record_context_issues(blueprint))
    return issues


def _rag_widget_issues(screen: Any) -> list[str]:
    """Reject RAG widgets that are present but have no working workflow."""
    issues: list[str] = []
    screen_key = getattr(screen, "key", "screen")
    components = list(getattr(screen, "components", []) or [])
    component_by_key = {getattr(component, "key", ""): component for component in components}
    actions = [
        action
        for workflow in getattr(screen, "workflows", []) or []
        for action in getattr(workflow, "actions", []) or []
    ]
    action_types = {getattr(action, "type", "") for action in actions}
    file_inputs = {
        key
        for key, component in component_by_key.items()
        if getattr(component, "type", "") == "file-input"
    }
    chats = {
        key
        for key, component in component_by_key.items()
        if getattr(component, "type", "") == "chat"
    }
    if file_inputs and "ingest-document" not in action_types:
        issues.append(
            f"Screen '{screen_key}' has a file upload but no ingest-document workflow, "
            "so choosing a file would do nothing."
        )
    if chats and not action_types.intersection({"answer-with-documents", "chat-message"}):
        issues.append(
            f"Screen '{screen_key}' has a chat widget but no answer-with-documents or "
            "chat-message workflow."
        )
    for action in actions:
        action_type = getattr(action, "type", "")
        if action_type == "ingest-document":
            key = getattr(action, "fileInputKey", None)
            if key not in file_inputs:
                issues.append(
                    f"Screen '{screen_key}' has an ingest-document action that does not "
                    "reference a file-input component."
                )
        if action_type in {"answer-with-documents", "chat-message"}:
            key = getattr(action, "chatKey", None)
            if key not in chats:
                issues.append(
                    f"Screen '{screen_key}' has a {action_type} action that does not "
                    "reference a chat component."
                )
    return issues


def _navigation_edges(blueprint: Any, screen_keys: set[str]) -> dict[str, set[str]]:
    edges: dict[str, set[str]] = {key: set() for key in screen_keys}
    for screen in getattr(blueprint, "screens", []):
        source = getattr(screen, "key", "")
        for workflow in getattr(screen, "workflows", []) or []:
            for action in getattr(workflow, "actions", []) or []:
                if getattr(action, "type", "") != "navigate":
                    continue
                target = getattr(action, "targetScreenKey", None)
                if target and target in screen_keys:
                    edges.setdefault(source, set()).add(target)
        for component in getattr(screen, "components", []):
            for item in getattr(component, "items", []) or []:
                target = getattr(item, "onSelectScreenKey", None)
                if target and target in screen_keys:
                    edges.setdefault(source, set()).add(target)
    # The compiler only auto-navigates to chat screens that no explicit navigate
    # workflow already targets, so reachability must mirror that condition.
    if any(
        getattr(action, "type", "") == "ingest-document"
        for candidate in getattr(blueprint, "screens", [])
        for workflow in getattr(candidate, "workflows", []) or []
        for action in getattr(workflow, "actions", []) or []
    ):
        chat_screens = {
            getattr(screen, "key", "")
            for screen in getattr(blueprint, "screens", [])
            if any(
                getattr(component, "type", "") == "chat"
                for component in getattr(screen, "components", [])
            )
        }
        explicit_targets = set().union(*edges.values()) if edges else set()
        auto_screens = chat_screens - explicit_targets
        for source in edges:
            edges[source].update(auto_screens - {source})
    return edges


def _reachable_screens(home_key: str, edges: dict[str, set[str]]) -> set[str]:
    reachable: set[str] = set()
    pending = [home_key]
    while pending:
        current = pending.pop()
        if current in reachable:
            continue
        reachable.add(current)
        pending.extend(edges.get(current, set()) - reachable)
    return reachable


def _required_insert_issues(blueprint: Any) -> list[str]:
    required_by_collection = {
        getattr(collection, "key", ""): {
            getattr(field, "key", "")
            for field in getattr(collection, "fields", [])
            if getattr(field, "required", False)
        }
        for collection in getattr(blueprint, "collections", [])
    }
    issues: list[str] = []
    for screen in getattr(blueprint, "screens", []):
        for workflow in getattr(screen, "workflows", []) or []:
            for action in getattr(workflow, "actions", []) or []:
                if getattr(action, "type", "") != "insert-record":
                    continue
                collection_key = getattr(action, "collectionKey", "")
                required = required_by_collection.get(collection_key, set())
                values = set(getattr(action, "values", {}).keys())
                missing = sorted(required - values)
                if missing:
                    issues.append(
                        f"Insert workflow '{getattr(workflow, 'key', 'workflow')}' does not map "
                        f"required fields for collection '{collection_key}': {', '.join(missing)}."
                    )
    return issues


def _record_context_issues(blueprint: Any) -> list[str]:
    """Reject list-item expressions where blueprint v1 has no repeated-row trigger.

    List row navigation is represented by ``onSelectScreenKey`` and compiled separately.
    Explicit update/delete/record-aware navigation workflows are safe on a route-aware
    detail screen, where the compiler resolves ``route.recordId``.
    """
    issues: list[str] = []
    for screen in getattr(blueprint, "screens", []):
        route_collections = {
            getattr(parameter, "collectionKey", "")
            for parameter in getattr(screen, "routeParameters", []) or []
        }
        for workflow in getattr(screen, "workflows", []) or []:
            for action in getattr(workflow, "actions", []) or []:
                action_type = getattr(action, "type", "")
                collection_key = getattr(action, "collectionKey", "")
                record_context = getattr(action, "recordContext", None)
                if record_context is not None:
                    collection_key = getattr(record_context, "collectionKey", "")
                if action_type not in {"update-record", "delete-record", "navigate"}:
                    continue
                if action_type == "navigate" and record_context is None:
                    continue
                if collection_key in route_collections:
                    continue
                issues.append(
                    f"Workflow '{getattr(workflow, 'key', 'workflow')}' uses {action_type} "
                    "without route record context. Put this action on a detail screen with a "
                    "matching route parameter; use list item onSelectScreenKey to open records."
                )
    return issues


def _dynamic_segments(path: str) -> list[str]:
    return re.findall(r":([A-Za-z][A-Za-z0-9]*)", path)


def _as_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]
