"""Deterministic AppBlueprint v1 to Project v13 compilation."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.application.assistant.design_tokens import (
    compile_design_system,
    design_density_values,
    field_style_for_design,
)
from app.application.contracts.assistant import (
    AnswerWithDocumentsAction,
    AppBlueprintV1,
    BlueprintAction,
    BlueprintAppearance,
    BlueprintCollection,
    BlueprintComponent,
    BlueprintDesign,
    BlueprintDesignChange,
    BlueprintLayoutComponent,
    BlueprintLayoutGroup,
    BlueprintRagProfiles,
    BlueprintScreen,
    BlueprintValue,
    ButtonComponent,
    ChangeTextAction,
    ChatComponent,
    ChatMessageAction,
    CheckboxComponent,
    ComponentValue,
    DeleteRecordAction,
    DividerComponent,
    DropdownComponent,
    FileInputComponent,
    IconComponent,
    ImageComponent,
    IngestDocumentAction,
    InputComponent,
    InsertRecordAction,
    ListComponent,
    ListItemValue,
    NavigateAction,
    RefreshCollectionAction,
    SetComponentValueAction,
    ShowMessageAction,
    SwitchComponent,
    TextComponent,
    UpdateRecordAction,
)
from app.application.projects.validation import (
    SUPPORTED_PROJECT_SCHEMA_VERSION,
    default_record_identifier_key,
    validate_fields,
    validate_project_document,
    validate_record_identifier,
)
from app.domain.entities.app_data import DataField, RecordIdentifier
from app.domain.errors import InvalidAssistantProposalError

CURRENT_ITEM_ID_FIELD = "$id"
_APP_VIEWPORT_HEIGHT = 780.0
_APP_COMPACT_TOP = 24.0
_APP_COMPACT_GAP = 8.0


@dataclass(frozen=True, slots=True)
class CompiledCollection:
    id: str
    name: str
    fields: tuple[DataField, ...]
    identifier: RecordIdentifier
    key: str = ""


@dataclass(frozen=True, slots=True)
class CompiledBlueprint:
    document: dict[str, Any]
    collections: tuple[CompiledCollection, ...]
    # ``(screen key, component key) -> compiled node id`` for every authored
    # component, including components nested inside layout groups. Later
    # lowering steps (for example V2 reference intent) translate intent-space
    # component keys into Project-space node ids through this map instead of
    # re-deriving the id scheme.
    node_ids: Mapping[tuple[str, str], str] = field(default_factory=dict)


def compile_blueprint(
    blueprint: AppBlueprintV1,
    *,
    project_id: str,
    project_name: str,
    project_type: str,
    base_revision: int,
    created_at: datetime,
    updated_at: datetime,
    palette: Mapping[str, str] | None = None,
) -> CompiledBlueprint:
    seed = f"{project_id}:{base_revision}"
    design_system = compile_design_system(blueprint.design)
    # Callers that replace the design system after compilation (the V2
    # intent path does) pass their palette so literal component colors such as
    # divider values match the palette the document will actually ship.
    palette_colors: Mapping[str, str] = palette or design_system["colors"]
    collection_ids = {
        collection.key: _id("collection", seed, collection.key)
        for collection in blueprint.collections
    }
    field_ids = {
        (collection.key, field.key): _id("field", seed, collection.key, field.key)
        for collection in blueprint.collections
        for field in collection.fields
    }
    screen_ids = {screen.key: _id("screen", seed, screen.key) for screen in blueprint.screens}
    chat_screen_keys = {
        screen.key
        for screen in blueprint.screens
        if any(isinstance(component, ChatComponent) for component in screen.components)
    }
    explicit_chat_navigations = {
        action.targetScreenKey
        for screen in blueprint.screens
        for workflow in screen.workflows
        for action in workflow.actions
        if isinstance(action, NavigateAction) and action.targetScreenKey in chat_screen_keys
    }
    _require_bound_routes(blueprint)

    compiled_collections = tuple(
        _compile_collection(collection, collection_ids, field_ids)
        for collection in blueprint.collections
    )
    screens = [
        _compile_screen(
            screen,
            seed=seed,
            project_type=project_type,
            screen_ids=screen_ids,
            collection_ids=collection_ids,
            field_ids=field_ids,
            blueprint_collections=compiled_collections,
            design=blueprint.design,
            design_system=design_system,
            chat_screen_keys=chat_screen_keys,
            explicit_chat_navigations=explicit_chat_navigations,
            rag_profiles=blueprint.ragProfiles,
            design_changes=blueprint.designChanges,
            palette_colors=palette_colors,
        )
        for screen in blueprint.screens
    ]
    compiled_screens = [screen for screen, _ in screens]
    node_ids = {
        (blueprint_screen.key, component_key): node_id
        for blueprint_screen, (_, component_ids) in zip(
            blueprint.screens, screens, strict=True
        )
        for component_key, node_id in component_ids.items()
    }
    raw_document = {
        "schemaVersion": SUPPORTED_PROJECT_SCHEMA_VERSION,
        "id": project_id,
        "name": project_name,
        "projectType": project_type,
        "createdAt": created_at,
        "updatedAt": updated_at,
        "designSystem": design_system,
        "screens": compiled_screens,
    }
    _, canonical = validate_project_document(
        raw_document,
        project_id=project_id,
        name=project_name,
        created_at=created_at,
        updated_at=updated_at,
    )
    return CompiledBlueprint(
        document=canonical,
        collections=compiled_collections,
        node_ids=node_ids,
    )


def _require_bound_routes(blueprint: AppBlueprintV1) -> None:
    """Reject dynamic paths that no route parameter binds to a record.

    An unbound ``:id`` segment produces a screen the generated application cannot
    populate, so the proposal is rejected instead of being saved as an app that
    silently shows nothing.
    """
    for screen in blueprint.screens:
        segments = re.findall(r":([A-Za-z][A-Za-z0-9]*)", screen.path)
        if not segments:
            continue
        bound = {parameter.name for parameter in screen.routeParameters}
        unbound = [segment for segment in segments if segment not in bound]
        if unbound:
            raise InvalidAssistantProposalError(
                f"Screen '{screen.name}' uses route segment "
                f"'{unbound[0]}' without binding it to a record."
            )


def _compile_collection(
    collection: BlueprintCollection,
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
) -> CompiledCollection:
    fields = tuple(
        DataField(
            id=field_ids[(collection.key, field.key)],
            key=field.key.replace("-", "_"),
            label=field.label,
            type=field.type,
            required=field.required,
        )
        for field in collection.fields
    )
    identifier = RecordIdentifier(
        key=default_record_identifier_key(collection.name),
        type="string",
        generation="backend",
    )
    validate_fields(fields)
    validate_record_identifier(identifier, fields)
    return CompiledCollection(
        id=collection_ids[collection.key],
        name=collection.name,
        fields=fields,
        identifier=identifier,
        key=collection.key,
    )


def _compile_screen(
    screen: BlueprintScreen,
    *,
    seed: str,
    project_type: str,
    screen_ids: dict[str, str],
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
    blueprint_collections: tuple[CompiledCollection, ...],
    design: BlueprintDesign,
    design_system: dict[str, Any],
    chat_screen_keys: set[str],
    explicit_chat_navigations: set[str],
    rag_profiles: BlueprintRagProfiles,
    design_changes: list[BlueprintDesignChange],
    palette_colors: Mapping[str, str],
) -> tuple[dict[str, Any], dict[str, str]]:
    component_ids = {
        component.key: _id("node", seed, screen.key, component.key)
        for component in screen.components
    }
    nodes: list[dict[str, Any]] = []
    component_nodes: dict[str, dict[str, Any]] = {}
    record_collection_key = (
        screen.routeParameters[0].collectionKey if screen.routeParameters else None
    )
    top, component_gap, _, _ = design_density_values(design)
    y = top
    for component in screen.components:
        node = _compile_component(
            component,
            node_id=component_ids[component.key],
            y=y,
            collection_ids=collection_ids,
            field_ids=field_ids,
            record_collection_key=record_collection_key,
            field_style=field_style_for_design(design),
            colors=palette_colors,
        )
        nodes.append(node)
        component_nodes[component.key] = node
        y += float(node["h"]) + component_gap

    record_field_nodes = _compile_record_fields(
        screen,
        seed=seed,
        start_y=y,
        collection_ids=collection_ids,
        field_ids=field_ids,
    )
    nodes.extend(record_field_nodes)
    y += sum(float(node["h"]) + component_gap for node in record_field_nodes)

    if project_type == "app":
        _apply_app_responsive_layout(nodes)
        _compact_overflowing_app_layout(nodes)

    behaviors: list[dict[str, Any]] = []
    graphs: list[dict[str, Any]] = []
    route_collection_keys = {parameter.collectionKey for parameter in screen.routeParameters}
    for workflow in screen.workflows:
        graph_id = _id("graph", seed, screen.key, workflow.key)
        behavior_id = _id("behavior", seed, screen.key, workflow.key)
        trigger_id = _id("logic", seed, screen.key, workflow.key, "trigger")
        source_node_id = component_ids[workflow.triggerComponentKey]
        behaviors.append(
            {
                "id": behavior_id,
                "name": workflow.name,
                "event": workflow.event,
                "graphId": graph_id,
                "targetNodeId": source_node_id,
            }
        )
        logic_nodes: list[dict[str, Any]] = [
            {
                "kind": "trigger",
                "id": trigger_id,
                "event": workflow.event,
                "position": {"x": 80, "y": 160},
            }
        ]
        edges: list[dict[str, Any]] = []
        previous_id = trigger_id
        previous_port = "next"
        conditions = [
            *([workflow.condition] if workflow.condition is not None else []),
            *workflow.conditions,
        ]
        for condition_index, condition in enumerate(conditions):
            condition_id = _id(
                "logic", seed, screen.key, workflow.key, f"condition-{condition_index + 1}"
            )
            logic_nodes.append(
                {
                    "kind": "condition",
                    "id": condition_id,
                    "position": {"x": 312, "y": 160},
                    "left": {
                        "source": "component",
                        "nodeId": component_ids[condition.componentKey],
                        "property": "value",
                    },
                    "operator": condition.operator,
                    "compareValue": condition.value,
                }
            )
            edges.append(
                _edge(seed, screen.key, workflow.key, 0, previous_id, previous_port, condition_id)
            )
            previous_id = condition_id
            previous_port = "true"

        for index, action in enumerate(workflow.actions):
            group_nodes, group_edges, group_port = _compile_action_group(
                action,
                component_ids=component_ids,
                screen_ids=screen_ids,
                collection_ids=collection_ids,
                field_ids=field_ids,
                route_collection_keys=route_collection_keys,
                seed=seed,
                screen_key=screen.key,
                workflow_key=workflow.key,
                index=index,
                chat_screen_keys=chat_screen_keys,
                explicit_chat_navigations=explicit_chat_navigations,
                rag_profiles=rag_profiles,
            )
            if not group_nodes:
                continue
            first_id = str(group_nodes[0]["id"])
            edges.append(
                _edge(
                    seed,
                    screen.key,
                    workflow.key,
                    len(edges),
                    previous_id,
                    previous_port,
                    first_id,
                )
            )
            logic_nodes.extend(group_nodes)
            edges.extend(group_edges)
            previous_id = str(group_nodes[-1]["id"])
            previous_port = group_port

        compiled_graph: dict[str, Any] = {
            "id": graph_id,
            "name": workflow.name,
            "sourceNodeId": source_node_id,
            "nodes": logic_nodes,
            "edges": edges,
        }
        if any(isinstance(action, IngestDocumentAction) for action in workflow.actions):
            compiled_graph["purpose"] = "ingestion"
        elif any(isinstance(action, AnswerWithDocumentsAction) for action in workflow.actions):
            compiled_graph["purpose"] = "chat"
        graphs.append(compiled_graph)

    load_behaviors, load_graphs = _compile_list_load_behaviors(
        screen,
        seed=seed,
        collection_ids=collection_ids,
        field_ids=field_ids,
    )
    behaviors.extend(load_behaviors)
    graphs.extend(load_graphs)

    list_behaviors, list_graphs = _compile_list_selections(
        screen,
        seed=seed,
        screen_ids=screen_ids,
        collection_ids=collection_ids,
        field_ids=field_ids,
    )
    behaviors.extend(list_behaviors)
    graphs.extend(list_graphs)

    route_parameters = _compile_route_parameters(
        screen,
        collection_ids=collection_ids,
        identifier_keys={
            collection.key: collection.identifier.key
            for collection in blueprint_collections
            if collection.key in collection_ids
        },
    )

    if screen.layout:
        compiled_nodes = _compose_authored_layout(
            screen,
            component_nodes=component_nodes,
            extra_nodes=record_field_nodes,
            seed=seed,
            design=design,
            design_system=design_system,
            project_type=project_type,
        )
    else:
        compiled_nodes = _compose_screen_nodes(
            nodes,
            project_type=project_type,
            seed=seed,
            screen_key=screen.key,
            design=design,
        )
    _apply_targeted_design_changes(
        compiled_nodes,
        changes=design_changes,
        component_ids=component_ids,
        design=design,
        design_system=design_system,
        project_type=project_type,
    )
    _apply_design_styles(compiled_nodes, design_system)
    colors = design_system["colors"]
    dark_colors = design_system["darkColors"]
    compiled: dict[str, Any] = {
        "id": screen_ids[screen.key],
        "name": screen.name,
        "path": screen.path,
        "appearance": {
            "backgroundColor": colors["canvas"],
            "textColor": colors["text"],
            "dark": {
                "backgroundColor": dark_colors["canvas"],
                "textColor": dark_colors["text"],
            },
        },
        "nodes": compiled_nodes,
        "behaviors": behaviors,
        "logicGraphs": graphs,
    }
    if route_parameters:
        compiled["routeParameters"] = route_parameters
    return compiled, component_ids


def _compile_route_parameters(
    screen: BlueprintScreen,
    *,
    collection_ids: dict[str, str],
    identifier_keys: dict[str, str],
) -> list[dict[str, Any]]:
    """Compile declared route parameters into record-aware route bindings."""
    parameters: list[dict[str, Any]] = []
    for parameter in screen.routeParameters:
        parameters.append(
            {
                "name": parameter.name,
                "source": {
                    "kind": "record-id",
                    "collectionId": collection_ids[parameter.collectionKey],
                    "identifierKey": identifier_keys.get(parameter.collectionKey, parameter.name),
                },
            }
        )
    return parameters


def _compile_record_fields(
    screen: BlueprintScreen,
    *,
    seed: str,
    start_y: float,
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
) -> list[dict[str, Any]]:
    """Compile record-bound read-only fields of a record-aware screen."""
    if not screen.recordFields:
        return []
    collection_key = screen.routeParameters[0].collectionKey
    nodes: list[dict[str, Any]] = []
    y = start_y
    for record_field in screen.recordFields:
        node: dict[str, Any] = {
            "id": _id("node", seed, screen.key, record_field.key),
            "type": "text",
            "x": 24,
            "y": y,
            "w": 342,
            "h": 48,
            "props": {"text": record_field.name or record_field.fieldKey, "level": "body"},
            "bindings": [
                {
                    "target": "text.content",
                    "value": {
                        "source": "list-item",
                        "fieldId": field_ids[(collection_key, record_field.fieldKey)],
                    },
                }
            ],
        }
        if record_field.name:
            node["name"] = record_field.name
        nodes.append(node)
        y += 64.0
    return nodes


def _compile_list_load_behaviors(
    screen: BlueprintScreen,
    *,
    seed: str,
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compile on-load collection queries for every collection-backed list."""
    behaviors: list[dict[str, Any]] = []
    graphs: list[dict[str, Any]] = []
    for component in screen.components:
        if not isinstance(component, ListComponent):
            continue
        list_node_id = _id("node", seed, screen.key, component.key)
        graph_id = _id("graph", seed, screen.key, component.key, "load")
        behavior_id = _id("behavior", seed, screen.key, component.key, "load")
        trigger_id = _id("logic", seed, screen.key, component.key, "load", "trigger")
        action_id = _id("logic", seed, screen.key, component.key, "load", "action")
        behaviors.append(
            {
                "id": behavior_id,
                "name": f"Load {component.name or component.key}",
                "event": "load",
                "graphId": graph_id,
                "targetNodeId": list_node_id,
            }
        )
        graphs.append(
            {
                "id": graph_id,
                "name": f"Load {component.name or component.key}",
                "sourceNodeId": list_node_id,
                "nodes": [
                    {
                        "kind": "trigger",
                        "id": trigger_id,
                        "event": "load",
                        "position": {"x": 80, "y": 160},
                    },
                    {
                        "kind": "action",
                        "id": action_id,
                        "position": {"x": 312, "y": 160},
                        "payload": {
                            "type": "load-list-items",
                            "targetNodeId": list_node_id,
                            "collectionId": collection_ids[component.collectionKey],
                            "fields": [
                                {
                                    "id": field_ids[(component.collectionKey, key)],
                                    "label": key,
                                    "type": "text",
                                }
                                for key in component.displayFieldKeys
                            ],
                        },
                    },
                ],
                "edges": [
                    {
                        "id": _id("edge", seed, screen.key, component.key, "load"),
                        "fromNodeId": trigger_id,
                        "fromPort": "next",
                        "toNodeId": action_id,
                        "toPort": "in",
                    }
                ],
            }
        )
    return behaviors, graphs


def _compile_list_selections(
    screen: BlueprintScreen,
    *,
    seed: str,
    screen_ids: dict[str, str],
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compile "open a record" behaviors declared on list rows."""
    behaviors: list[dict[str, Any]] = []
    graphs: list[dict[str, Any]] = []
    for component in screen.components:
        if not isinstance(component, ListComponent):
            continue
        for item in component.items:
            if item.onSelectScreenKey is None:
                continue
            list_node_id = _id("node", seed, screen.key, component.key)
            item_node_id = _id("node", list_node_id, item.key)
            graph_id = _id("graph", seed, screen.key, component.key, item.key, "select")
            behavior_id = _id("behavior", seed, screen.key, component.key, item.key, "select")
            trigger_id = _id("logic", seed, screen.key, component.key, item.key, "trigger")
            action_id = _id("logic", seed, screen.key, component.key, item.key, "action")
            behaviors.append(
                {
                    "id": behavior_id,
                    "name": item.name or f"Open {item.fieldKey}",
                    "event": "click",
                    "graphId": graph_id,
                    "targetNodeId": item_node_id,
                }
            )
            graphs.append(
                {
                    "id": graph_id,
                    "name": item.name or f"Open {item.fieldKey}",
                    "sourceNodeId": item_node_id,
                    "nodes": [
                        {
                            "kind": "trigger",
                            "id": trigger_id,
                            "event": "click",
                            "position": {"x": 80, "y": 160},
                        },
                        {
                            "kind": "action",
                            "id": action_id,
                            "payload": {
                                "type": "navigate",
                                "targetScreenId": screen_ids[item.onSelectScreenKey],
                                "recordContext": {
                                    "collectionId": collection_ids[component.collectionKey],
                                    "recordId": "",
                                },
                            },
                            "inputMappings": {
                                "$recordId": {
                                    "source": "list-item",
                                    "fieldId": CURRENT_ITEM_ID_FIELD,
                                }
                            },
                            "position": {"x": 312, "y": 160},
                        },
                    ],
                    "edges": [
                        _edge(
                            seed,
                            f"{screen.key}.{component.key}.{item.key}",
                            "select",
                            0,
                            trigger_id,
                            "next",
                            action_id,
                        )
                    ],
                }
            )
    return behaviors, graphs


_TOKEN_COLORS: dict[str, str] = {
    "border": "var(--novy-hairline)",
    "text": "var(--novy-ink)",
    "text-muted": "var(--novy-ink-muted)",
    "primary": "var(--novy-brand)",
    "transparent": "transparent",
}

_TOKEN_SURFACES: dict[str, str] = {
    "surface": "var(--novy-surface)",
    "canvas": "var(--novy-canvas)",
    "surface-elevated": "var(--novy-surface-subtle)",
    "transparent": "transparent",
}

_TOKEN_RADII: dict[str, float] = {
    "none": 0,
    "small": 6,
    "medium": 12,
    "large": 24,
    "pill": 999,
}


def _token_color(value: str | None) -> str | None:
    return _TOKEN_COLORS.get(value) if value else None


_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")

# ListView dividers persist a literal color, so tokens resolve to the concrete
# palette entry instead of a CSS custom property.
_DIVIDER_PALETTE_KEYS: dict[str, str] = {
    "border": "border",
    "text": "text",
    "text-muted": "textMuted",
    "primary": "primary",
}


def _literal_hex_color(value: str | None) -> str | None:
    """Return the value only when it is already a six-digit hex color."""
    if value and _HEX_COLOR.fullmatch(value):
        return value
    return None


def _divider_color(tone: str | None, colors: Mapping[str, str]) -> str | None:
    """Resolve a divider tone to the literal hex the Project schema stores.

    ``transparent`` and unknown tones omit the value so the ListView keeps its
    theme default, which is the same hairline the ``border`` tone describes.
    """
    if not tone or tone == "transparent":
        return None
    palette_key = _DIVIDER_PALETTE_KEYS.get(tone)
    if palette_key is None:
        return None
    return _literal_hex_color(colors.get(palette_key))


def _token_appearance(value: BlueprintAppearance | None) -> dict[str, Any]:
    """Resolve a token-only appearance into bounded Project v14 appearance values."""
    if value is None:
        return {}
    resolved: dict[str, Any] = {}
    if value.background:
        resolved["backgroundColor"] = _TOKEN_SURFACES[value.background]
    color = _token_color(value.text)
    if color:
        resolved["textColor"] = color
    if value.border == "border":
        resolved.update(
            {
                "borderColor": "var(--novy-hairline)",
                "borderStyle": "solid",
                "borderWidth": 1,
            }
        )
    elif value.border == "none":
        resolved.update({"borderStyle": "none", "borderWidth": 0})
    if value.radius:
        resolved["borderRadius"] = _TOKEN_RADII[value.radius]
    return resolved


def _compile_component(
    component: BlueprintComponent,
    *,
    node_id: str,
    y: float,
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
    record_collection_key: str | None,
    field_style: str,
    colors: Mapping[str, str],
) -> dict[str, Any]:
    base: dict[str, Any] = {"id": node_id, "x": 24, "y": y}
    if component.name:
        base["name"] = component.name
    if isinstance(component, TextComponent):
        typography_by_level: dict[str, dict[str, Any]] = {
            "display": {"fontSize": 32, "fontWeight": "bold"},
            "title": {"fontSize": 22, "fontWeight": "semibold"},
            "body": {"fontSize": 16},
        }
        typography = typography_by_level[component.level]
        return {
            **base,
            "type": "text",
            "w": 342,
            "h": 56 if component.level == "display" else 40 if component.level == "title" else 32,
            "props": {
                "text": component.text,
                "level": component.level,
                **typography,
                **({"lineClamp": component.lineClamp} if component.lineClamp else {}),
            },
        }
    if isinstance(component, ButtonComponent):
        props: dict[str, Any] = {"label": component.label, "variant": component.variant}
        if component.textStyle:
            props["textStyle"] = component.textStyle.model_dump(exclude_none=True)
        if component.icon:
            props["icon"] = component.icon
            if component.iconPosition:
                props["iconPosition"] = component.iconPosition
        return {
            **base,
            "type": "button",
            "w": 200,
            "h": 44,
            "props": props,
        }
    if isinstance(component, InputComponent):
        node = {
            **base,
            "type": "input",
            "w": 342,
            "h": 96 if component.multiline else 56,
            "props": {
                "label": component.label,
                "placeholder": component.placeholder,
                "inputType": component.inputType,
                "multiline": component.multiline,
                "fieldStyle": component.fieldStyle or field_style,
                **(
                    {"labelStyle": component.labelStyle.model_dump(exclude_none=True)}
                    if component.labelStyle
                    else {}
                ),
            },
        }
        if component.recordFieldKey is not None and record_collection_key is not None:
            node["bindings"] = [
                {
                    "target": "input.value",
                    "value": {
                        "source": "list-item",
                        "fieldId": field_ids[(record_collection_key, component.recordFieldKey)],
                    },
                }
            ]
        return node
    if isinstance(component, ImageComponent):
        return {
            **base,
            "type": "image",
            "w": 342,
            "h": 192,
            "props": {"src": component.src, "alt": component.alt, "fit": component.fit},
        }
    if isinstance(component, ListComponent):
        item_children = _compile_list_items(
            component,
            node_id=node_id,
            collection_ids=collection_ids,
            field_ids=field_ids,
        )
        list_props: dict[str, Any] = {
            "emptyText": component.emptyText,
            "showDividers": False,
            "scrollDirection": "vertical",
            "crossAxisAlignment": "stretch",
            "gap": 0,
            "padding": _padding(),
            "itemSpacing": 10,
            "itemBorderRadius": 12,
            "dataSource": {
                "kind": "static",
                "fields": [
                    {
                        "id": field_ids[(component.collectionKey, key)],
                        "label": key,
                        "type": "text",
                    }
                    for key in component.displayFieldKeys
                ],
                "items": [],
            },
        }
        if component.itemStyle:
            list_props["itemAppearance"] = _token_appearance(component.itemStyle)
        if component.selectedItemStyle:
            list_props["itemSelectedAppearance"] = _token_appearance(component.selectedItemStyle)
        if component.pressedItemStyle:
            list_props["itemPressedAppearance"] = _token_appearance(component.pressedItemStyle)
        divider_color = _divider_color(component.dividerColor, colors)
        if divider_color:
            list_props["dividerColor"] = divider_color
            list_props["showDividers"] = True
        if component.dividerThickness is not None:
            list_props["dividerThickness"] = component.dividerThickness
        if component.selectionEnabled is not None:
            list_props["selectionEnabled"] = component.selectionEnabled
        if component.emptySurface:
            list_props["emptyStateAppearance"] = {
                "backgroundColor": _TOKEN_SURFACES[component.emptySurface]
            }
        if component.emptyTextStyle:
            list_props["emptyStateTextStyle"] = component.emptyTextStyle.model_dump(
                exclude_none=True
            )
        if component.scrollbarHidden is not None:
            list_props["scrollbarVisibility"] = "hidden" if component.scrollbarHidden else "auto"
        return {
            **base,
            "type": "listview",
            "w": 342,
            "h": 320,
            "props": list_props,
            "children": item_children,
        }
    if isinstance(component, CheckboxComponent):
        return {
            **base,
            "type": "checkbox",
            "w": 280,
            "h": 36,
            "props": {
                "label": component.label,
                "checked": component.checked,
                "fieldStyle": component.fieldStyle or field_style,
            },
        }
    if isinstance(component, DropdownComponent):
        node = {
            **base,
            "type": "dropdown",
            "w": 342,
            "h": 56,
            "props": {
                "label": component.label,
                "placeholder": component.placeholder,
                "options": component.options,
                "selectedIndex": -1,
                "fieldStyle": component.fieldStyle or field_style,
            },
        }
        if component.recordFieldKey is not None and record_collection_key is not None:
            node["bindings"] = [
                {
                    "target": "dropdown.value",
                    "value": {
                        "source": "list-item",
                        "fieldId": field_ids[(record_collection_key, component.recordFieldKey)],
                    },
                }
            ]
        return node
    if isinstance(component, SwitchComponent):
        return {
            **base,
            "type": "switch",
            "w": 280,
            "h": 36,
            "props": {
                "label": component.label,
                "checked": component.checked,
                "fieldStyle": component.fieldStyle or field_style,
            },
        }
    if isinstance(component, DividerComponent):
        return {
            **base,
            "type": "divider",
            "w": 342,
            "h": 16,
            "props": {
                "orientation": "horizontal",
                "thickness": 1,
                **({"color": color} if (color := _token_color(component.color)) else {}),
            },
        }
    if isinstance(component, IconComponent):
        icon_node: dict[str, Any] = {
            **base,
            "type": "icon",
            "w": 32,
            "h": 32,
            "props": {
                "icon": component.icon,
                "label": component.label,
                "strokeWidth": component.strokeWidth,
            },
        }
        if color := _token_color(component.color):
            icon_node["appearance"] = {"textColor": color}
        return icon_node
    if isinstance(component, FileInputComponent):
        return {
            **base,
            "type": "file-input",
            "w": 342,
            "h": 116,
            "props": {
                "label": component.label,
                "helperText": component.helperText,
                "accept": list(component.accept),
            },
        }
    if isinstance(component, ChatComponent):
        return {
            **base,
            "type": "chat",
            "w": 342,
            "h": 700,
            "props": {
                "title": component.title,
                "placeholder": component.placeholder,
                "sendLabel": component.sendLabel,
                "emptyText": component.emptyText,
                "showCitations": component.showCitations,
                "fieldStyle": component.fieldStyle or field_style,
                "style": component.style.model_dump(),
            },
        }
    raise AssertionError("Unsupported blueprint component")


def _compile_list_items(
    component: ListComponent,
    *,
    node_id: str,
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
) -> list[dict[str, Any]]:
    """Compile the repeated row template of a collection-backed list."""
    children: list[dict[str, Any]] = []
    for index, item in enumerate(component.items):
        item_id = _id("node", node_id, item.key)
        is_primary = index == 0
        child: dict[str, Any] = {
            "id": item_id,
            "type": "text",
            "x": 14,
            "y": 10 + (index * 28),
            "w": 314,
            "h": 26 if is_primary else 22,
            "props": {
                "text": item.name or _humanize_key(item.fieldKey),
                "level": "title" if is_primary else "body",
                "fontSize": 16 if is_primary else 13,
                **({"fontWeight": "semibold"} if is_primary else {}),
            },
            "bindings": [
                {
                    "target": "text.content",
                    "value": {
                        "source": "list-item",
                        "fieldId": field_ids[(component.collectionKey, item.fieldKey)],
                    },
                }
            ],
        }
        if not is_primary:
            child["appearance"] = {
                "textColor": "#6b7280",
                "dark": {"textColor": "#9ca3af"},
            }
        if item.name:
            child["name"] = item.name
        children.append(child)
    return children


def _action_node(
    node_id: str,
    payload: dict[str, Any],
    *,
    x: int,
    y: int,
    mappings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "kind": "action",
        "id": node_id,
        "payload": payload,
        "position": {"x": x, "y": y},
    }
    if mappings:
        node["inputMappings"] = mappings
    return node


def _resource_edge(
    seed: str,
    screen_key: str,
    workflow_key: str,
    name: str,
    source_id: str,
    port: str,
    target_id: str,
) -> dict[str, Any]:
    return {
        "id": _id("edge", seed, screen_key, workflow_key, name),
        "fromNodeId": source_id,
        "fromPort": port,
        "toNodeId": target_id,
        "toPort": port,
        "kind": "resource",
    }


def _vector_payload(operation: str, index_name: str, *, tool: bool = False) -> dict[str, Any]:
    return {
        "type": "vector-store",
        "operation": operation,
        "connectionProfileId": "",  # replaced by the caller with an explicit profile id
        "indexName": index_name,
        "namespace": "",
        "documentInputMode": "document-loader",
        "conflictMode": "replace" if not tool else "upsert",
        "documentId": "",
        "topK": 5,
        "minimumScore": 0.15 if tool else 0,
    }


def _compile_action_group(
    action: BlueprintAction,
    *,
    component_ids: dict[str, str],
    screen_ids: dict[str, str],
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
    route_collection_keys: set[str],
    seed: str,
    screen_key: str,
    workflow_key: str,
    index: int,
    chat_screen_keys: set[str],
    explicit_chat_navigations: set[str],
    rag_profiles: BlueprintRagProfiles,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Expand one blueprint action into compiled logic nodes and resource edges.

    Ordinary actions keep their existing single-node behaviour. Composite RAG actions
    expand into the canonical, deterministic pipeline with server-resolved resources.
    """
    base = f"action-{index + 1}"
    x = 544 + (index * 232)
    if isinstance(action, IngestDocumentAction):
        file_id = component_ids[action.fileInputKey]
        upload_id = _id("logic", seed, screen_key, workflow_key, f"{base}-upload")
        store_id = _id("logic", seed, screen_key, workflow_key, f"{base}-store")
        loader_id = _id("logic", seed, screen_key, workflow_key, f"{base}-loader")
        splitter_id = _id("logic", seed, screen_key, workflow_key, f"{base}-splitter")
        embeddings_id = _id("logic", seed, screen_key, workflow_key, f"{base}-embeddings")
        store = _vector_payload("upsert", action.indexName)
        store["connectionProfileId"] = rag_profiles.vector or ""
        nodes = [
            _action_node(
                upload_id,
                {"type": "document-upload", "mediaReference": ""},
                x=x,
                y=160,
                mappings={
                    "mediaReference": {
                        "source": "component",
                        "nodeId": file_id,
                        "property": "value",
                    }
                },
            ),
            _action_node(store_id, store, x=x + 232, y=160),
            _action_node(
                loader_id,
                {
                    "type": "document-load",
                    "source": "file-reference",
                    "sourceReference": "",
                    "documentId": "",
                    "title": "",
                    "text": "",
                    "metadata": {},
                },
                x=x - 104,
                y=390,
            ),
            _action_node(
                splitter_id,
                {
                    "type": "text-split",
                    "strategy": "recursive-character",
                    "chunkSize": 700,
                    "chunkOverlap": 100,
                    "separators": ["\n\n", "\n", ". ", " "],
                },
                x=x - 336,
                y=500,
            ),
            _action_node(
                embeddings_id,
                {
                    "type": "embedding-generate",
                    "connectionProfileId": rag_profiles.embedding or "",
                    "model": "",
                    "batchSize": 32,
                },
                x=x + 128,
                y=390,
            ),
        ]
        edges = [
            _edge(
                seed,
                screen_key,
                workflow_key,
                f"{base}-upload-store",
                upload_id,
                "success",
                store_id,
            ),
            _resource_edge(
                seed,
                screen_key,
                workflow_key,
                f"{base}-documents",
                loader_id,
                "documents",
                store_id,
            ),
            _resource_edge(
                seed,
                screen_key,
                workflow_key,
                f"{base}-splitter",
                splitter_id,
                "text-splitter",
                loader_id,
            ),
            _resource_edge(
                seed,
                screen_key,
                workflow_key,
                f"{base}-embeddings",
                embeddings_id,
                "embeddings",
                store_id,
            ),
        ]
        final_port = "success"
        chat_key = next(iter(sorted(chat_screen_keys)), None)
        auto_navigate = (
            chat_key is not None
            and chat_key in screen_ids
            and chat_key not in explicit_chat_navigations
        )
        if auto_navigate:
            assert chat_key is not None
            navigate_id = _id("logic", seed, screen_key, workflow_key, f"{base}-navigate")
            nodes.append(
                _action_node(
                    navigate_id,
                    {"type": "navigate", "targetScreenId": screen_ids[chat_key]},
                    x=x + 464,
                    y=160,
                )
            )
            edges.append(
                _edge(
                    seed,
                    screen_key,
                    workflow_key,
                    f"{base}-store-navigate",
                    store_id,
                    "success",
                    navigate_id,
                )
            )
            final_port = "next"
        return nodes, edges, final_port

    if isinstance(action, AnswerWithDocumentsAction):
        chat_id = component_ids[action.chatKey]
        user_id = _id("logic", seed, screen_key, workflow_key, f"{base}-user-message")
        chat_input_id = _id("logic", seed, screen_key, workflow_key, f"{base}-chat-input")
        agent_id = _id("logic", seed, screen_key, workflow_key, f"{base}-agent")
        assistant_id = _id("logic", seed, screen_key, workflow_key, f"{base}-assistant-message")
        model_id = _id("logic", seed, screen_key, workflow_key, f"{base}-chat-model")
        tool_id = _id("logic", seed, screen_key, workflow_key, f"{base}-tool")
        query_id = _id("logic", seed, screen_key, workflow_key, f"{base}-query")
        prompt_id = _id("logic", seed, screen_key, workflow_key, f"{base}-prompt")
        tool = _vector_payload("retrieve-tool", action.indexName, tool=True)
        tool["connectionProfileId"] = rag_profiles.vector or ""
        nodes = [
            _action_node(
                user_id,
                {"type": "chat-message", "targetNodeId": chat_id, "role": "user", "text": ""},
                x=x,
                y=160,
                mappings={"text": {"source": "component", "nodeId": chat_id, "property": "value"}},
            ),
            _action_node(
                chat_input_id,
                {"type": "chat-input", "componentId": chat_id, "staticQuestion": ""},
                x=x + 232,
                y=160,
            ),
            _action_node(
                agent_id,
                {
                    "type": "ai-agent",
                    "instructions": action.instructions,
                    "maxIterations": 2,
                    "returnIntermediateSteps": False,
                },
                x=x + 464,
                y=160,
            ),
            _action_node(
                assistant_id,
                {"type": "chat-message", "targetNodeId": chat_id, "role": "assistant", "text": ""},
                x=x + 696,
                y=160,
                mappings={
                    "text": {"source": "node-output", "nodeId": agent_id, "path": "answer"},
                    "citations": {"source": "node-output", "nodeId": agent_id, "path": "citations"},
                },
            ),
            _action_node(
                model_id,
                {
                    "type": "chat-model",
                    "connectionProfileId": rag_profiles.chat or "",
                    "model": "",
                    "temperature": 0.2,
                    "maxTokens": 600,
                },
                x=x + 128,
                y=390,
            ),
            _action_node(tool_id, tool, x=x + 360, y=390),
            _action_node(
                query_id,
                {
                    "type": "embedding-generate",
                    "connectionProfileId": rag_profiles.embedding or "",
                    "model": "",
                    "batchSize": 1,
                },
                x=x + 592,
                y=500,
            ),
            _action_node(
                prompt_id,
                {
                    "type": "prompt-template",
                    "template": (
                        "Answer using only this context. Cite source labels.\n\n"
                        "Context:\n{context}\n\nQuestion:\n{question}"
                    ),
                    "contextSeparator": "\n\n---\n\n",
                    "emptyContextBehavior": "return-empty",
                },
                x=x - 104,
                y=500,
            ),
        ]
        edges = [
            _edge(
                seed, screen_key, workflow_key, f"{base}-user-input", user_id, "next", chat_input_id
            ),
            _edge(
                seed,
                screen_key,
                workflow_key,
                f"{base}-input-agent",
                chat_input_id,
                "next",
                agent_id,
            ),
            _edge(
                seed,
                screen_key,
                workflow_key,
                f"{base}-agent-assistant",
                agent_id,
                "success",
                assistant_id,
            ),
            _resource_edge(
                seed,
                screen_key,
                workflow_key,
                f"{base}-chat-model",
                model_id,
                "chat-model",
                agent_id,
            ),
            _resource_edge(
                seed, screen_key, workflow_key, f"{base}-tool", tool_id, "tool", agent_id
            ),
            _resource_edge(
                seed, screen_key, workflow_key, f"{base}-query", query_id, "embeddings", tool_id
            ),
            _resource_edge(
                seed,
                screen_key,
                workflow_key,
                f"{base}-prompt",
                prompt_id,
                "prompt-template",
                agent_id,
            ),
        ]
        return nodes, edges, "next"

    if isinstance(action, ChatMessageAction):
        chat_id = component_ids[action.chatKey]
        node_id = _id("logic", seed, screen_key, workflow_key, base)
        return (
            [
                _action_node(
                    node_id,
                    {
                        "type": "chat-message",
                        "targetNodeId": chat_id,
                        "role": action.role,
                        "text": action.text,
                    },
                    x=x,
                    y=160,
                )
            ],
            [],
            "next",
        )

    payload, mappings = _compile_action(
        action,
        component_ids=component_ids,
        screen_ids=screen_ids,
        collection_ids=collection_ids,
        field_ids=field_ids,
        route_collection_keys=route_collection_keys,
    )
    node_id = _id("logic", seed, screen_key, workflow_key, base)
    return (
        [_action_node(node_id, payload, x=x, y=160, mappings=mappings)],
        [],
        _success_port(action),
    )


def _compile_action(
    action: BlueprintAction,
    *,
    component_ids: dict[str, str],
    screen_ids: dict[str, str],
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
    route_collection_keys: set[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    if isinstance(action, ShowMessageAction):
        return {"type": "show-message", "message": action.message}, {}
    if isinstance(action, NavigateAction):
        payload: dict[str, Any] = {
            "type": "navigate",
            "targetScreenId": screen_ids[action.targetScreenKey],
        }
        if action.recordContext is not None:
            collection_key = action.recordContext.collectionKey
            payload["recordContext"] = {
                "collectionId": collection_ids[collection_key],
                "recordId": "",
            }
            return payload, {
                "$recordId": _record_id_expression(collection_key, route_collection_keys),
            }
        return payload, {}
    if isinstance(action, ChangeTextAction):
        return {
            "type": "change-text",
            "targetNodeId": component_ids[action.targetComponentKey],
            "text": action.text,
        }, {}
    if isinstance(action, SetComponentValueAction):
        return {
            "type": "set-component-value",
            "targetNodeId": component_ids[action.targetComponentKey],
            "value": action.value,
        }, {}
    if isinstance(action, RefreshCollectionAction):
        return {
            "type": "refresh-collection",
            "collectionId": collection_ids[action.collectionKey],
        }, {}
    if isinstance(action, (InsertRecordAction, UpdateRecordAction)):
        values, mappings = _compile_record_values(
            action.values,
            collection_key=action.collectionKey,
            component_ids=component_ids,
            collection_ids=collection_ids,
            field_ids=field_ids,
        )
        if isinstance(action, InsertRecordAction):
            return {
                "type": "insert-record",
                "collectionId": collection_ids[action.collectionKey],
                "values": values,
            }, mappings
        return {
            "type": "update-record",
            "collectionId": collection_ids[action.collectionKey],
            "recordId": "",
            "values": values,
        }, {
            **mappings,
            "$recordId": _record_id_expression(action.collectionKey, route_collection_keys),
        }
    if isinstance(action, DeleteRecordAction):
        return {
            "type": "delete-record",
            "collectionId": collection_ids[action.collectionKey],
            "recordId": "",
            "confirm": action.confirm,
        }, {"$recordId": _record_id_expression(action.collectionKey, route_collection_keys)}
    raise AssertionError("Unsupported blueprint action")


def _record_id_expression(
    collection_key: str,
    route_collection_keys: set[str],
) -> dict[str, Any]:
    if collection_key in route_collection_keys:
        return {"source": "variable", "name": "route.recordId"}
    return {"source": "list-item", "fieldId": CURRENT_ITEM_ID_FIELD}


def _humanize_key(value: str) -> str:
    return value.replace("_", " ").replace("-", " ").strip().title()


_LAYOUT_SPACING = {"none": 0, "compact": 8, "comfortable": 16, "spacious": 32}
_LAYOUT_WIDTHS = {
    "content": {"mobile": 342, "tablet": 640, "desktop": 640},
    "wide": {"mobile": 342, "tablet": 640, "desktop": 960},
    "full": {"mobile": 342, "tablet": 720, "desktop": 1152},
}
_LAYOUT_VIEWPORTS = {
    "mobile": (390, 780),
    "tablet": (768, 1024),
    "desktop": (1200, 800),
}


def _compose_authored_layout(
    screen: BlueprintScreen,
    *,
    component_nodes: dict[str, dict[str, Any]],
    extra_nodes: list[dict[str, Any]],
    seed: str,
    design: BlueprintDesign,
    design_system: dict[str, Any],
    project_type: str,
) -> list[dict[str, Any]]:
    """Compile the flat layout graph into bounded nested Project nodes.

    The model authors parent references, ordering, and allowlisted alignment tokens.
    Novy remains authoritative for geometry, responsive dimensions, borders, and
    overflow-safe vertical centering.
    """
    children_by_parent: dict[str | None, list[BlueprintLayoutGroup | BlueprintLayoutComponent]] = {}
    for item in screen.layout:
        children_by_parent.setdefault(item.parentKey, []).append(item)
    for children in children_by_parent.values():
        children.sort(key=lambda item: (item.order, item.key))

    def build_group(
        item: BlueprintLayoutGroup,
        available_widths: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        widths = {
            viewport: min(width, available_widths.get(viewport, width))
            if available_widths is not None
            else width
            for viewport, width in _LAYOUT_WIDTHS[item.width].items()
        }
        padding = _LAYOUT_SPACING[item.padding]
        inner_widths = {
            viewport: max(1, width - (padding * 2)) for viewport, width in widths.items()
        }
        children: list[dict[str, Any]] = []
        placements: list[BlueprintLayoutGroup | BlueprintLayoutComponent] = []
        for child_item in children_by_parent.get(item.key, []):
            if isinstance(child_item, BlueprintLayoutGroup):
                child = build_group(child_item, inner_widths)
            else:
                child = deepcopy(component_nodes[child_item.componentKey])
                if child_item.width == "stretch":
                    child["w"] = inner_widths["mobile"]
                    responsive = child.setdefault("responsive", {})
                    responsive.setdefault("tablet", {})["w"] = inner_widths["tablet"]
                    responsive.setdefault("desktop", {})["w"] = inner_widths["desktop"]
                # Parent layout owns child positioning. Clear any flat-layout
                # offsets so nested geometry is computed exactly once.
                child["x"] = 0
                child["y"] = 0
                child_responsive = child.get("responsive")
                if isinstance(child_responsive, dict):
                    for override in child_responsive.values():
                        if isinstance(override, dict):
                            override["x"] = 0
                            override["y"] = 0
            children.append(child)
            placements.append(child_item)

        if item.layout == "row":
            _fit_row_children(children, inner_widths, _LAYOUT_SPACING[item.gap])
        _fit_authored_text_heights(children)
        heights = _layout_group_heights(item, children, padding)
        node: dict[str, Any] = {
            "id": _id("node", seed, screen.key, f"layout-{item.key}"),
            "name": (
                f"Assistant layout [h:{design.horizontalAlignment};"
                f"v:{design.verticalAlignment};surface:{item.surface}]"
            ),
            "type": item.layout,
            "x": 0,
            "y": 0,
            "w": widths["mobile"],
            "h": heights["mobile"],
            "responsive": {
                "tablet": {"w": widths["tablet"], "h": heights["tablet"]},
                "desktop": {"w": widths["desktop"], "h": heights["desktop"]},
            },
            "appearance": _surface_appearance(item.surface, design_system, design),
            "props": (
                {
                    "mainAxisAlignment": item.mainAxisAlignment,
                    "crossAxisAlignment": item.crossAxisAlignment,
                    "gap": _LAYOUT_SPACING[item.gap],
                    "padding": _padding(padding),
                }
                if item.layout in {"column", "row"}
                else {}
            ),
            "children": children,
        }
        if item.layout == "container":
            _position_container_children(node, placements, padding, item.gap)
        return node

    roots: list[dict[str, Any]] = []
    for item in children_by_parent.get(None, []):
        if isinstance(item, BlueprintLayoutGroup):
            roots.append(build_group(item))
        else:
            roots.append(deepcopy(component_nodes[item.componentKey]))
    roots.extend(deepcopy(extra_nodes))
    _position_layout_roots(roots, design, project_type=project_type)
    return roots


def _fit_row_children(
    children: list[dict[str, Any]],
    inner_widths: dict[str, int],
    gap: int,
) -> None:
    """Shrink overflowing row children evenly instead of breaking the viewport."""
    if not children:
        return
    for viewport, available in inner_widths.items():
        geometries = [_geometry_for_breakpoint(child, viewport) for child in children]
        required = sum(item["w"] for item in geometries) + max(0, len(children) - 1) * gap
        if required <= available:
            continue
        fitted = max(44, int((available - max(0, len(children) - 1) * gap) / len(children)))
        for child in children:
            override = (
                child
                if viewport == "mobile"
                else child.setdefault("responsive", {}).setdefault(viewport, {})
            )
            override["w"] = fitted


def _fit_authored_text_heights(children: list[dict[str, Any]]) -> None:
    """Size authored text nodes for wrapped content at every breakpoint.

    Authored layouts can place text in narrow columns and rows. The base
    single-line heights are then too small, so wrapped lines are clipped by the
    parent surface. Estimate line counts from the resolved width and the
    compiler-owned font size, and grow both base and responsive heights.
    """
    for child in children:
        if child.get("type") != "text":
            continue
        props = child.get("props")
        if not isinstance(props, dict):
            continue
        text = str(props.get("text") or "")
        if not text:
            continue
        font_size = float(props.get("fontSize", 16) or 16)
        line_height = float(props.get("lineHeight", 1.25) or 1.25)
        props["lineHeight"] = line_height
        minimum = float(child.get("h", 32))
        for viewport in _LAYOUT_VIEWPORTS:
            width = _geometry_for_breakpoint(child, viewport)["w"]
            chars_per_line = max(1.0, width / max(1.0, font_size * 0.52))
            lines = max(1, math.ceil(len(text) / chars_per_line))
            height = max(minimum, math.ceil(lines * font_size * line_height) + 8)
            if viewport == "mobile":
                child["h"] = height
            else:
                override = child.setdefault("responsive", {}).setdefault(viewport, {})
                override["h"] = height


def _layout_group_heights(
    item: BlueprintLayoutGroup,
    children: list[dict[str, Any]],
    padding: int,
) -> dict[str, int]:
    gap = _LAYOUT_SPACING[item.gap]
    result: dict[str, int] = {}
    for viewport in _LAYOUT_VIEWPORTS:
        heights = [int(_geometry_for_breakpoint(child, viewport)["h"]) for child in children]
        if item.layout == "row":
            content = max(heights, default=0)
        else:
            content = sum(heights) + max(0, len(heights) - 1) * gap
        result[viewport] = max(1, content + (padding * 2))
    return result


def _position_container_children(
    node: dict[str, Any],
    placements: list[BlueprintLayoutGroup | BlueprintLayoutComponent],
    padding: int,
    gap_token: str,
) -> None:
    """Containers keep explicit child coordinates; stack them safely by order."""
    del placements  # Ordering already matches node.children.
    gap = _LAYOUT_SPACING[gap_token]
    for viewport in _LAYOUT_VIEWPORTS:
        y = padding
        for child in node["children"]:
            geometry = _geometry_for_breakpoint(child, viewport)
            override = (
                child
                if viewport == "mobile"
                else child.setdefault("responsive", {}).setdefault(viewport, {})
            )
            override["x"] = padding
            override["y"] = y
            y += int(geometry["h"]) + gap


def _position_layout_roots(
    roots: list[dict[str, Any]],
    design: BlueprintDesign,
    *,
    project_type: str,
) -> None:
    del project_type
    gap = _LAYOUT_SPACING[design.density]
    for viewport, (viewport_width, viewport_height) in _LAYOUT_VIEWPORTS.items():
        geometries = [_geometry_for_breakpoint(node, viewport) for node in roots]
        total_height = sum(item["h"] for item in geometries) + max(0, len(roots) - 1) * gap
        can_center = total_height <= viewport_height - 48
        y = (
            max(24, int((viewport_height - total_height) / 2))
            if design.verticalAlignment == "center" and can_center
            else 24
        )
        for node, geometry in zip(roots, geometries, strict=True):
            x = (
                max(0, int((viewport_width - geometry["w"]) / 2))
                if design.horizontalAlignment == "center"
                else min(24, max(0, viewport_width - int(geometry["w"])))
            )
            override = (
                node
                if viewport == "mobile"
                else node.setdefault("responsive", {}).setdefault(viewport, {})
            )
            override["x"] = x
            override["y"] = y
            y += int(geometry["h"]) + gap


def _geometry_for_breakpoint(node: dict[str, Any], viewport: str) -> dict[str, float]:
    geometry = {name: float(node.get(name, 0)) for name in ("x", "y", "w", "h")}
    if viewport == "mobile":
        return geometry
    responsive = node.get("responsive")
    if not isinstance(responsive, dict):
        return geometry
    for breakpoint in ("tablet", "desktop"):
        override = responsive.get(breakpoint)
        if isinstance(override, dict):
            for name in geometry:
                value = override.get(name)
                if isinstance(value, int | float):
                    geometry[name] = float(value)
        if breakpoint == viewport:
            break
    return geometry


def _surface_appearance(
    surface: str,
    design_system: dict[str, Any],
    design: BlueprintDesign,
) -> dict[str, Any]:
    colors = design_system["colors"]
    dark = design_system["darkColors"]
    radii = design_system["radii"]
    base: dict[str, Any] = {
        "textColor": colors["text"],
        "borderRadius": radii["large"],
        "dark": {"textColor": dark["text"]},
    }
    if surface == "plain":
        return {**base, "backgroundColor": "transparent", "borderStyle": "none"}
    base.update(
        {
            "backgroundColor": colors["surfaceElevated" if surface != "outlined" else "surface"],
            "borderColor": colors["border"],
            "borderStyle": "solid",
            "borderWidth": 1,
        }
    )
    base["dark"].update(
        {
            "backgroundColor": dark["surfaceElevated" if surface != "outlined" else "surface"],
            "borderColor": dark["border"],
        }
    )
    if surface in {"subtle", "elevated"}:
        base["boxShadows"] = [
            {
                "x": 0,
                "y": 16 if surface == "elevated" else 8,
                "blur": 40 if surface == "elevated" else 24,
                "spread": -20,
                "color": "#1118272e",
            }
        ]
    if design.radius == "sharp":
        base["borderRadius"] = radii["medium"]
    return base


def _compose_screen_nodes(
    nodes: list[dict[str, Any]],
    *,
    project_type: str,
    seed: str,
    screen_key: str,
    design: BlueprintDesign,
) -> list[dict[str, Any]]:
    """Give website proposals a responsive section while retaining app geometry.

    Blueprint v1 intentionally describes semantic widgets rather than arbitrary
    container trees. The compiler owns this safe structural default.
    """
    if project_type != "website" or not nodes:
        return nodes
    children = [{**node, "x": 0, "y": 0} for node in nodes]
    content_height = sum(float(node["h"]) for node in children)
    _, _, gap, padding = design_density_values(design)
    gap_height = max(0, len(children) - 1) * gap
    section_height = max(320, int(content_height + gap_height + (padding * 2)))
    return [
        {
            "id": _id("node", seed, screen_key, "generated-section"),
            "name": "Generated section",
            "type": "column",
            "x": 0,
            "y": 0,
            "w": 390,
            "h": section_height,
            "responsive": {
                "tablet": {"w": 768, "h": section_height},
                "desktop": {"w": 1200, "h": section_height},
            },
            "appearance": {
                "borderStyle": "none",
            },
            "props": {
                "mainAxisAlignment": "center",
                "crossAxisAlignment": "stretch",
                "gap": gap,
                "padding": _padding(padding),
            },
            "children": children,
        }
    ]


def _apply_targeted_design_changes(
    nodes: list[dict[str, Any]],
    *,
    changes: list[BlueprintDesignChange],
    component_ids: dict[str, str],
    design: BlueprintDesign,
    design_system: dict[str, Any],
    project_type: str,
) -> None:
    """Apply only the explicitly requested edits to named components."""
    if not changes:
        return
    by_id: dict[str, dict[str, Any]] = {}

    def index(items: list[Any]) -> None:
        for item in items:
            if not isinstance(item, dict):
                continue
            if isinstance(item.get("id"), str):
                by_id[str(item["id"])] = item
            children = item.get("children")
            if isinstance(children, list):
                index([child for child in children if isinstance(child, dict)])

    index(nodes)
    colors = design_system["colors"]
    dark_colors = design_system["darkColors"]
    radii = design_system["radii"]
    alignment = {
        "start": 0,
        "center": 1,
        "end": 2,
    }
    for change in changes:
        node_id = component_ids.get(change.targetComponentKey)
        node = by_id.get(node_id or "")
        if node is None:
            continue
        if change.type in {"center-horizontal", "center-vertical"}:
            axis = "x" if change.type == "center-horizontal" else "y"
            viewport_key = "w" if axis == "x" else "h"
            for viewport, (viewport_width, viewport_height) in _LAYOUT_VIEWPORTS.items():
                size = _geometry_for_breakpoint(node, viewport)[viewport_key]
                extent = viewport_width if axis == "x" else viewport_height
                target = max(0, int((extent - size) / 2))
                if alignment[change.value] == 2:
                    target = max(0, int(extent - size))
                elif alignment[change.value] == 0:
                    target = 24
                override = (
                    node
                    if viewport == "mobile"
                    else node.setdefault("responsive", {}).setdefault(viewport, {})
                )
                override[axis] = target
            continue
        appearance = node.setdefault("appearance", {})
        if not isinstance(appearance, dict):
            appearance = {}
            node["appearance"] = appearance
        if change.type == "surface":
            appearance.update(_surface_appearance(change.value, design_system, design))
        elif change.type == "border":
            if change.value == "none":
                appearance.update({"borderStyle": "none", "borderWidth": 0})
            else:
                appearance.update(
                    {
                        "borderStyle": "solid",
                        "borderWidth": 1 if change.value == "subtle" else 2,
                        "borderColor": colors["border"],
                        "borderRadius": radii["medium"],
                        "dark": {
                            **appearance.get("dark", {}),
                            "borderColor": dark_colors["border"],
                        },
                    }
                )
        elif change.type == "field-style":
            props = node.setdefault("props", {})
            if isinstance(props, dict):
                props["fieldStyle"] = change.value
        elif change.type == "chat-style":
            props = node.setdefault("props", {})
            if not isinstance(props, dict):
                continue
            style = props.setdefault("style", {})
            if not isinstance(style, dict):
                continue
            if change.value in {"surface", "canvas", "primary", "muted"}:
                style["headerTone"] = change.value
            elif change.value == "outlined":
                style["border"] = "outlined"
        del project_type


def _apply_design_styles(nodes: list[dict[str, Any]], design_system: dict[str, Any]) -> None:
    """Attach compiler-owned reusable styles without allowing model-authored CSS."""
    colors = design_system["colors"]
    dark_colors = design_system["darkColors"]
    for node in nodes:
        node_type = node.get("type")
        if node_type == "button":
            variant = node.get("props", {}).get("variant")
            node["styleId"] = {
                "solid": "assistant_style_primary_button",
                "outline": "assistant_style_secondary_button",
                "text": "assistant_style_tertiary_button",
            }.get(variant, "assistant_style_primary_button")
        elif node_type == "input":
            node["styleId"] = "assistant_style_input"
        elif node_type == "listview":
            node["styleId"] = "assistant_style_list"
            for index, child in enumerate(node.get("children", [])):
                if index == 0 or not isinstance(child, dict):
                    continue
                child["appearance"] = {
                    "textColor": colors["textMuted"],
                    "dark": {"textColor": dark_colors["textMuted"]},
                }
        elif node_type == "column":
            node["styleId"] = "assistant_style_section"
        children = node.get("children")
        if isinstance(children, list) and node_type != "listview":
            _apply_design_styles(children, design_system)


def _fit_chat_nodes(nodes: list[dict[str, Any]]) -> None:
    """Cap chat panels to the space remaining in the mobile viewport."""
    for node in nodes:
        if node.get("type") != "chat":
            continue
        available = _APP_VIEWPORT_HEIGHT - float(node.get("y", 0)) - _APP_COMPACT_TOP
        if available >= 240:
            node["h"] = int(min(float(node.get("h", 700)), available))


def _apply_app_responsive_layout(nodes: list[dict[str, Any]]) -> None:
    """Give every generated web app an intentional tablet and desktop layout.

    Project v13 is mobile-first, so base geometry remains the 390px design. The
    deterministic compiler expands content at the two supported breakpoints
    instead of letting the mobile column remain stranded at the left edge.
    """
    _fit_chat_nodes(nodes)
    wide_content = any(node.get("type") in {"listview", "image", "chat"} for node in nodes)
    desktop_width = 960 if wide_content else 640
    desktop_x = (1200 - desktop_width) // 2
    for node in nodes:
        node_type = node.get("type")
        stretch = node_type in {
            "text",
            "input",
            "image",
            "listview",
            "dropdown",
            "divider",
            "file-input",
            "chat",
        }
        tablet_width = 640 if stretch else min(int(float(node["w"])), 640)
        large_width = desktop_width if stretch else min(int(float(node["w"])), desktop_width)
        node["responsive"] = {
            "tablet": {"x": 64, "w": tablet_width},
            "desktop": {"x": desktop_x, "w": large_width},
        }
    _fit_text_nodes_to_width(nodes)


def _fit_text_nodes_to_width(nodes: list[dict[str, Any]]) -> None:
    """Grow text frames that wrap at responsive widths."""
    for node in nodes:
        if node.get("type") != "text":
            continue
        props = node.get("props")
        if not isinstance(props, dict) or not str(props.get("text") or ""):
            continue
        font_size = float(props.get("fontSize", 16) or 16)
        line_height = float(props.get("lineHeight", 1.25) or 1.25)
        props["lineHeight"] = line_height
        minimum = float(node.get("h", 32))
        text = str(props["text"])
        for viewport in _LAYOUT_VIEWPORTS:
            width = _geometry_for_breakpoint(node, viewport)["w"]
            chars_per_line = max(1.0, width / max(1.0, font_size * 0.52))
            lines = max(1, math.ceil(len(text) / chars_per_line))
            height = max(minimum, math.ceil(lines * font_size * line_height) + 8)
            if viewport == "mobile":
                node["h"] = height
            else:
                node.setdefault("responsive", {}).setdefault(viewport, {})["h"] = height


def _compact_overflowing_app_layout(nodes: list[dict[str, Any]]) -> None:
    """Reflow dense app forms on the 8px grid before rejecting their content.

    Blueprint components intentionally do not author raw geometry. The compiler's
    spacious 32px/16px stack remains unchanged when it fits. When required form
    controls exceed the fixed mobile viewport, this deterministic compact stack
    keeps every component and workflow intact; verification remains responsible
    for rejecting screens that still cannot fit.
    """
    if not nodes:
        return
    bottom = max(float(node["y"]) + float(node["h"]) for node in nodes)
    if bottom <= _APP_VIEWPORT_HEIGHT:
        return
    y = _APP_COMPACT_TOP
    for node in nodes:
        node["y"] = y
        y += float(node["h"]) + _APP_COMPACT_GAP


def _compile_record_values(
    sources: dict[str, BlueprintValue],
    *,
    collection_key: str,
    component_ids: dict[str, str],
    collection_ids: dict[str, str],
    field_ids: dict[tuple[str, str], str],
) -> tuple[dict[str, str], dict[str, Any]]:
    values: dict[str, str] = {}
    mappings: dict[str, Any] = {}
    for field_key, source in sources.items():
        field_id = field_ids[(collection_key, field_key)]
        if isinstance(source, ComponentValue):
            mappings[field_id] = {
                "source": "component",
                "nodeId": component_ids[source.componentKey],
                "property": source.property,
            }
        elif isinstance(source, ListItemValue):
            mappings[field_id] = {
                "source": "list-item",
                "fieldId": source.fieldKey or CURRENT_ITEM_ID_FIELD,
            }
        else:
            values[field_id] = source.value
    return values, mappings


def _success_port(action: BlueprintAction) -> str:
    if isinstance(
        action,
        (
            InsertRecordAction,
            UpdateRecordAction,
            DeleteRecordAction,
            RefreshCollectionAction,
        ),
    ):
        return "success"
    return "next"


def _edge(
    seed: str,
    screen_key: str,
    workflow_key: str,
    index: int | str,
    from_id: str,
    from_port: str,
    to_id: str,
) -> dict[str, Any]:
    suffix = str(index + 1) if isinstance(index, int) else index
    return {
        "id": _id("edge", seed, screen_key, workflow_key, suffix),
        "fromNodeId": from_id,
        "fromPort": from_port,
        "toNodeId": to_id,
        "toPort": "in",
    }


def _padding(value: int = 0) -> dict[str, int | str]:
    return {"mode": "all", "top": value, "right": value, "bottom": value, "left": value}


def _id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:20]
    return f"assistant_{prefix}_{digest}"
