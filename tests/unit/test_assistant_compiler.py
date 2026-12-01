"""Compilation tests for the extended blueprint contract."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from itertools import pairwise

import pytest
from app.application.assistant.compiler import compile_blueprint
from app.application.assistant.verification import verify_compiled_blueprint
from app.application.contracts.assistant import AppBlueprintV1
from app.application.projects.validation import validate_project_document
from app.domain.errors import InvalidAssistantProposalError

TIMESTAMP = datetime(2026, 11, 15, tzinfo=UTC)


def notes_blueprint() -> dict:
    return {
        "version": 1,
        "summary": "A notes app with a list and a detail screen.",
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
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [
                    {
                        "key": "note_list",
                        "type": "list",
                        "collectionKey": "notes",
                        "displayFieldKeys": ["title"],
                        "items": [
                            {"key": "row", "fieldKey": "title", "onSelectScreenKey": "detail"}
                        ],
                    }
                ],
                "workflows": [],
            },
            {
                "key": "detail",
                "name": "Detail",
                "path": "/note/:noteId",
                "routeParameters": [{"name": "noteId", "collectionKey": "notes"}],
                "components": [{"key": "title", "type": "text", "text": "Title"}],
                "workflows": [],
                "recordFields": [{"key": "record_content", "fieldKey": "content"}],
            },
        ],
    }


def compile_notes():
    return compile_blueprint(
        AppBlueprintV1.model_validate(notes_blueprint()),
        project_id="project_notes",
        project_name="Notes",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )


def test_list_items_compile_to_bound_children() -> None:
    compiled = compile_notes()

    home = compiled.document["screens"][0]
    list_node = home["nodes"][0]

    assert list_node["type"] == "listview"
    assert len(list_node["children"]) == 1
    child = list_node["children"][0]
    assert child["bindings"] == [
        {
            "target": "text.content",
            "value": {
                "source": "list-item",
                "fieldId": compiled.collections[0].fields[0].id,
            },
        }
    ]


def test_blueprint_design_compiles_to_project_tokens_and_reusable_styles() -> None:
    payload = notes_blueprint()
    payload["design"] = {
        "style": "editorial",
        "palette": "rose",
        "typography": "editorial-serif",
        "radius": "rounded",
        "density": "spacious",
    }

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_notes",
        project_name="Notes",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    design_system = compiled.document["designSystem"]
    assert design_system["colors"]["primary"] == "#be123c"
    assert design_system["typography"]["headingFontFamily"].startswith("Georgia")
    home = compiled.document["screens"][0]
    assert home["appearance"]["backgroundColor"] == design_system["colors"]["canvas"]
    assert home["nodes"][0]["styleId"] == "assistant_style_list"


def test_design_field_style_compiles_into_form_control_props() -> None:
    payload = notes_blueprint()
    payload["design"] = {"style": "editorial", "fieldStyle": "underline"}
    payload["screens"][0]["components"].append(
        {"key": "email", "type": "input", "label": "Email"},
    )

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_notes",
        project_name="Notes",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    nodes = compiled.document["screens"][0]["nodes"]
    assert next(node for node in nodes if node["type"] == "input")["props"]["fieldStyle"] == (
        "underline"
    )


def test_list_selection_compiles_to_record_aware_navigation() -> None:
    compiled = compile_notes()

    home = compiled.document["screens"][0]
    behaviors = home["behaviors"]
    load_behavior = next(candidate for candidate in behaviors if candidate["event"] == "load")
    click_behavior = next(candidate for candidate in behaviors if candidate["event"] == "click")
    assert load_behavior["name"]

    graph = next(
        candidate
        for candidate in home["logicGraphs"]
        if candidate["id"] == click_behavior["graphId"]
    )
    action = next(node for node in graph["nodes"] if node["kind"] == "action")
    assert action["payload"]["type"] == "navigate"
    assert action["payload"]["recordContext"] == {
        "collectionId": compiled.collections[0].id,
        "recordId": "",
    }
    assert action["inputMappings"] == {"$recordId": {"source": "list-item", "fieldId": "$id"}}


def test_route_parameters_compile_to_record_identifier_bindings() -> None:
    compiled = compile_notes()

    detail = compiled.document["screens"][1]
    assert detail["routeParameters"] == [
        {
            "name": "noteId",
            "source": {
                "kind": "record-id",
                "collectionId": compiled.collections[0].id,
                "identifierKey": compiled.collections[0].identifier.key,
            },
        }
    ]


def test_record_fields_compile_to_bound_text_nodes() -> None:
    compiled = compile_notes()

    detail = compiled.document["screens"][1]
    record_node = next(
        node
        for node in detail["nodes"]
        if node.get("bindings")
        and node["bindings"][0]["value"]["fieldId"] == compiled.collections[0].fields[1].id
    )
    assert record_node["bindings"] == [
        {
            "target": "text.content",
            "value": {
                "source": "list-item",
                "fieldId": compiled.collections[0].fields[1].id,
            },
        }
    ]


def test_editable_record_fields_and_chained_conditions_compile() -> None:
    payload = notes_blueprint()
    detail = payload["screens"][1]
    detail["recordFields"] = []
    detail["components"] = [
        {"key": "heading", "type": "text", "text": "Edit note"},
        {
            "key": "edit_title",
            "type": "input",
            "label": "Title",
            "recordFieldKey": "title",
        },
        {
            "key": "edit_content",
            "type": "input",
            "label": "Content",
            "inputType": "date",
            "recordFieldKey": "content",
        },
        {"key": "save", "type": "button", "label": "Save"},
    ]
    detail["workflows"] = [
        {
            "key": "save_note",
            "name": "Save note",
            "triggerComponentKey": "save",
            "event": "click",
            "conditions": [
                {"componentKey": "edit_title", "operator": "is-not-empty"},
                {"componentKey": "edit_content", "operator": "is-not-empty"},
            ],
            "actions": [{"type": "show-message", "message": "Saved"}],
        }
    ]

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_notes",
        project_name="Notes",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    compiled_detail = compiled.document["screens"][1]
    editable = compiled_detail["nodes"][1]
    assert editable["bindings"] == [
        {
            "target": "input.value",
            "value": {
                "source": "list-item",
                "fieldId": compiled.collections[0].fields[0].id,
            },
        }
    ]
    assert compiled_detail["nodes"][2]["props"]["inputType"] == "date"
    graph = compiled_detail["logicGraphs"][0]
    conditions = [node for node in graph["nodes"] if node["kind"] == "condition"]
    assert len(conditions) == 2
    assert any(
        edge["fromNodeId"] == conditions[0]["id"]
        and edge["toNodeId"] == conditions[1]["id"]
        and edge["fromPort"] == "true"
        for edge in graph["edges"]
    )


def test_six_field_inventory_detail_fits_after_using_editable_bindings() -> None:
    payload = notes_blueprint()
    payload["collections"][0]["fields"] = [
        {"key": "asset_name", "label": "Asset name", "type": "text", "required": True},
        {"key": "asset_code", "label": "Asset code", "type": "text", "required": True},
        {"key": "category", "label": "Category", "type": "text", "required": True},
        {"key": "quantity", "label": "Quantity", "type": "number", "required": True},
        {"key": "purchase_date", "label": "Purchase date", "type": "date"},
        {"key": "notes", "label": "Notes", "type": "text"},
    ]
    home_list = payload["screens"][0]["components"][0]
    home_list["displayFieldKeys"] = ["asset_name", "asset_code", "category", "quantity"]
    home_list["items"] = [{"key": "asset", "fieldKey": "asset_name", "onSelectScreenKey": "detail"}]
    detail = payload["screens"][1]
    detail["recordFields"] = []
    detail["components"] = [
        {"key": "heading", "type": "text", "text": "Equipment detail", "level": "display"},
        {
            "key": "name",
            "type": "input",
            "label": "Asset name",
            "recordFieldKey": "asset_name",
        },
        {
            "key": "code",
            "type": "input",
            "label": "Asset code",
            "recordFieldKey": "asset_code",
        },
        {
            "key": "category",
            "type": "dropdown",
            "label": "Category",
            "options": ["Laptop", "Camera", "Audio", "Networking"],
            "recordFieldKey": "category",
        },
        {
            "key": "quantity",
            "type": "input",
            "label": "Quantity",
            "inputType": "number",
            "recordFieldKey": "quantity",
        },
        {
            "key": "purchase_date",
            "type": "input",
            "label": "Purchase date",
            "inputType": "date",
            "recordFieldKey": "purchase_date",
        },
        {
            "key": "notes",
            "type": "input",
            "label": "Notes",
            "multiline": True,
            "recordFieldKey": "notes",
        },
        {"key": "save", "type": "button", "label": "Save changes"},
        {"key": "delete", "type": "button", "label": "Delete equipment"},
        {"key": "back", "type": "button", "label": "Back to inventory"},
    ]
    detail["workflows"] = [
        {
            "key": "back_home",
            "name": "Back to inventory",
            "triggerComponentKey": "back",
            "event": "click",
            "actions": [{"type": "navigate", "targetScreenKey": "home"}],
        }
    ]

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_inventory",
        project_name="Equipment inventory",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )
    report = verify_compiled_blueprint(compiled)

    assert report.passed is True
    detail_nodes = compiled.document["screens"][1]["nodes"]
    assert max(float(node["y"]) + float(node["h"]) for node in detail_nodes) <= 780
    assert detail_nodes[0]["y"] == 32
    assert all(
        float(current["y"]) == float(previous["y"]) + float(previous["h"]) + 16
        for previous, current in pairwise(detail_nodes)
    )


def test_eight_field_job_application_crud_uses_compact_verified_layout() -> None:
    field_specs = [
        ("company", "Company", "text", True),
        ("position", "Position", "text", True),
        ("application_date", "Application date", "date", True),
        ("stage", "Stage", "text", True),
        ("remote", "Remote", "boolean", False),
        ("contact_name", "Contact name", "text", False),
        ("salary", "Salary", "number", False),
        ("notes", "Notes", "text", False),
    ]
    fields = [
        {"key": key, "label": label, "type": field_type, "required": required}
        for key, label, field_type, required in field_specs
    ]
    create_components = [
        {"key": "create_heading", "type": "text", "text": "Add application", "level": "display"},
        {"key": "company", "type": "input", "label": "Company"},
        {"key": "position", "type": "input", "label": "Position"},
        {
            "key": "application_date",
            "type": "input",
            "label": "Application date",
            "inputType": "date",
        },
        {
            "key": "stage",
            "type": "dropdown",
            "label": "Stage",
            "options": [
                "Interested",
                "Applied",
                "Screening",
                "Interview",
                "Offer",
                "Rejected",
                "Withdrawn",
            ],
        },
        {"key": "remote", "type": "checkbox", "label": "Remote work"},
        {"key": "contact_name", "type": "input", "label": "Contact name"},
        {"key": "salary", "type": "input", "label": "Salary", "inputType": "number"},
        {"key": "notes", "type": "input", "label": "Notes", "multiline": True},
        {"key": "create", "type": "button", "label": "Add application"},
        {"key": "cancel", "type": "button", "label": "Back", "variant": "text"},
    ]
    detail_components = [
        {"key": "detail_heading", "type": "text", "text": "Application", "level": "display"},
        {
            "key": "edit_stage",
            "type": "dropdown",
            "label": "Stage",
            "options": [
                "Interested",
                "Applied",
                "Screening",
                "Interview",
                "Offer",
                "Rejected",
                "Withdrawn",
            ],
            "recordFieldKey": "stage",
        },
        {
            "key": "edit_contact_name",
            "type": "input",
            "label": "Contact name",
            "recordFieldKey": "contact_name",
        },
        {
            "key": "edit_salary",
            "type": "input",
            "label": "Salary",
            "inputType": "number",
            "recordFieldKey": "salary",
        },
        {
            "key": "edit_notes",
            "type": "input",
            "label": "Notes",
            "multiline": True,
            "recordFieldKey": "notes",
        },
        {"key": "save", "type": "button", "label": "Save changes"},
        {"key": "delete", "type": "button", "label": "Delete application"},
        {"key": "back", "type": "button", "label": "Back", "variant": "text"},
    ]
    component_values = {
        key: {"source": "component", "componentKey": key} for key, *_ in field_specs
    }
    payload = {
        "version": 1,
        "summary": "A complete job application tracker.",
        "collections": [{"key": "applications", "name": "Applications", "fields": fields}],
        "screens": [
            {
                "key": "home",
                "name": "Job Applications",
                "path": "/",
                "components": [
                    {
                        "key": "home_heading",
                        "type": "text",
                        "text": "Job Applications",
                        "level": "display",
                    },
                    {
                        "key": "application_list",
                        "type": "list",
                        "collectionKey": "applications",
                        "displayFieldKeys": ["company", "position", "stage", "application_date"],
                        "emptyText": "No applications tracked yet",
                        "items": [
                            {
                                "key": "company_row",
                                "fieldKey": "company",
                                "onSelectScreenKey": "detail",
                            },
                            {
                                "key": "position_row",
                                "fieldKey": "position",
                                "onSelectScreenKey": "detail",
                            },
                        ],
                    },
                    {"key": "add", "type": "button", "label": "Add application"},
                ],
                "workflows": [
                    {
                        "key": "open_create",
                        "name": "Add application",
                        "triggerComponentKey": "add",
                        "event": "click",
                        "actions": [{"type": "navigate", "targetScreenKey": "create"}],
                    }
                ],
            },
            {
                "key": "create",
                "name": "Add Application",
                "path": "/applications/new",
                "components": create_components,
                "workflows": [
                    {
                        "key": "create_application",
                        "name": "Create application",
                        "triggerComponentKey": "create",
                        "event": "click",
                        "conditions": [
                            {"componentKey": key, "operator": "is-not-empty"}
                            for key in ("company", "position", "application_date", "stage")
                        ],
                        "actions": [
                            {
                                "type": "insert-record",
                                "collectionKey": "applications",
                                "values": component_values,
                            },
                            {"type": "show-message", "message": "Application added."},
                            {"type": "navigate", "targetScreenKey": "home"},
                        ],
                    },
                    {
                        "key": "cancel_create",
                        "name": "Back to applications",
                        "triggerComponentKey": "cancel",
                        "event": "click",
                        "actions": [{"type": "navigate", "targetScreenKey": "home"}],
                    },
                ],
            },
            {
                "key": "detail",
                "name": "Application detail",
                "path": "/applications/:applicationId",
                "routeParameters": [{"name": "applicationId", "collectionKey": "applications"}],
                "recordFields": [
                    {"key": f"record_{key}", "fieldKey": key}
                    for key in ("company", "position", "application_date", "remote")
                ],
                "components": detail_components,
                "workflows": [
                    {
                        "key": "update_application",
                        "name": "Update application",
                        "triggerComponentKey": "save",
                        "event": "click",
                        "actions": [
                            {
                                "type": "update-record",
                                "collectionKey": "applications",
                                "values": {
                                    "stage": {"source": "component", "componentKey": "edit_stage"},
                                    "contact_name": {
                                        "source": "component",
                                        "componentKey": "edit_contact_name",
                                    },
                                    "salary": {
                                        "source": "component",
                                        "componentKey": "edit_salary",
                                    },
                                    "notes": {"source": "component", "componentKey": "edit_notes"},
                                },
                            },
                            {"type": "show-message", "message": "Application updated."},
                        ],
                    },
                    {
                        "key": "delete_application",
                        "name": "Delete application",
                        "triggerComponentKey": "delete",
                        "event": "click",
                        "actions": [
                            {
                                "type": "delete-record",
                                "collectionKey": "applications",
                                "confirm": True,
                            },
                            {"type": "navigate", "targetScreenKey": "home"},
                        ],
                    },
                    {
                        "key": "back_home",
                        "name": "Back to applications",
                        "triggerComponentKey": "back",
                        "event": "click",
                        "actions": [{"type": "navigate", "targetScreenKey": "home"}],
                    },
                ],
            },
        ],
    }

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_job_applications",
        project_name="Job Applications",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )
    report = verify_compiled_blueprint(compiled)

    assert report.passed is True
    assert all(viewport.passed for viewport in report.viewports)
    for screen_index in (1, 2):
        nodes = compiled.document["screens"][screen_index]["nodes"]
        assert nodes[0]["y"] == 24
        assert max(float(node["y"]) + float(node["h"]) for node in nodes) <= 780
        assert all(
            float(current["y"]) == float(previous["y"]) + float(previous["h"]) + 8
            for previous, current in pairwise(nodes)
        )
    detail_actions = [
        node["payload"]["type"]
        for graph in compiled.document["screens"][2]["logicGraphs"]
        for node in graph["nodes"]
        if node["kind"] == "action"
    ]
    assert {"update-record", "delete-record", "navigate"}.issubset(detail_actions)


def test_unbound_dynamic_route_is_rejected() -> None:
    payload = notes_blueprint()
    payload["screens"][1]["routeParameters"] = []
    payload["screens"][1]["recordFields"] = []

    with pytest.raises(InvalidAssistantProposalError, match="without binding it to a record"):
        compile_blueprint(
            AppBlueprintV1.model_validate(payload),
            project_id="project_notes",
            project_name="Notes",
            project_type="app",
            base_revision=1,
            created_at=TIMESTAMP,
            updated_at=TIMESTAMP,
        )


def test_record_actions_compile_to_crud_payloads() -> None:
    payload = notes_blueprint()
    payload["screens"][0]["components"].append(
        {"key": "title_input", "type": "input", "label": "Title"}
    )
    payload["screens"][0]["workflows"] = [
        {
            "key": "save",
            "name": "Save",
            "triggerComponentKey": "title_input",
            "event": "click",
            "actions": [
                {
                    "type": "insert-record",
                    "collectionKey": "notes",
                    "values": {"title": {"source": "component", "componentKey": "title_input"}},
                },
                {"type": "delete-record", "collectionKey": "notes", "confirm": True},
            ],
        }
    ]

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_notes",
        project_name="Notes",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    home = compiled.document["screens"][0]
    graph = home["logicGraphs"][0]
    actions = [node for node in graph["nodes"] if node["kind"] == "action"]
    insert = next(node for node in actions if node["payload"]["type"] == "insert-record")
    delete = next(node for node in actions if node["payload"]["type"] == "delete-record")

    assert insert["payload"]["collectionId"] == compiled.collections[0].id
    assert insert["inputMappings"] == {
        compiled.collections[0].fields[0].id: {
            "source": "component",
            "nodeId": home["nodes"][1]["id"],
            "property": "value",
        }
    }
    assert delete["payload"]["confirm"] is True
    assert delete["inputMappings"] == {"$recordId": {"source": "list-item", "fieldId": "$id"}}


def test_compilation_is_deterministic() -> None:
    first = compile_notes()
    second = compile_notes()

    assert json.dumps(first.document, sort_keys=True) == json.dumps(second.document, sort_keys=True)


def test_app_compilation_designs_tablet_and_desktop_layouts() -> None:
    compiled = compile_notes()

    list_node = compiled.document["screens"][0]["nodes"][0]
    detail_title = compiled.document["screens"][1]["nodes"][0]

    assert list_node["responsive"] == {
        "tablet": {"x": 64.0, "w": 640.0},
        "desktop": {"x": 120.0, "w": 960.0},
    }
    assert detail_title["responsive"] == {
        "tablet": {"x": 64.0, "w": 640.0, "h": 32.0},
        "desktop": {"x": 280.0, "w": 640.0, "h": 32.0},
    }
    report = verify_compiled_blueprint(compiled)
    assert report.passed is True
    assert [result.id for result in report.viewports if result.passed] == [
        "mobile",
        "tablet",
        "desktop",
    ]


def test_authored_layout_centers_nested_components_and_compiles_surface_border() -> None:
    payload = {
        "version": 1,
        "summary": "A centered, polished action screen.",
        "collections": [],
        "design": {
            "style": "product",
            "palette": "monochrome",
            "typography": "modern-sans",
            "radius": "soft",
            "density": "spacious",
            "fieldStyle": "outline",
            "horizontalAlignment": "center",
            "verticalAlignment": "center",
            "surface": "outlined",
        },
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [
                    {"key": "heading", "type": "text", "text": "Ready", "level": "display"},
                    {"key": "primary", "type": "button", "label": "Continue"},
                    {"key": "secondary", "type": "button", "label": "Cancel", "variant": "outline"},
                ],
                "workflows": [
                    {
                        "key": "continue",
                        "name": "Continue",
                        "triggerComponentKey": "primary",
                        "event": "click",
                        "actions": [{"type": "show-message", "message": "Ready"}],
                    }
                ],
                "layout": [
                    {
                        "kind": "group",
                        "key": "card",
                        "layout": "column",
                        "order": 0,
                        "mainAxisAlignment": "center",
                        "crossAxisAlignment": "center",
                        "gap": "comfortable",
                        "padding": "spacious",
                        "surface": "outlined",
                        "width": "content",
                    },
                    {
                        "kind": "component",
                        "key": "place_heading",
                        "componentKey": "heading",
                        "parentKey": "card",
                        "order": 0,
                        "width": "stretch",
                    },
                    {
                        "kind": "group",
                        "key": "actions",
                        "layout": "row",
                        "parentKey": "card",
                        "order": 1,
                        "mainAxisAlignment": "center",
                        "crossAxisAlignment": "center",
                        "gap": "compact",
                        "padding": "none",
                        "surface": "plain",
                        "width": "content",
                    },
                    {
                        "kind": "component",
                        "key": "place_primary",
                        "componentKey": "primary",
                        "parentKey": "actions",
                        "order": 0,
                        "width": "content",
                    },
                    {
                        "kind": "component",
                        "key": "place_secondary",
                        "componentKey": "secondary",
                        "parentKey": "actions",
                        "order": 1,
                        "width": "content",
                    },
                ],
            }
        ],
    }

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_centered",
        project_name="Centered",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    root = compiled.document["screens"][0]["nodes"][0]
    assert root["type"] == "column"
    assert root["x"] == 24
    assert root["responsive"]["tablet"]["x"] == 64
    assert root["responsive"]["desktop"]["x"] == 280
    assert root["y"] > 24
    assert root["appearance"]["borderStyle"] == "solid"
    assert root["appearance"]["borderWidth"] == 1
    assert root["props"]["crossAxisAlignment"] == "center"
    assert [child["type"] for child in root["children"]] == ["text", "row"]
    assert [child["type"] for child in root["children"][1]["children"]] == [
        "button",
        "button",
    ]
    assert verify_compiled_blueprint(compiled).passed is True


def test_route_aware_record_actions_use_the_route_record_id() -> None:
    payload = notes_blueprint()
    payload["screens"][1]["components"].append(
        {"key": "delete", "type": "button", "label": "Delete", "variant": "outline"}
    )
    payload["screens"][1]["workflows"] = [
        {
            "key": "delete_note",
            "name": "Delete note",
            "triggerComponentKey": "delete",
            "event": "click",
            "actions": [
                {"type": "delete-record", "collectionKey": "notes", "confirm": True},
                {"type": "navigate", "targetScreenKey": "home"},
            ],
        }
    ]

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_notes",
        project_name="Notes",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    detail = compiled.document["screens"][1]
    delete = next(
        node
        for node in detail["logicGraphs"][0]["nodes"]
        if node.get("payload", {}).get("type") == "delete-record"
    )
    assert delete["inputMappings"]["$recordId"] == {
        "source": "variable",
        "name": "route.recordId",
    }


def test_authored_text_heights_grow_for_narrow_rows() -> None:
    payload = {
        "version": 1,
        "summary": "A centered document upload screen.",
        "design": {
            "horizontalAlignment": "center",
            "verticalAlignment": "center",
            "surface": "subtle",
        },
        "screens": [
            {
                "key": "home",
                "name": "Upload",
                "path": "/",
                "components": [
                    {
                        "key": "heading",
                        "type": "text",
                        "text": "Your documents, in focus",
                        "level": "display",
                    },
                    {
                        "key": "intro",
                        "type": "text",
                        "text": "Upload a document to ask questions about it",
                        "level": "body",
                    },
                    {"key": "file", "type": "file-input", "label": "Choose a document"},
                    {
                        "key": "status",
                        "type": "text",
                        "text": "Wait for processing before opening chat",
                        "level": "body",
                    },
                    {"key": "open", "type": "button", "label": "Open chat"},
                ],
                "workflows": [],
                "layout": [
                    {
                        "kind": "group",
                        "key": "card",
                        "layout": "column",
                        "order": 0,
                        "mainAxisAlignment": "center",
                        "crossAxisAlignment": "center",
                        "gap": "comfortable",
                        "padding": "comfortable",
                        "surface": "subtle",
                        "width": "content",
                    },
                    {
                        "kind": "component",
                        "key": "place_heading",
                        "componentKey": "heading",
                        "parentKey": "card",
                        "order": 0,
                        "width": "stretch",
                    },
                    {
                        "kind": "group",
                        "key": "intro_row",
                        "layout": "row",
                        "parentKey": "card",
                        "order": 1,
                        "mainAxisAlignment": "center",
                        "crossAxisAlignment": "start",
                        "gap": "compact",
                        "padding": "none",
                        "surface": "plain",
                        "width": "content",
                    },
                    {
                        "kind": "component",
                        "key": "place_intro",
                        "componentKey": "intro",
                        "parentKey": "intro_row",
                        "order": 0,
                        "width": "content",
                    },
                    {
                        "kind": "component",
                        "key": "place_status",
                        "componentKey": "status",
                        "parentKey": "intro_row",
                        "order": 1,
                        "width": "content",
                    },
                    {
                        "kind": "component",
                        "key": "place_file",
                        "componentKey": "file",
                        "parentKey": "card",
                        "order": 2,
                        "width": "stretch",
                    },
                    {
                        "kind": "component",
                        "key": "place_open",
                        "componentKey": "open",
                        "parentKey": "card",
                        "order": 3,
                        "width": "content",
                    },
                ],
            }
        ],
    }

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_wrapped",
        project_name="Wrapped",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    root = compiled.document["screens"][0]["nodes"][0]
    row = root["children"][1]
    intro, status = row["children"]
    assert intro["type"] == "text"
    assert float(intro["h"]) >= 48
    assert float(status["h"]) >= 48
    assert float(intro["props"]["lineHeight"]) == 1.25
    assert float(intro["responsive"]["tablet"]["h"]) >= 48
    assert verify_compiled_blueprint(compiled).passed is True


def test_design_change_targets_only_the_named_component() -> None:
    payload = {
        "version": 1,
        "summary": "A focused action screen.",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [
                    {"key": "heading", "type": "text", "text": "Ready", "level": "display"},
                    {"key": "primary", "type": "button", "label": "Continue"},
                    {"key": "secondary", "type": "button", "label": "Cancel", "variant": "outline"},
                ],
                "workflows": [],
            }
        ],
        "designChanges": [
            {
                "type": "center-horizontal",
                "targetComponentKey": "primary",
                "value": "center",
            }
        ],
    }

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_targeted",
        project_name="Targeted",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    nodes = compiled.document["screens"][0]["nodes"]
    primary = nodes[1]
    secondary = nodes[2]
    assert primary["x"] == (390 - int(primary["w"])) // 2
    assert primary["responsive"]["desktop"]["x"] == (1200 - int(primary["w"])) // 2
    assert secondary["x"] == 24
    assert verify_compiled_blueprint(compiled).passed is True


def test_chat_style_is_compiled_into_the_project_document() -> None:
    payload = {
        "version": 1,
        "summary": "A styled chat screen.",
        "screens": [
            {
                "key": "home",
                "name": "Chat",
                "path": "/",
                "components": [
                    {
                        "key": "chat",
                        "type": "chat",
                        "title": "Ask",
                        "style": {
                            "headerTone": "primary",
                            "bubbleRadius": "pill",
                            "userBubbleTone": "accent",
                            "assistantBubbleTone": "surface-elevated",
                            "composerTone": "canvas",
                            "sendVariant": "outline",
                            "border": "outlined",
                            "spacing": "spacious",
                            "citationsTone": "primary",
                            "headerTextSize": "large",
                            "headerTextWeight": "bold",
                            "headerTextAlign": "center",
                            "bubbleTextSize": "medium",
                            "bubbleTextWeight": "semibold",
                            "bubbleMaxWidth": "wide",
                            "emptyTextSize": "large",
                            "emptyTextAlign": "start",
                            "inputTextSize": "large",
                            "inputTextWeight": "semibold",
                            "sendTextSize": "large",
                            "sendTextWeight": "bold",
                        },
                    }
                ],
                "workflows": [],
            }
        ],
    }

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_chat_style",
        project_name="Chat style",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    style = compiled.document["screens"][0]["nodes"][0]["props"]["style"]
    assert style["headerTone"] == "primary"
    assert style["bubbleRadius"] == "pill"
    assert style["sendVariant"] == "outline"
    assert style["citationsTone"] == "primary"
    assert style["headerTextSize"] == "large"
    assert style["headerTextAlign"] == "center"
    assert style["bubbleMaxWidth"] == "wide"
    assert style["sendTextWeight"] == "bold"
    assert validate_project_document(
        compiled.document,
        project_id="project_chat_style",
        name="Chat style",
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )[0]


def test_website_compilation_wraps_widgets_in_a_responsive_section() -> None:
    payload = {
        "version": 1,
        "summary": "A product landing page.",
        "collections": [],
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [
                    {"key": "heading", "type": "text", "text": "Build faster", "level": "display"},
                    {"key": "cta", "type": "button", "label": "Get started"},
                ],
                "workflows": [
                    {
                        "key": "cta_feedback",
                        "name": "Get started",
                        "triggerComponentKey": "cta",
                        "event": "click",
                        "actions": [{"type": "show-message", "message": "Welcome"}],
                    }
                ],
            }
        ],
    }

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_site",
        project_name="Site",
        project_type="website",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )

    section = compiled.document["screens"][0]["nodes"][0]
    assert section["type"] == "column"
    assert section["responsive"]["desktop"]["w"] == 1200
    assert [child["type"] for child in section["children"]] == ["text", "button"]
    assert section["children"][0]["props"]["fontWeight"] == "bold"


def test_token_only_styling_fields_compile_into_project_props() -> None:
    payload = notes_blueprint()
    components = payload["screens"][0]["components"]
    components[0].update(
        {
            "itemStyle": {
                "background": "surface",
                "text": "text",
                "border": "border",
                "radius": "small",
            },
            "selectedItemStyle": {"background": "surface-elevated"},
            "pressedItemStyle": {"background": "canvas"},
            "dividerColor": "border",
            "dividerThickness": 1,
            "selectionEnabled": True,
            "emptySurface": "canvas",
            "emptyTextStyle": {"fontSize": 13, "textTransform": "uppercase"},
            "scrollbarHidden": True,
        }
    )
    components.extend(
        [
            {
                "key": "styled_button",
                "type": "button",
                "label": "Open",
                "variant": "solid",
                "textStyle": {"fontSize": 18, "textTransform": "uppercase"},
                "icon": "chevron-right",
                "iconPosition": "right",
            },
            {
                "key": "styled_input",
                "type": "input",
                "label": "TITLE",
                "placeholder": "Value",
                "labelStyle": {"fontSize": 11, "textTransform": "uppercase"},
            },
            {"key": "styled_divider", "type": "divider", "color": "primary"},
            {
                "key": "styled_icon",
                "type": "icon",
                "icon": "chevron-right",
                "label": "Next",
                "color": "text-muted",
            },
            {
                "key": "styled_text",
                "type": "text",
                "text": "Clamped",
                "level": "body",
                "lineClamp": 2,
            },
        ]
    )

    compiled = compile_blueprint(
        AppBlueprintV1.model_validate(payload),
        project_id="project_styled",
        project_name="Styled",
        project_type="app",
        base_revision=1,
        created_at=TIMESTAMP,
        updated_at=TIMESTAMP,
    )
    nodes = compiled.document["screens"][0]["nodes"]
    by_type = {
        node["type"]: node
        for node in nodes
        if node["type"]
        in {
            "listview",
            "button",
            "input",
            "divider",
            "icon",
            "text",
        }
    }

    list_props = by_type["listview"]["props"]
    assert list_props["itemAppearance"]["backgroundColor"] == "var(--novy-surface)"
    assert list_props["itemAppearance"]["borderColor"] == "var(--novy-hairline)"
    assert list_props["itemSelectedAppearance"]["backgroundColor"] == "var(--novy-surface-subtle)"
    assert list_props["itemPressedAppearance"]["backgroundColor"] == "var(--novy-canvas)"
    # ListView dividers persist a literal color; appearance tokens keep CSS vars.
    assert list_props["dividerColor"] == compiled.document["designSystem"]["colors"]["border"]
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", list_props["dividerColor"])
    assert list_props["showDividers"] is True
    assert list_props["selectionEnabled"] is True
    assert list_props["emptyStateAppearance"]["backgroundColor"] == "var(--novy-canvas)"
    assert list_props["emptyStateTextStyle"]["fontSize"] == 13
    assert list_props["scrollbarVisibility"] == "hidden"

    assert by_type["button"]["props"]["icon"] == "chevron-right"
    assert by_type["button"]["props"]["textStyle"]["fontSize"] == 18
    assert by_type["input"]["props"]["labelStyle"]["textTransform"] == "uppercase"
    assert by_type["divider"]["props"]["color"] == "var(--novy-brand)"
    assert by_type["icon"]["props"]["icon"] == "chevron-right"
    assert by_type["icon"]["appearance"]["textColor"] == "var(--novy-ink-muted)"
    assert by_type["text"]["props"]["lineClamp"] == 2
