from __future__ import annotations

import pytest
from app.application.assistant.normalization import (
    blueprint_semantic_issues,
    normalize_blueprint_payload,
)
from app.application.contracts.assistant import AppBlueprintV1
from app.application.contracts.assistant_generation import build_generation_schema


def test_normalization_replaces_unsafe_design_values_with_allowlisted_defaults() -> None:
    payload = {
        "design": {
            "style": "glassmorphic<script>",
            "palette": "#ff00ff",
            "typography": "url(https://example.test/font.woff2)",
            "radius": "999999px",
            "density": "tiny",
            "css": "body { display: none }",
        },
        "screens": [],
    }

    normalize_blueprint_payload(payload)

    assert payload["design"] == {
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


def test_generation_schema_flattens_component_discriminator() -> None:
    schema = build_generation_schema()
    items = schema["properties"]["screens"]["items"]["properties"]["components"]["items"]

    assert items["properties"]["type"]["enum"] == [
        "text",
        "button",
        "input",
        "image",
        "list",
        "checkbox",
        "dropdown",
        "switch",
        "divider",
        "icon",
        "file-input",
        "chat",
    ]
    # The flat schema keeps every branch property as an optional sibling so the
    # model can choose the discriminator itself.
    assert "label" in items["properties"]
    assert "text" in items["properties"]
    assert items["required"] == ["key", "type"]


def test_generation_schema_flattens_action_discriminator() -> None:
    schema = build_generation_schema()
    actions = schema["properties"]["screens"]["items"]["properties"]["workflows"]["items"][
        "properties"
    ]["actions"]["items"]

    assert "navigate" in actions["properties"]["type"]["enum"]
    assert "insert-record" in actions["properties"]["type"]["enum"]
    assert "ingest-document" in actions["properties"]["type"]["enum"]
    assert "answer-with-documents" in actions["properties"]["type"]["enum"]
    assert "chat-message" in actions["properties"]["type"]["enum"]
    assert actions["required"] == ["type"]


def test_generation_schema_keeps_layout_flat_and_bounded() -> None:
    schema = build_generation_schema()
    screen = schema["properties"]["screens"]["items"]
    layout = screen["properties"]["layout"]
    serialized = str(schema)

    assert layout["maxItems"] == 200
    assert layout["items"]["properties"]["kind"]["enum"] == ["group", "component"]
    assert "children" not in layout["items"]["properties"]
    assert len(serialized) < 100_000


def test_normalizer_moves_label_onto_text_component() -> None:
    payload = {
        "version": 1,
        "summary": "App",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [
                    {"key": "heading", "type": "text", "label": "Welcome"},
                    {"key": "cta", "type": "button", "text": "Continue"},
                ],
                "workflows": [],
            }
        ],
        "collections": [],
    }

    normalize_blueprint_payload(payload)

    components = payload["screens"][0]["components"]
    assert components[0]["text"] == "Welcome"
    assert "label" not in components[0]
    assert components[1]["label"] == "Continue"
    assert "text" not in components[1]


def test_normalizer_drops_properties_that_do_not_belong_to_the_type() -> None:
    payload = {
        "version": 1,
        "summary": "App",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [
                    {"key": "cta", "type": "button", "label": "Continue", "options": ["a"]},
                    {"key": "heading", "type": "text", "text": "Hi", "variant": "solid"},
                ],
                "workflows": [],
            }
        ],
        "collections": [],
    }

    normalize_blueprint_payload(payload)

    components = payload["screens"][0]["components"]
    assert "options" not in components[0]
    assert "variant" not in components[1]


def test_normalizer_binds_a_list_to_its_only_collection() -> None:
    payload = {
        "version": 1,
        "summary": "App",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [{"key": "list", "type": "list", "items": []}],
                "workflows": [],
            }
        ],
        "collections": [
            {
                "key": "notes",
                "name": "Notes",
                "fields": [
                    {"key": "title", "label": "Title", "type": "text"},
                    {"key": "content", "label": "Content", "type": "text"},
                ],
            }
        ],
    }

    normalize_blueprint_payload(payload, collection_fields={"notes": ["title", "content"]})

    component = payload["screens"][0]["components"][0]
    assert component["collectionKey"] == "notes"
    assert component["displayFieldKeys"] == ["title"]
    # A list without a row template gets a concise primary/secondary item design.
    assert component["items"] == [
        {"key": "item_title", "fieldKey": "title"},
        {"key": "item_content", "fieldKey": "content"},
    ]


def test_normalizer_matches_a_pluralized_route_collection_key() -> None:
    payload = {
        "version": 1,
        "summary": "App",
        "screens": [
            {
                "key": "detail",
                "name": "Detail",
                "path": "/note/:id",
                "routeParameters": [{"name": "id", "collectionKey": "note"}],
                "components": [{"key": "title", "type": "text", "text": "Title"}],
                "workflows": [],
            }
        ],
        "collections": [
            {
                "key": "notes",
                "name": "Notes",
                "fields": [{"key": "title", "label": "Title", "type": "text"}],
            }
        ],
    }

    normalize_blueprint_payload(payload, collection_fields={"notes": ["title"]})

    assert payload["screens"][0]["routeParameters"][0]["collectionKey"] == "notes"


def test_normalizer_binds_an_undeclared_route_segment_to_its_collection() -> None:
    payload = {
        "version": 1,
        "summary": "App",
        "screens": [
            {
                "key": "detail",
                "name": "Detail",
                "path": "/note/:id",
                "components": [{"key": "title", "type": "text", "text": "Title"}],
                "workflows": [],
            }
        ],
        "collections": [
            {
                "key": "notes",
                "name": "Notes",
                "fields": [{"key": "title", "label": "Title", "type": "text"}],
            }
        ],
    }

    normalize_blueprint_payload(payload, collection_fields={"notes": ["title"]})

    screen = payload["screens"][0]
    assert screen["routeParameters"] == [{"name": "id", "collectionKey": "notes"}]
    assert screen["recordFields"] == [{"key": "record_title", "fieldKey": "title"}]


def test_normalizer_prefers_editable_route_fields_over_duplicate_read_only_fields() -> None:
    payload = {
        "version": 1,
        "summary": "Editable inventory detail",
        "screens": [
            {
                "key": "detail",
                "name": "Equipment detail",
                "path": "/equipment/:equipmentId",
                "routeParameters": [{"name": "equipmentId", "collectionKey": "equipment"}],
                "components": [
                    {"key": "edit_asset_name", "type": "input", "label": "Asset name"},
                    {
                        "key": "edit_category",
                        "type": "dropdown",
                        "label": "Category",
                        "options": ["Laptop", "Camera"],
                        "recordFieldKey": "category",
                    },
                ],
                "recordFields": [
                    {"key": "record_asset_name", "fieldKey": "asset_name"},
                    {"key": "record_category", "fieldKey": "category"},
                    {"key": "record_notes", "fieldKey": "notes"},
                ],
                "workflows": [],
            }
        ],
        "collections": [],
    }

    normalize_blueprint_payload(
        payload,
        collection_fields={"equipment": ["asset_name", "category", "notes"]},
    )

    screen = payload["screens"][0]
    assert screen["components"][0]["recordFieldKey"] == "asset_name"
    assert screen["recordFields"] == [{"key": "record_notes", "fieldKey": "notes"}]


def test_normalizer_points_list_rows_at_the_detail_screen() -> None:
    payload = {
        "version": 1,
        "summary": "App",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [
                    {
                        "key": "list",
                        "type": "list",
                        "collectionKey": "notes",
                        "displayFieldKeys": ["title"],
                        "items": [{"key": "row", "fieldKey": "title"}],
                    }
                ],
                "workflows": [],
            },
            {
                "key": "detail",
                "name": "Detail",
                "path": "/note/:id",
                "components": [{"key": "title", "type": "text", "text": "Title"}],
                "workflows": [],
            },
        ],
        "collections": [
            {
                "key": "notes",
                "name": "Notes",
                "fields": [{"key": "title", "label": "Title", "type": "text"}],
            }
        ],
    }

    normalize_blueprint_payload(payload, collection_fields={"notes": ["title"]})

    item = payload["screens"][0]["components"][0]["items"][0]
    assert item["onSelectScreenKey"] == "detail"


def test_semantic_gate_rejects_a_divider_only_screen() -> None:
    blueprint = AppBlueprintV1.model_validate(
        {
            "version": 1,
            "summary": "App",
            "screens": [
                {
                    "key": "home",
                    "name": "Home",
                    "path": "/",
                    "components": [{"key": "rule", "type": "divider"}],
                    "workflows": [],
                }
            ],
            "collections": [],
        }
    )

    issues = blueprint_semantic_issues(blueprint)

    assert any("only contains dividers" in issue for issue in issues)


def test_semantic_gate_requires_navigation_between_screens() -> None:
    blueprint = AppBlueprintV1.model_validate(
        {
            "version": 1,
            "summary": "App",
            "screens": [
                {
                    "key": "home",
                    "name": "Home",
                    "path": "/",
                    "components": [{"key": "cta", "type": "button", "label": "Go"}],
                    "workflows": [],
                },
                {
                    "key": "detail",
                    "name": "Detail",
                    "path": "/detail",
                    "components": [{"key": "text", "type": "text", "text": "Hi"}],
                    "workflows": [],
                },
            ],
            "collections": [],
        }
    )

    issues = blueprint_semantic_issues(blueprint)

    assert any("no workflow that navigates" in issue for issue in issues)


def test_semantic_gate_accepts_a_navigating_proposal() -> None:
    blueprint = AppBlueprintV1.model_validate(
        {
            "version": 1,
            "summary": "App",
            "screens": [
                {
                    "key": "home",
                    "name": "Home",
                    "path": "/",
                    "components": [{"key": "cta", "type": "button", "label": "Go"}],
                    "workflows": [
                        {
                            "key": "go",
                            "name": "Go",
                            "triggerComponentKey": "cta",
                            "event": "click",
                            "actions": [{"type": "navigate", "targetScreenKey": "detail"}],
                        }
                    ],
                },
                {
                    "key": "detail",
                    "name": "Detail",
                    "path": "/detail",
                    "components": [{"key": "text", "type": "text", "text": "Hi"}],
                    "workflows": [],
                },
            ],
            "collections": [],
        }
    )

    assert blueprint_semantic_issues(blueprint) == []


def test_semantic_gate_rejects_a_partially_unreachable_app() -> None:
    payload = {
        "version": 1,
        "summary": "App",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [{"key": "open", "type": "button", "label": "Open"}],
                "workflows": [
                    {
                        "key": "open_detail",
                        "name": "Open detail",
                        "triggerComponentKey": "open",
                        "event": "click",
                        "actions": [{"type": "navigate", "targetScreenKey": "detail"}],
                    }
                ],
            },
            {
                "key": "detail",
                "name": "Detail",
                "path": "/detail",
                "components": [{"key": "text", "type": "text", "text": "Detail"}],
                "workflows": [],
            },
            {
                "key": "orphan",
                "name": "Orphan",
                "path": "/orphan",
                "components": [{"key": "text", "type": "text", "text": "Orphan"}],
                "workflows": [],
            },
        ],
        "collections": [],
    }

    issues = blueprint_semantic_issues(AppBlueprintV1.model_validate(payload))

    assert any("'orphan'" in issue and "unreachable" in issue for issue in issues)


def test_semantic_gate_rejects_record_mutation_without_route_context() -> None:
    payload = {
        "version": 1,
        "summary": "Notes",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [{"key": "delete", "type": "button", "label": "Delete"}],
                "workflows": [
                    {
                        "key": "delete_note",
                        "name": "Delete note",
                        "triggerComponentKey": "delete",
                        "event": "click",
                        "actions": [
                            {"type": "delete-record", "collectionKey": "notes", "confirm": True}
                        ],
                    }
                ],
            }
        ],
        "collections": [
            {
                "key": "notes",
                "name": "Notes",
                "fields": [{"key": "title", "label": "Title", "type": "text"}],
            }
        ],
    }

    issues = blueprint_semantic_issues(AppBlueprintV1.model_validate(payload))

    assert any("without route record context" in issue for issue in issues)


@pytest.mark.unit
def test_normalizer_is_idempotent() -> None:
    payload = {
        "version": 1,
        "summary": "App",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [{"key": "heading", "type": "text", "label": "Welcome"}],
                "workflows": [],
            }
        ],
        "collections": [],
    }

    first = normalize_blueprint_payload(dict(payload))
    second = normalize_blueprint_payload(dict(first))

    assert first == second
