"""Representative frontend manifest v2 fixtures for export tests."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def blank_manifest() -> dict[str, Any]:
    screen = {
        "id": "screen_home",
        "name": "Home",
        "path": "/",
        "nodes": [],
        "behaviors": [],
        "logicGraphs": [],
    }
    return {
        "manifestVersion": 2,
        "generatedAt": "2026-11-10T12:00:00Z",
        "project": {
            "schemaVersion": 14,
            "id": "project_blank",
            "name": "Blank App",
            "createdAt": "2026-11-10T10:00:00Z",
            "updatedAt": "2026-11-10T11:00:00Z",
            "screens": [deepcopy(screen)],
        },
        "layout": {
            "layoutVersion": 2,
            "screens": [
                {
                    "screenId": "screen_home",
                    "path": "/",
                    "nodes": [],
                }
            ],
        },
        "appData": {
            "database": None,
            "collections": [],
            "recordsIncluded": False,
        },
        "runtime": {
            "requirements": [
                {
                    "capability": "deployment",
                    "configurationOwner": "backend",
                    "requiredBinding": "deployment.provider",
                    "requiredBy": ["project_blank"],
                }
            ],
            "routes": [{"screenId": "screen_home", "path": "/"}],
            "responsiveBreakpoints": {
                "tabletMinWidth": 768,
                "desktopMinWidth": 1024,
            },
        },
        "security": {
            "secretsIncluded": False,
            "rawMediaIncluded": False,
            "biometricTemplatesIncluded": False,
        },
    }


def design_manifest() -> dict[str, Any]:
    manifest = blank_manifest()
    manifest["project"]["schemaVersion"] = 14
    colors = {
        "primary": "#5551f2",
        "accent": "#ec4899",
        "canvas": "#f5f6f8",
        "surface": "#ffffff",
        "surfaceElevated": "#ffffff",
        "text": "#0e1013",
        "textMuted": "#565b66",
        "border": "#e5e6ea",
        "success": "#0ea974",
        "warning": "#d97706",
        "danger": "#dc2626",
    }
    design_system = {
        "colors": colors,
        "darkColors": {**colors, "canvas": "#0b0d11", "surface": "#15181e"},
        "typography": {
            "bodyFontFamily": "Inter, system-ui, sans-serif",
            "headingFontFamily": "Georgia, serif",
        },
        "radii": {"small": 6, "medium": 12, "large": 24, "pill": 999},
        "styles": [
            {
                "id": "style_icon",
                "name": "Navigation icon",
                "componentType": "icon",
                "appearance": {"textColor": "var(--novy-app-primary)"},
            }
        ],
    }
    screen_appearance = {
        "backgroundColor": "var(--novy-app-canvas)",
        "dark": {"backgroundColor": "#0b0d11"},
    }
    nodes = [
        {
            "id": "heading",
            "type": "text",
            "x": 24,
            "y": 24,
            "w": 340,
            "h": 60,
            "appearance": {"textColor": "var(--novy-app-text)"},
            "responsive": {
                "desktop": {
                    "x": 80,
                    "textStyle": {
                        "fontSize": 42,
                        "letterSpacing": -1,
                        "textAlign": "center",
                    },
                }
            },
            "props": {
                "text": "Designed in Novy",
                "level": "display",
                "fontFamily": "var(--novy-app-font-heading)",
                "fontSize": 32,
                "fontWeight": "bold",
                "fontStyle": "italic",
                "lineHeight": 1.1,
            },
        },
        {
            "id": "icon_learning",
            "type": "icon",
            "x": 24,
            "y": 112,
            "w": 48,
            "h": 48,
            "styleId": "style_icon",
            "appearance": {
                "gradient": {
                    "angle": 135,
                    "stops": [
                        {"color": "#5551f2", "position": 0},
                        {"color": "#ec4899", "position": 100},
                    ],
                },
                "boxShadows": [
                    {
                        "x": 0,
                        "y": 0,
                        "blur": 20,
                        "spread": 1,
                        "color": "#5551f266",
                    }
                ],
                "backdropBlur": 8,
                "borderRadius": 12,
                "clipContent": False,
            },
            "props": {"icon": "graduation-cap", "label": "Learning", "strokeWidth": 1.5},
        },
    ]
    manifest["project"]["designSystem"] = deepcopy(design_system)
    manifest["layout"]["designSystem"] = deepcopy(design_system)
    manifest["project"]["screens"][0]["appearance"] = deepcopy(screen_appearance)
    manifest["layout"]["screens"][0]["appearance"] = deepcopy(screen_appearance)
    manifest["project"]["screens"][0]["nodes"] = deepcopy(nodes)
    manifest["layout"]["screens"][0]["nodes"] = deepcopy(nodes)
    return manifest


def chart_manifest() -> dict[str, Any]:
    """Static Chart props plus a Logic-owned collection binding."""
    manifest = blank_manifest()
    project_id = "project_charts"
    manifest["project"]["id"] = project_id
    manifest["project"]["name"] = "Charts"
    manifest["runtime"]["requirements"][0]["requiredBy"] = [project_id]
    nodes = [
        {
            "id": "revenue_chart",
            "type": "chart",
            "x": 20,
            "y": 20,
            "w": 360,
            "h": 260,
            "props": {
                "title": "Revenue",
                "chartType": "bar",
                "dataSource": {
                    "kind": "static",
                    "categories": ["Jan", "Feb", "Mar"],
                    "series": [
                        {
                            "id": "actual",
                            "label": "Actual",
                            "color": "#4f46e5",
                            "values": [12, 19, 8],
                        }
                    ],
                },
                "showLegend": True,
                "showGrid": True,
                "showValues": False,
                "emptyText": "No chart data yet",
                "palette": ["#4f46e5", "#0ea5e9"],
            },
        },
        {
            "id": "sales_chart",
            "type": "chart",
            "x": 20,
            "y": 300,
            "w": 360,
            "h": 260,
            "props": {
                "title": "Sales by month",
                "chartType": "line",
                "dataSource": {
                    "kind": "static",
                    "categories": [],
                    "series": [],
                },
                "showLegend": True,
                "showGrid": True,
                "showValues": True,
                "emptyText": "No sales yet",
                "palette": ["#10b981"],
            },
        },
        {
            "id": "sales_list",
            "type": "listview",
            "x": 20,
            "y": 580,
            "w": 360,
            "h": 260,
            "props": {
                "emptyText": "No sales yet",
                "showDividers": False,
                "scrollDirection": "vertical",
                "crossAxisAlignment": "stretch",
                "gap": 0,
                "padding": {"mode": "all", "top": 0, "right": 0, "bottom": 0, "left": 0},
                "itemSpacing": 8,
                "itemBorderRadius": 6,
                "dataSource": {"kind": "static", "items": []},
            },
            "children": [],
        },
    ]
    manifest["project"]["screens"][0]["nodes"] = deepcopy(nodes)
    manifest["project"]["screens"][0]["behaviors"] = [
        {
            "id": "load_sales_chart_behavior",
            "name": "Load sales chart data",
            "event": "load",
            "graphId": "load_sales_chart_graph",
            "targetNodeId": "sales_chart",
        },
        {
            "id": "load_sales_list_behavior",
            "name": "Load sales list",
            "event": "load",
            "graphId": "load_sales_list_graph",
            "targetNodeId": "sales_list",
        },
    ]
    manifest["project"]["screens"][0]["logicGraphs"] = [
        {
            "id": "load_sales_chart_graph",
            "name": "Load sales chart data",
            "sourceNodeId": "sales_chart",
            "nodes": [
                {
                    "kind": "trigger",
                    "id": "load_sales_chart_trigger",
                    "event": "load",
                    "position": {"x": 80, "y": 160},
                },
                {
                    "kind": "action",
                    "id": "load_sales_chart_action",
                    "position": {"x": 312, "y": 160},
                    "payload": {
                        "type": "load-chart-data",
                        "targetNodeId": "sales_chart",
                        "collectionId": "sales_records",
                        "categoryFieldId": "month",
                        "series": [
                            {
                                "id": "total",
                                "label": "Total",
                                "valueFieldId": "total",
                            }
                        ],
                    },
                },
            ],
            "edges": [
                {
                    "id": "load_sales_chart_edge",
                    "fromNodeId": "load_sales_chart_trigger",
                    "fromPort": "next",
                    "toNodeId": "load_sales_chart_action",
                    "toPort": "in",
                }
            ],
        },
        {
            "id": "load_sales_list_graph",
            "name": "Load sales list",
            "sourceNodeId": "sales_list",
            "nodes": [
                {
                    "kind": "trigger",
                    "id": "load_sales_list_trigger",
                    "event": "load",
                    "position": {"x": 80, "y": 160},
                },
                {
                    "kind": "action",
                    "id": "load_sales_list_action",
                    "position": {"x": 312, "y": 160},
                    "payload": {
                        "type": "load-list-items",
                        "targetNodeId": "sales_list",
                        "collectionId": "sales_records",
                        "fields": [{"id": "month", "label": "Month", "type": "text"}],
                        "sortFieldId": "month",
                        "sortDirection": "asc",
                    },
                },
            ],
            "edges": [
                {
                    "id": "load_sales_list_edge",
                    "fromNodeId": "load_sales_list_trigger",
                    "fromPort": "next",
                    "toNodeId": "load_sales_list_action",
                    "toPort": "in",
                }
            ],
        },
    ]
    manifest["layout"]["screens"][0]["nodes"] = [_layout_node(node) for node in nodes]
    manifest["appData"] = {
        "database": {
            "id": "database_charts",
            "projectId": project_id,
            "name": "Chart data",
            "createdAt": "2026-11-10T10:00:00Z",
            "updatedAt": "2026-11-10T11:00:00Z",
        },
        "collections": [
            {
                "id": "sales_records",
                "projectId": project_id,
                "databaseId": "database_charts",
                "name": "Sales",
                "fields": [
                    {
                        "id": "month",
                        "key": "month",
                        "label": "Month",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "id": "total",
                        "key": "total",
                        "label": "Total",
                        "type": "number",
                        "required": True,
                    },
                ],
                "createdAt": "2026-11-10T10:00:00Z",
                "updatedAt": "2026-11-10T11:00:00Z",
            }
        ],
        "recordsIncluded": False,
    }
    manifest["runtime"]["requirements"].append(
        {
            "capability": "database",
            "configurationOwner": "backend",
            "requiredBinding": "data.repository",
            "requiredBy": ["database_charts"],
        }
    )
    return manifest


def component_manifest() -> dict[str, Any]:
    manifest = blank_manifest()
    manifest["project"]["id"] = "project_components"
    manifest["project"]["name"] = "Component Gallery"
    manifest["runtime"]["requirements"][0]["requiredBy"] = ["project_components"]
    nodes = [
        {
            "id": "title",
            "type": "text",
            "x": 20,
            "y": 20,
            "w": 350,
            "h": 50,
            "responsive": {"tablet": {"x": 40, "w": 688}, "desktop": {"x": 80}},
            "props": {"text": "Component Gallery", "level": "display"},
        },
        {
            "id": "form",
            "type": "column",
            "x": 20,
            "y": 90,
            "w": 350,
            "h": 250,
            "appearance": {
                "backgroundColor": "#ffffff",
                "borderColor": "#e5e6ea",
                "borderStyle": "solid",
                "borderRadius": 8,
                "dark": {"backgroundColor": "#15181e", "borderColor": "#262a33"},
            },
            "props": {
                "mainAxisAlignment": "start",
                "crossAxisAlignment": "stretch",
                "gap": 12,
                "padding": {
                    "mode": "all",
                    "top": 16,
                    "right": 16,
                    "bottom": 16,
                    "left": 16,
                },
            },
            "children": [
                {
                    "id": "email",
                    "type": "input",
                    "x": 0,
                    "y": 0,
                    "w": 318,
                    "h": 64,
                    "props": {
                        "label": "Email",
                        "placeholder": "you@example.com",
                        "inputType": "email",
                        "multiline": False,
                    },
                },
                {
                    "id": "subscribe",
                    "type": "checkbox",
                    "x": 0,
                    "y": 0,
                    "w": 318,
                    "h": 40,
                    "props": {"label": "Send me updates", "checked": True},
                },
                {
                    "id": "submit",
                    "type": "button",
                    "x": 0,
                    "y": 0,
                    "w": 318,
                    "h": 44,
                    "props": {
                        "label": "Continue",
                        "variant": "solid",
                        "icon": "arrow-right",
                        "iconPosition": "right",
                    },
                },
            ],
        },
        {
            "id": "students",
            "type": "listview",
            "x": 20,
            "y": 360,
            "w": 350,
            "h": 300,
            "props": {
                "emptyText": "No students yet",
                "showDividers": True,
                "scrollDirection": "vertical",
                "crossAxisAlignment": "stretch",
                "gap": 0,
                "padding": {
                    "mode": "all",
                    "top": 12,
                    "right": 12,
                    "bottom": 12,
                    "left": 12,
                },
                "itemSpacing": 8,
                "itemBorderRadius": 6,
                "dataSource": {
                    "kind": "static",
                    "fields": [{"id": "studentName", "label": "Name", "type": "text"}],
                    "items": [
                        {"id": "student_1", "values": {"studentName": "Ada Lovelace"}},
                        {"id": "student_2", "values": {"studentName": "Grace Hopper"}},
                    ],
                },
            },
            "children": [
                {
                    "id": "student_name",
                    "type": "text",
                    "x": 12,
                    "y": 12,
                    "w": 300,
                    "h": 28,
                    "bindings": [
                        {
                            "target": "text.content",
                            "value": {"source": "list-item", "fieldId": "studentName"},
                        }
                    ],
                    "props": {
                        "text": "Student",
                        "level": "title",
                        "dataBinding": {"source": "list-item", "fieldId": "studentName"},
                    },
                }
            ],
        },
    ]
    manifest["project"]["screens"][0]["nodes"] = deepcopy(nodes)
    manifest["layout"]["screens"][0]["nodes"] = [_layout_node(node) for node in nodes]
    route_parameter = {
        "name": "studentId",
        "source": {
            "kind": "record-id",
            "collectionId": "student_records",
            "identifierKey": "studentId",
        },
    }
    generated_parameter = {
        "name": "studentId",
        "source": "record-id",
        "collectionId": "student_records",
        "identifierKey": "studentId",
    }
    manifest["project"]["screens"].append(
        {
            "id": "screen_student",
            "name": "Student",
            "path": "/students/:studentId",
            "routeParameters": [route_parameter],
            "nodes": [],
            "behaviors": [],
            "logicGraphs": [],
        }
    )
    manifest["layout"]["screens"].append(
        {
            "screenId": "screen_student",
            "path": "/students/:studentId",
            "routeParameters": [generated_parameter],
            "nodes": [],
        }
    )
    manifest["runtime"]["routes"].append(
        {
            "screenId": "screen_student",
            "path": "/students/:studentId",
            "parameters": [generated_parameter],
        }
    )
    manifest["appData"] = {
        "database": {
            "id": "database_components",
            "projectId": "project_components",
            "name": "Component data",
            "createdAt": "2026-11-10T10:00:00Z",
            "updatedAt": "2026-11-10T11:00:00Z",
        },
        "collections": [
            {
                "id": "student_records",
                "projectId": "project_components",
                "databaseId": "database_components",
                "name": "Students",
                "fields": [
                    {
                        "id": "studentName",
                        "key": "studentName",
                        "label": "Name",
                        "type": "text",
                        "required": True,
                    }
                ],
                "identifier": {
                    "key": "studentId",
                    "type": "string",
                    "generation": "backend",
                },
                "createdAt": "2026-11-10T10:00:00Z",
                "updatedAt": "2026-11-10T11:00:00Z",
            }
        ],
        "recordsIncluded": False,
    }
    manifest["runtime"]["requirements"].append(
        {
            "capability": "database",
            "configurationOwner": "backend",
            "requiredBinding": "data.repository",
            "requiredBy": ["database_components"],
        }
    )
    return manifest


def runtime_manifest() -> dict[str, Any]:
    manifest = blank_manifest()
    project_id = "project_runtime"
    collection_id = "collection_runtime"
    database_id = "database_runtime"
    manifest["project"]["id"] = project_id
    manifest["project"]["name"] = "Runtime Notes"
    nodes = [
        {
            "id": "note_title",
            "type": "input",
            "x": 20,
            "y": 20,
            "w": 300,
            "h": 64,
            "props": {"label": "Title", "placeholder": "New note", "inputType": "text"},
        },
        {
            "id": "save_note",
            "type": "button",
            "x": 20,
            "y": 100,
            "w": 160,
            "h": 44,
            "props": {"label": "Save", "variant": "solid"},
        },
    ]
    screen = manifest["project"]["screens"][0]
    screen["nodes"] = deepcopy(nodes)
    screen["behaviors"] = [
        {
            "id": "behavior_save",
            "name": "Save note",
            "event": "click",
            "graphId": "graph_save",
            "targetNodeId": "save_note",
        }
    ]
    screen["logicGraphs"] = [
        {
            "id": "graph_save",
            "name": "Save note",
            "sourceNodeId": "save_note",
            "nodes": [
                {"kind": "trigger", "id": "trigger_save", "event": "click"},
                {
                    "kind": "action",
                    "id": "action_insert_note",
                    "payload": {
                        "type": "insert-record",
                        "collectionId": collection_id,
                        "values": {},
                    },
                    "inputMappings": {
                        "field_title": {
                            "source": "component",
                            "nodeId": "note_title",
                            "property": "value",
                        }
                    },
                },
            ],
            "edges": [
                {
                    "id": "edge_save",
                    "fromNodeId": "trigger_save",
                    "fromPort": "next",
                    "toNodeId": "action_insert_note",
                    "toPort": "in",
                }
            ],
        }
    ]
    manifest["layout"]["screens"][0]["nodes"] = [_layout_node(node) for node in nodes]
    manifest["appData"] = {
        "database": {
            "id": database_id,
            "projectId": project_id,
            "name": "Runtime data",
            "createdAt": "2026-11-10T10:00:00Z",
            "updatedAt": "2026-11-10T11:00:00Z",
        },
        "collections": [
            {
                "id": collection_id,
                "projectId": project_id,
                "databaseId": database_id,
                "name": "Notes",
                "fields": [
                    {
                        "id": "field_title",
                        "key": "title",
                        "label": "Title",
                        "type": "text",
                        "required": True,
                    }
                ],
                "identifier": {
                    "key": "noteId",
                    "type": "string",
                    "generation": "backend",
                },
                "createdAt": "2026-11-10T10:00:00Z",
                "updatedAt": "2026-11-10T11:00:00Z",
            }
        ],
        "recordsIncluded": False,
    }
    manifest["runtime"]["requirements"] = [
        {
            "capability": "database",
            "configurationOwner": "backend",
            "requiredBinding": "data.repository",
            "requiredBy": ["action_insert_note"],
        },
        {
            "capability": "deployment",
            "configurationOwner": "backend",
            "requiredBinding": "deployment.provider",
            "requiredBy": [project_id],
        },
    ]
    return manifest


def rag_manifest() -> dict[str, Any]:
    """A generated app with a RAG ingestion and chat graph."""
    manifest = blank_manifest()
    project_id = "project_rag"
    manifest["project"]["id"] = project_id
    manifest["project"]["name"] = "Runtime RAG"
    screen = manifest["project"]["screens"][0]
    nodes = [
        {
            "id": "ask_button",
            "type": "button",
            "x": 20,
            "y": 20,
            "w": 160,
            "h": 44,
            "props": {"label": "Ask", "variant": "solid"},
        },
    ]
    screen["nodes"] = deepcopy(nodes)
    screen["behaviors"] = [
        {
            "id": "behavior_ask",
            "name": "Ask",
            "event": "click",
            "graphId": "graph_rag",
            "targetNodeId": "ask_button",
        }
    ]
    screen["logicGraphs"] = [
        {
            "id": "graph_rag",
            "name": "Ask",
            "sourceNodeId": "ask_button",
            "purpose": "chat",
            "nodes": [
                {"kind": "trigger", "id": "trigger_ask", "event": "click"},
                {
                    "kind": "action",
                    "id": "action_load",
                    "payload": {
                        "type": "document-load",
                        "source": "inline",
                        "sourceReference": "",
                        "documentId": "doc_1",
                        "title": "Handbook",
                        "text": "Alpha handbook content",
                        "metadata": {},
                    },
                },
                {
                    "kind": "action",
                    "id": "action_split",
                    "payload": {
                        "type": "text-split",
                        "strategy": "recursive-character",
                        "chunkSize": 700,
                        "chunkOverlap": 100,
                        "separators": ["\n\n", "\n", ". ", " "],
                    },
                },
                {
                    "kind": "action",
                    "id": "action_embedding",
                    "payload": {
                        "type": "embedding-generate",
                        "connectionProfileId": "ollama-embedding",
                        "model": "",
                        "batchSize": 32,
                    },
                },
                {
                    "kind": "action",
                    "id": "action_store",
                    "payload": {
                        "type": "vector-store",
                        "operation": "upsert",
                        "connectionProfileId": "postgres-vector",
                        "indexName": "notes",
                        "namespace": "",
                        "documentInputMode": "document-loader",
                        "conflictMode": "upsert",
                        "documentId": "",
                        "topK": 5,
                        "minimumScore": 0,
                    },
                },
                {
                    "kind": "action",
                    "id": "action_agent",
                    "payload": {
                        "type": "ai-agent",
                        "instructions": "Answer using the attached knowledge tool.",
                        "maxIterations": 2,
                        "returnIntermediateSteps": False,
                    },
                    "inputMappings": {
                        "question": {"source": "literal", "value": ""},
                    },
                },
                {
                    "kind": "action",
                    "id": "action_model",
                    "payload": {
                        "type": "chat-model",
                        "connectionProfileId": "ollama-chat",
                        "model": "",
                        "temperature": 0.2,
                        "maxTokens": 400,
                    },
                },
                {
                    "kind": "action",
                    "id": "action_tool",
                    "payload": {
                        "type": "vector-store",
                        "operation": "retrieve-tool",
                        "connectionProfileId": "postgres-vector",
                        "indexName": "notes",
                        "namespace": "",
                        "documentInputMode": "document-loader",
                        "conflictMode": "upsert",
                        "documentId": "",
                        "topK": 3,
                        "minimumScore": 0,
                    },
                },
                {
                    "kind": "action",
                    "id": "action_tool_embedding",
                    "payload": {
                        "type": "embedding-generate",
                        "connectionProfileId": "ollama-embedding",
                        "model": "",
                        "batchSize": 32,
                    },
                },
            ],
            "edges": [
                {
                    "id": "edge_trigger_store",
                    "fromNodeId": "trigger_ask",
                    "fromPort": "next",
                    "toNodeId": "action_store",
                    "toPort": "in",
                },
                {
                    "id": "edge_loader_resource",
                    "fromNodeId": "action_load",
                    "fromPort": "documents",
                    "toNodeId": "action_store",
                    "toPort": "documents",
                    "kind": "resource",
                },
                {
                    "id": "edge_split_resource",
                    "fromNodeId": "action_split",
                    "fromPort": "text-splitter",
                    "toNodeId": "action_load",
                    "toPort": "text-splitter",
                    "kind": "resource",
                },
                {
                    "id": "edge_embedding_resource",
                    "fromNodeId": "action_embedding",
                    "fromPort": "embeddings",
                    "toNodeId": "action_store",
                    "toPort": "embeddings",
                    "kind": "resource",
                },
                {
                    "id": "edge_model_resource",
                    "fromNodeId": "action_model",
                    "fromPort": "chat-model",
                    "toNodeId": "action_agent",
                    "toPort": "chat-model",
                    "kind": "resource",
                },
                {
                    "id": "edge_tool_resource",
                    "fromNodeId": "action_tool",
                    "fromPort": "tool",
                    "toNodeId": "action_agent",
                    "toPort": "tool",
                    "kind": "resource",
                },
                {
                    "id": "edge_tool_embedding_resource",
                    "fromNodeId": "action_tool_embedding",
                    "fromPort": "embeddings",
                    "toNodeId": "action_tool",
                    "toPort": "embeddings",
                    "kind": "resource",
                },
            ],
        }
    ]
    manifest["layout"]["screens"][0]["nodes"] = [_layout_node(node) for node in nodes]
    manifest["runtime"]["requirements"] = [
        {
            "capability": "rag",
            "configurationOwner": "backend",
            "requiredBinding": "rag.knowledge-index",
            "requiredBy": ["action_store", "action_agent"],
        },
        {
            "capability": "deployment",
            "configurationOwner": "backend",
            "requiredBinding": "deployment.provider",
            "requiredBy": [project_id],
        },
    ]
    return manifest


def runtime_upload_manifest() -> dict[str, Any]:
    manifest = rag_manifest()
    file_node = {
        "id": "runtime_file_input",
        "type": "file-input",
        "x": 20,
        "y": 80,
        "w": 340,
        "h": 104,
        "props": {
            "label": "Choose document",
            "helperText": "Text or PDF",
            "accept": ["text/plain", "application/pdf"],
        },
    }
    chat_node = {
        "id": "runtime_chat",
        "type": "chat",
        "x": 20,
        "y": 210,
        "w": 340,
        "h": 420,
        "props": {
            "title": "Ask your document",
            "placeholder": "Ask a question",
            "sendLabel": "Send",
            "emptyText": "Ask your first question.",
            "showCitations": True,
        },
    }
    manifest["project"]["screens"][0]["nodes"].append(deepcopy(file_node))
    manifest["project"]["screens"][0]["nodes"].append(deepcopy(chat_node))
    manifest["layout"]["screens"][0]["nodes"].append(deepcopy(file_node))
    manifest["layout"]["screens"][0]["nodes"].append(deepcopy(chat_node))
    graph = manifest["project"]["screens"][0]["logicGraphs"][0]
    loader = next(node for node in graph["nodes"] if node["id"] == "action_load")
    loader["payload"].update(
        {
            "source": "file-reference",
            "sourceReference": "",
            "documentId": "",
            "title": "",
            "text": "",
        }
    )
    graph["nodes"].append(
        {
            "kind": "action",
            "id": "action_document_upload",
            "payload": {"type": "document-upload", "mediaReference": ""},
            "inputMappings": {
                "mediaReference": {
                    "source": "component",
                    "nodeId": "runtime_file_input",
                    "property": "value",
                }
            },
        }
    )
    graph["edges"] = [edge for edge in graph["edges"] if edge["id"] != "edge_trigger_store"]
    graph["edges"].extend(
        [
            {
                "id": "edge_trigger_upload",
                "fromNodeId": "trigger_ask",
                "fromPort": "next",
                "toNodeId": "action_document_upload",
                "toPort": "in",
            },
            {
                "id": "edge_upload_store",
                "fromNodeId": "action_document_upload",
                "fromPort": "success",
                "toNodeId": "action_store",
                "toPort": "in",
            },
        ]
    )
    graph["nodes"].append(
        {
            "kind": "action",
            "id": "action_chat_message",
            "payload": {
                "type": "chat-message",
                "targetNodeId": "runtime_chat",
                "role": "assistant",
                "text": "Upload complete.",
            },
        }
    )
    rag_requirement = next(
        item for item in manifest["runtime"]["requirements"] if item["capability"] == "rag"
    )
    rag_requirement["requiredBy"].append("action_document_upload")
    return manifest


def vision_manifest() -> dict[str, Any]:
    manifest = blank_manifest()
    project_id = "project_vision"
    manifest["project"]["id"] = project_id
    manifest["project"]["name"] = "Runtime Vision"
    nodes = [
        {
            "id": "camera_face",
            "type": "camera",
            "x": 20,
            "y": 20,
            "w": 320,
            "h": 240,
            "props": {
                "label": "Face camera",
                "facingMode": "user",
                "captureLabel": "Capture now",
                "captureMode": "guided-face",
            },
        },
        {
            "id": "check_liveness",
            "type": "button",
            "x": 20,
            "y": 280,
            "w": 180,
            "h": 44,
            "props": {"label": "Check", "variant": "solid"},
        },
    ]
    screen = manifest["project"]["screens"][0]
    screen["nodes"] = deepcopy(nodes)
    screen["behaviors"] = [
        {
            "id": "behavior_liveness",
            "name": "Check liveness",
            "event": "click",
            "graphId": "graph_liveness",
            "targetNodeId": "check_liveness",
        },
        {
            "id": "behavior_verify",
            "name": "Verify captured face",
            "event": "change",
            "graphId": "graph_verify",
            "targetNodeId": "camera_face",
        },
    ]
    screen["logicGraphs"] = [
        {
            "id": "graph_liveness",
            "name": "Check liveness",
            "sourceNodeId": "check_liveness",
            "nodes": [
                {"kind": "trigger", "id": "trigger_liveness", "event": "click"},
                {
                    "kind": "action",
                    "id": "action_liveness",
                    "payload": {"type": "cv-liveness", "mediaReference": ""},
                    "inputMappings": {
                        "mediaReference": {
                            "source": "component",
                            "nodeId": "camera_face",
                            "property": "value",
                        }
                    },
                },
                {
                    "kind": "action",
                    "id": "action_enroll",
                    "payload": {
                        "type": "cv-enroll",
                        "mediaReference": "",
                        "userId": "",
                        "consent": False,
                    },
                    "inputMappings": {
                        "mediaReference": {
                            "source": "component",
                            "nodeId": "camera_face",
                            "property": "value",
                        },
                        "consent": {"source": "literal", "value": ""},
                    },
                },
            ],
            "edges": [
                {
                    "id": "edge_liveness",
                    "fromNodeId": "trigger_liveness",
                    "fromPort": "next",
                    "toNodeId": "action_liveness",
                    "toPort": "in",
                }
            ],
        },
        {
            "id": "graph_verify",
            "name": "Verify captured face",
            "sourceNodeId": "camera_face",
            "nodes": [
                {"kind": "trigger", "id": "trigger_verify", "event": "change"},
                {
                    "kind": "action",
                    "id": "action_verify",
                    "payload": {"type": "cv-verify", "mediaReference": ""},
                    "inputMappings": {
                        "mediaReference": {
                            "source": "component",
                            "nodeId": "camera_face",
                            "property": "value",
                        }
                    },
                },
            ],
            "edges": [
                {
                    "id": "edge_verify",
                    "fromNodeId": "trigger_verify",
                    "fromPort": "next",
                    "toNodeId": "action_verify",
                    "toPort": "in",
                }
            ],
        },
    ]
    manifest["layout"]["screens"][0]["nodes"] = [_layout_node(node) for node in nodes]
    manifest["runtime"]["requirements"] = [
        {
            "capability": "computer-vision",
            "configurationOwner": "backend",
            "requiredBinding": "vision.biometrics",
            "requiredBy": ["action_enroll", "action_liveness", "action_verify"],
        },
        {
            "capability": "camera",
            "configurationOwner": "browser",
            "requiredBinding": "browser.camera-permission",
            "requiredBy": ["camera_face"],
        },
        {
            "capability": "deployment",
            "configurationOwner": "backend",
            "requiredBinding": "deployment.provider",
            "requiredBy": [project_id],
        },
    ]
    return manifest


def _layout_node(node: dict[str, Any]) -> dict[str, Any]:
    base = {
        key: deepcopy(value)
        for key, value in node.items()
        if key
        in {
            "id",
            "type",
            "name",
            "isHidden",
            "isLocked",
            "x",
            "y",
            "w",
            "h",
            "appearance",
            "responsive",
            "bindings",
            "props",
        }
    }
    if node["type"] == "listview":
        props = node["props"]
        base["itemFrame"] = {
            "id": f"{node['id']}__item-frame",
            "kind": "container",
            "role": "repeated-item",
            "constraints": {"crossAxis": "fill-listview", "mainAxis": "hug-content"},
            "padding": deepcopy(props["padding"]),
            "itemSpacing": props.get("itemSpacing", 0),
            "itemBorderRadius": props.get("itemBorderRadius", 0),
            "showDividers": props["showDividers"],
            "children": [_layout_node(child) for child in node.get("children", [])],
        }
    elif "children" in node:
        base["children"] = [_layout_node(child) for child in node["children"]]
    return base
