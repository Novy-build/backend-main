from __future__ import annotations

import json
from typing import Any


def task_app_blueprint() -> dict[str, Any]:
    return {
        "version": 1,
        "summary": "A two-screen task app with creation and collection-backed browsing.",
        "collections": [
            {
                "key": "tasks",
                "name": "Tasks",
                "fields": [
                    {
                        "key": "title",
                        "label": "Title",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "done",
                        "label": "Done",
                        "type": "boolean",
                        "required": False,
                    },
                ],
            }
        ],
        "screens": [
            {
                "key": "home",
                "name": "Tasks",
                "path": "/",
                "components": [
                    {"key": "heading", "type": "text", "text": "Tasks", "level": "display"},
                    {
                        "key": "task_list",
                        "type": "list",
                        "collectionKey": "tasks",
                        "displayFieldKeys": ["title", "done"],
                    },
                    {"key": "add", "type": "button", "label": "Add task"},
                ],
                "workflows": [
                    {
                        "key": "open_add",
                        "name": "Open add task",
                        "triggerComponentKey": "add",
                        "event": "click",
                        "actions": [{"type": "navigate", "targetScreenKey": "create"}],
                    }
                ],
            },
            {
                "key": "create",
                "name": "Create task",
                "path": "/tasks/new",
                "components": [
                    {"key": "title", "type": "input", "label": "Task title"},
                    {"key": "save", "type": "button", "label": "Save task"},
                ],
                "workflows": [
                    {
                        "key": "save_task",
                        "name": "Save task",
                        "triggerComponentKey": "save",
                        "event": "click",
                        "condition": {
                            "componentKey": "title",
                            "operator": "is-not-empty",
                        },
                        "actions": [
                            {
                                "type": "insert-record",
                                "collectionKey": "tasks",
                                "values": {
                                    "title": {
                                        "source": "component",
                                        "componentKey": "title",
                                    },
                                    "done": {"source": "literal", "value": "false"},
                                },
                            },
                            {"type": "navigate", "targetScreenKey": "home"},
                        ],
                    }
                ],
            },
        ],
    }


def task_app_blueprint_json() -> str:
    return json.dumps(task_app_blueprint())


def reference_analysis(*, image_count: int = 1) -> dict[str, Any]:
    frames = []
    for index in range(image_count):
        frames.append(
            {
                "key": f"frame_{index}",
                "label": f"Reference {index + 1}",
                "sourceImageIndex": index,
                "bounds": {"x": 0, "y": 0, "width": 1000, "height": 1000},
                "inferredViewport": {
                    "width": 390 if index == 0 else 1200,
                    "height": 780 if index == 0 else 800,
                    "viewportClass": "mobile" if index == 0 else "desktop",
                    "confidence": 0.8,
                },
                "screenRole": "primary app screen",
                "theme": "light",
                "deviceChromeRegions": [],
                "annotationRegions": [],
                "contentRegions": [
                    {
                        "role": "content",
                        "bounds": {"x": 0, "y": 0, "width": 1000, "height": 1000},
                        "description": "Primary visible app content",
                        "confidence": 0.8,
                    }
                ],
                "visibleText": [],
                "visibleControls": [],
                "repeatedPatterns": [],
            }
        )
    return {
        "version": 1,
        "referenceSummary": "One or more responsive application references.",
        "boardType": "single-frame" if image_count == 1 else "multi-breakpoint",
        "frames": frames,
        "annotations": [],
        "globalVisualEvidence": {
            "styleKeywords": ["minimal"],
            "dominantColors": ["#FFFFFF", "#111111"],
            "typographyEvidence": ["sans serif"],
            "spacingEvidence": ["comfortable"],
            "iconEvidence": [],
            "sharedPatterns": [],
        },
        "confidence": 0.8,
        "ambiguities": [],
    }


def design_intent(*, frame_keys: list[str] | None = None) -> dict[str, Any]:
    return {
        "version": 1,
        "summary": "A focused responsive task management application.",
        "projectArchetype": "productivity",
        "audience": "People organizing a short personal task list.",
        "primaryGoal": "Review tasks and add a concise new task.",
        "screens": [
            {
                "key": "tasks",
                "name": "Tasks",
                "purpose": "Show the current task list and its primary add action.",
                "routeIntent": "Root task overview",
                "referenceFrameKeys": frame_keys or [],
                "states": ["populated", "empty"],
                "regions": [
                    {
                        "key": "main",
                        "role": "primary task content",
                        "layoutMode": "stack",
                        "bounds": None,
                        "proportions": {"width": 1.0, "height": 1.0},
                        "contentSizing": "viewport",
                        "alignment": {
                            "mainAxis": "start",
                            "crossAxis": "stretch",
                            "text": "start",
                        },
                        "spacing": {"block": 24, "inline": 16, "gap": 16},
                        "children": [],
                        "visualTreatment": {
                            "surface": "plain",
                            "emphasis": "medium",
                            "border": "none",
                            "elevation": "none",
                            "radius": "none",
                        },
                        "interactionIntent": {"kind": "navigate", "outcome": "Open task creation"},
                        "responsiveRules": [],
                    }
                ],
                "primaryAction": "Add a task",
                "scrollIntent": "vertical",
                "alignmentStrategy": "Left-aligned content in a centered readable column.",
                "responsiveRules": [],
            }
        ],
        "dataEntities": [
            {
                "key": "task",
                "name": "Task",
                "purpose": "One item the user intends to complete.",
                "fields": [
                    {"key": "title", "meaning": "Task title", "valueType": "text", "required": True}
                ],
            }
        ],
        "navigation": [],
        "visualSystem": {
            "lightPalette": {
                "background": "#FFFFFF",
                "surface": "#FFFFFF",
                "text": "#111111",
                "mutedText": "#666666",
                "primary": "#111111",
                "accent": "#555555",
                "border": "#D0D0D0",
            },
            "darkPalette": {
                "background": "#111111",
                "surface": "#1A1A1A",
                "text": "#FFFFFF",
                "mutedText": "#AAAAAA",
                "primary": "#FFFFFF",
                "accent": "#CCCCCC",
                "border": "#444444",
            },
            "defaultTheme": "light",
            "bodyTypography": {
                "family": "inter",
                "requestedFamily": None,
                "requiresExactFamily": False,
                "size": 16,
                "lineHeight": 1.5,
                "weight": 400,
                "letterSpacing": 0,
                "alignment": "start",
            },
            "headingTypography": {
                "family": "inter",
                "requestedFamily": None,
                "requiresExactFamily": False,
                "size": 32,
                "lineHeight": 1.2,
                "weight": 700,
                "letterSpacing": -0.02,
                "alignment": "start",
            },
            "typeScale": [12, 16, 24, 32],
            "spacingScale": [4, 8, 16, 24, 32],
            "radiusScale": [0, 8, 16],
            "borderStrategy": "Thin neutral separators and outlined fields.",
            "elevationStrategy": "Flat surfaces without decorative shadows.",
            "iconStyle": "Simple outlined icons.",
            "density": "comfortable",
        },
        "responsiveStrategy": {
            "approach": "mobile-first",
            "preserveAcrossViewports": ["Hierarchy", "primary action"],
            "adaptAcrossViewports": ["Readable content width"],
            "rules": [],
        },
        "assumptions": [],
        "openQuestions": [],
    }
