"""ProjectDTO and template fixtures shared by persistence tests."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def blank_project(
    *,
    project_id: str = "project_blank",
    name: str = "Blank App",
    schema_version: int = 13,
) -> dict[str, Any]:
    return {
        "schemaVersion": schema_version,
        "id": project_id,
        "name": name,
        "createdAt": "2026-11-10T10:00:00Z",
        "updatedAt": "2026-11-10T11:00:00Z",
        "screens": [
            {
                "id": "screen_home",
                "name": "Home",
                "path": "/",
                "nodes": [],
                "behaviors": [],
                "logicGraphs": [],
            }
        ],
    }


def legacy_project(*, project_id: str = "project_legacy") -> dict[str, Any]:
    project = blank_project(project_id=project_id, schema_version=6)
    project["screens"][0]["nodes"] = [
        {
            "id": "legacy_node",
            "type": "unknown-legacy-widget",
            "x": 0,
            "y": 0,
            "w": 10,
            "h": 10,
            "props": {"saved": True},
        }
    ]
    return project


def notes_template() -> dict[str, Any]:
    return {
        "id": "template_notes",
        "name": "Notes",
        "description": "Capture notes and browse them.",
        "screens": [
            {
                "id": "template_screen_notes",
                "name": "Notes",
                "path": "/",
                "nodes": [
                    {
                        "id": "notes_list",
                        "type": "listview",
                        "x": 0,
                        "y": 0,
                        "w": 320,
                        "h": 480,
                        "props": {
                            "emptyText": "No notes yet",
                            "showDividers": False,
                            "scrollDirection": "vertical",
                            "crossAxisAlignment": "stretch",
                            "gap": 0,
                            "padding": {
                                "mode": "all",
                                "top": 0,
                                "right": 0,
                                "bottom": 0,
                                "left": 0,
                            },
                            "dataSource": {
                                "kind": "collection",
                                "collectionId": "template_notes_collection",
                                "displayFieldIds": ["field_title"],
                            },
                        },
                        "children": [],
                    }
                ],
                "behaviors": [],
                "logicGraphs": [],
            }
        ],
        "data": {
            "databaseName": "Notes data",
            "collections": [
                {
                    "referenceId": "template_notes_collection",
                    "name": "Notes",
                    "fields": [
                        {
                            "id": "field_title",
                            "key": "title",
                            "label": "Title",
                            "type": "text",
                            "required": True,
                        },
                        {
                            "id": "field_done",
                            "key": "done",
                            "label": "Done",
                            "type": "boolean",
                            "required": False,
                        },
                    ],
                    "identifier": {
                        "key": "noteId",
                        "type": "string",
                        "generation": "backend",
                    },
                    "records": [
                        {"field_title": "First note", "field_done": False},
                    ],
                }
            ],
        },
    }


def imported_app_data(project_id: str) -> dict[str, Any]:
    return {
        "databases": [
            {
                "id": "database_local",
                "projectId": project_id,
                "name": "Local data",
                "createdAt": "2026-11-10T10:00:00Z",
                "updatedAt": "2026-11-10T10:00:00Z",
            }
        ],
        "collections": [
            {
                "id": "collection_local",
                "projectId": project_id,
                "databaseId": "database_local",
                "name": "Local notes",
                "fields": [
                    {
                        "id": "field_local_title",
                        "key": "title",
                        "label": "Title",
                        "type": "text",
                        "required": True,
                    }
                ],
                "identifier": {
                    "key": "localNoteId",
                    "type": "string",
                    "generation": "backend",
                },
                "createdAt": "2026-11-10T10:00:00Z",
                "updatedAt": "2026-11-10T10:00:00Z",
            }
        ],
        "records": [
            {
                "id": "record_local",
                "projectId": project_id,
                "collectionId": "collection_local",
                "values": {"field_local_title": "Imported note"},
                "createdAt": "2026-11-10T10:00:00Z",
                "updatedAt": "2026-11-10T10:00:00Z",
            }
        ],
    }


def clone(value: dict[str, Any]) -> dict[str, Any]:
    return deepcopy(value)
