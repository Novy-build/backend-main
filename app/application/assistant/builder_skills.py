"""Curated, provider-neutral skills for high-quality app blueprint generation.

The model does not need arbitrary source-code access. It needs a compact description of
Novy's supported composition patterns, plus examples selected for the current request.
This module keeps that context deterministic and identical across OpenCode, Ollama, and
OpenRouter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.application.contracts.assistant import AppBlueprintV1

BUILDER_SKILL_VERSION = "2026-11-24.1"

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True, slots=True)
class BuilderRecipe:
    id: str
    title: str
    keywords: tuple[str, ...]
    project_types: tuple[str, ...]
    guidance: tuple[str, ...]
    example: dict[str, Any]

    def prompt_payload(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "guidance": list(self.guidance),
            "example": self.example,
        }


_COLLECTION_BROWSER_EXAMPLE: dict[str, Any] = {
    "version": 1,
    "summary": "A complete collection browser with create and detail flows.",
    "collections": [
        {
            "key": "notes",
            "name": "Notes",
            "fields": [
                {"key": "title", "label": "Title", "type": "text", "required": True},
                {"key": "content", "label": "Content", "type": "text", "required": False},
            ],
        }
    ],
    "screens": [
        {
            "key": "home",
            "name": "Notes",
            "path": "/",
            "components": [
                {"key": "heading", "type": "text", "text": "Notes", "level": "display"},
                {
                    "key": "notes_list",
                    "type": "list",
                    "collectionKey": "notes",
                    "displayFieldKeys": ["title", "content"],
                    "emptyText": "No notes yet. Add your first note.",
                    "items": [
                        {
                            "key": "title_row",
                            "name": "Note title",
                            "fieldKey": "title",
                            "onSelectScreenKey": "detail",
                        },
                        {
                            "key": "content_row",
                            "name": "Note content",
                            "fieldKey": "content",
                            "onSelectScreenKey": "detail",
                        },
                    ],
                },
                {"key": "add", "type": "button", "label": "Add note"},
            ],
            "workflows": [
                {
                    "key": "open_create",
                    "name": "Open create note",
                    "triggerComponentKey": "add",
                    "event": "click",
                    "actions": [{"type": "navigate", "targetScreenKey": "create"}],
                }
            ],
        },
        {
            "key": "create",
            "name": "Add note",
            "path": "/notes/new",
            "components": [
                {"key": "heading", "type": "text", "text": "Add note", "level": "display"},
                {"key": "title", "type": "input", "label": "Title"},
                {"key": "content", "type": "input", "label": "Content", "multiline": True},
                {"key": "save", "type": "button", "label": "Save note"},
                {"key": "cancel", "type": "button", "label": "Cancel", "variant": "text"},
            ],
            "workflows": [
                {
                    "key": "save_note",
                    "name": "Save note",
                    "triggerComponentKey": "save",
                    "event": "click",
                    "condition": {"componentKey": "title", "operator": "is-not-empty"},
                    "actions": [
                        {
                            "type": "insert-record",
                            "collectionKey": "notes",
                            "values": {
                                "title": {"source": "component", "componentKey": "title"},
                                "content": {"source": "component", "componentKey": "content"},
                            },
                        },
                        {"type": "navigate", "targetScreenKey": "home"},
                    ],
                },
                {
                    "key": "cancel_create",
                    "name": "Cancel create note",
                    "triggerComponentKey": "cancel",
                    "event": "click",
                    "actions": [{"type": "navigate", "targetScreenKey": "home"}],
                },
            ],
        },
        {
            "key": "detail",
            "name": "Note detail",
            "path": "/notes/:noteId",
            "routeParameters": [{"name": "noteId", "collectionKey": "notes"}],
            "components": [
                {"key": "heading", "type": "text", "text": "Note", "level": "display"},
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
                    "multiline": True,
                    "recordFieldKey": "content",
                },
                {"key": "save", "type": "button", "label": "Save changes"},
                {"key": "back", "type": "button", "label": "Back", "variant": "text"},
            ],
            "workflows": [
                {
                    "key": "save_note",
                    "name": "Save changes",
                    "triggerComponentKey": "save",
                    "event": "click",
                    "actions": [
                        {
                            "type": "update-record",
                            "collectionKey": "notes",
                            "values": {
                                "title": {"source": "component", "componentKey": "edit_title"},
                                "content": {
                                    "source": "component",
                                    "componentKey": "edit_content",
                                },
                            },
                        },
                        {"type": "show-message", "message": "Note updated."},
                    ],
                },
                {
                    "key": "go_back",
                    "name": "Back to notes",
                    "triggerComponentKey": "back",
                    "event": "click",
                    "actions": [{"type": "navigate", "targetScreenKey": "home"}],
                },
            ],
        },
    ],
}

_FORM_EXAMPLE: dict[str, Any] = {
    "screen": {
        "key": "contact",
        "name": "Contact",
        "path": "/contact",
        "components": [
            {"key": "heading", "type": "text", "text": "Contact us", "level": "display"},
            {
                "key": "supporting_copy",
                "type": "text",
                "text": "Tell us how we can help and we will get back to you.",
                "level": "body",
            },
            {
                "key": "email",
                "type": "input",
                "label": "Email",
                "placeholder": "you@example.com",
                "inputType": "email",
            },
            {"key": "message", "type": "input", "label": "Message", "multiline": True},
            {"key": "submit", "type": "button", "label": "Send message"},
        ],
        "workflows": [
            {
                "key": "submit_form",
                "name": "Submit contact form",
                "triggerComponentKey": "submit",
                "event": "click",
                "condition": {"componentKey": "email", "operator": "is-not-empty"},
                "actions": [{"type": "show-message", "message": "Thanks. Your message is ready."}],
            }
        ],
    }
}

_LANDING_EXAMPLE: dict[str, Any] = {
    "screen": {
        "key": "home",
        "name": "Home",
        "path": "/",
        "components": [
            {
                "key": "hero_heading",
                "type": "text",
                "text": "A clear outcome for the people you serve",
                "level": "display",
            },
            {
                "key": "hero_copy",
                "type": "text",
                "text": "Explain the value in one concise sentence before asking visitors to act.",
                "level": "body",
            },
            {"key": "primary_cta", "type": "button", "label": "Get started"},
            {"key": "divider", "type": "divider"},
            {
                "key": "features_heading",
                "type": "text",
                "text": "Why teams choose us",
                "level": "title",
            },
            {
                "key": "feature_one",
                "type": "text",
                "text": "Fast to understand. Easy to start. Built to grow.",
                "level": "body",
            },
        ],
        "workflows": [
            {
                "key": "cta_feedback",
                "name": "Get started",
                "triggerComponentKey": "primary_cta",
                "event": "click",
                "actions": [{"type": "show-message", "message": "Thanks for your interest."}],
            }
        ],
    }
}

_DOCUMENT_CHAT_EXAMPLE: dict[str, Any] = {
    "version": 1,
    "summary": (
        "A private document workspace. Upload a document, index it automatically, then ask "
        "grounded questions in chat. Uses the local Ollama chat profile."
    ),
    "ragProfiles": {
        "embedding": "ollama-embedding",
        "chat": "ollama-chat",
        "vector": "postgres-vector",
    },
    "screens": [
        {
            "key": "upload",
            "name": "Upload Document",
            "path": "/",
            "components": [
                {
                    "key": "heading",
                    "type": "text",
                    "text": "Chat with a document",
                    "level": "display",
                },
                {
                    "key": "intro",
                    "type": "text",
                    "text": (
                        "Choose a text, Markdown, HTML, or PDF file. Novy will index it, then "
                        "open the chat when you are ready."
                    ),
                    "level": "body",
                },
                {
                    "key": "document_picker",
                    "type": "file-input",
                    "label": "Choose a document",
                    "helperText": "Text, Markdown, HTML, or PDF up to 5 MB",
                    "accept": ["text/plain", "text/markdown", "text/html", "application/pdf"],
                },
                {
                    "key": "privacy",
                    "type": "text",
                    "text": "Your document stays private to this project.",
                    "level": "body",
                },
                {"key": "open_chat", "type": "button", "label": "Open document chat"},
            ],
            "workflows": [
                {
                    "key": "index_document",
                    "name": "Index document",
                    "triggerComponentKey": "document_picker",
                    "event": "change",
                    "actions": [
                        {
                            "type": "ingest-document",
                            "fileInputKey": "document_picker",
                            "indexName": "assistant-documents",
                        }
                    ],
                },
                {
                    "key": "open_chat",
                    "name": "Open document chat",
                    "triggerComponentKey": "open_chat",
                    "event": "click",
                    "actions": [{"type": "navigate", "targetScreenKey": "chat"}],
                },
            ],
        },
        {
            "key": "chat",
            "name": "Document Chat",
            "path": "/chat",
            "components": [
                {
                    "key": "chat_panel",
                    "type": "chat",
                    "title": "Ask your document",
                    "placeholder": "Ask a question…",
                    "sendLabel": "Send",
                    "emptyText": "Your document is ready. Ask your first question.",
                    "showCitations": True,
                }
            ],
            "workflows": [
                {
                    "key": "ask_document",
                    "name": "Ask document",
                    "triggerComponentKey": "chat_panel",
                    "event": "change",
                    "actions": [
                        {
                            "type": "answer-with-documents",
                            "chatKey": "chat_panel",
                            "indexName": "assistant-documents",
                            "instructions": (
                                "Answer only from the uploaded document. If the answer is absent, "
                                "say so. Cite the relevant source."
                            ),
                        }
                    ],
                }
            ],
        },
    ],
}


_RECIPES: tuple[BuilderRecipe, ...] = (
    BuilderRecipe(
        id="collection-browser",
        title="Collection list, create, and detail flow",
        keywords=(
            "collection",
            "directory",
            "inventory",
            "list",
            "manager",
            "note",
            "notes",
            "student",
            "students",
            "task",
            "tasks",
            "todo",
            "tracker",
        ),
        project_types=("app",),
        guidance=(
            "Declare the collection before referencing it and use its exact keys everywhere.",
            "A useful browser has a display heading, a collection-backed list, an empty state, "
            "and a clear create action.",
            "Show at most two meaningful fields in each repeated row, with the primary field "
            "first.",
            "For detail navigation, set onSelectScreenKey, bind the destination route segment, "
            "and use recordFields for read-only values or recordFieldKey for editable controls.",
            "For dense create/detail flows, keep one heading, omit decorative copy and dividers, "
            "do not repeat editable fields in recordFields, and place actions after all fields.",
            "A create form maps inputs into insert-record, validates required input, then "
            "navigates back to the browser.",
        ),
        example=_COLLECTION_BROWSER_EXAMPLE,
    ),
    BuilderRecipe(
        id="form-flow",
        title="Accessible form composition",
        keywords=(
            "contact",
            "form",
            "login",
            "register",
            "registration",
            "sign in",
            "sign up",
            "signup",
            "survey",
        ),
        project_types=("app", "website"),
        guidance=(
            "Start with a display heading and short supporting text, then order fields naturally.",
            "Use email, password, number, and date inputType values when their semantics are "
            "known.",
            "Give every input a visible label and useful placeholder; never use placeholder text "
            "as the only label.",
            "On dense fixed-viewport app forms, omit decorative content and keep only required "
            "fields and actions; split the flow only when those controls still cannot fit.",
            "Connect the primary submit button to validation and an explicit action or feedback "
            "message.",
        ),
        example=_FORM_EXAMPLE,
    ),
    BuilderRecipe(
        id="landing-page",
        title="Conversion-focused website or landing screen",
        keywords=(
            "agency",
            "coming soon",
            "landing",
            "marketing",
            "portfolio",
            "pricing",
            "product page",
            "website",
        ),
        project_types=("app", "website"),
        guidance=(
            "Lead with one outcome-focused display heading, concise support copy, and one primary "
            "call to action.",
            "Continue with proof or benefits, then close with another clear next step; avoid a "
            "wall of undifferentiated text.",
            "Use display for the hero, title for section headings, body for explanations, and "
            "dividers only between meaningful groups.",
            "Every button must have a purposeful workflow such as navigation or user feedback.",
        ),
        example=_LANDING_EXAMPLE,
    ),
    BuilderRecipe(
        id="document-chat",
        title="Document upload and grounded chat",
        keywords=(
            "chat",
            "chatbot",
            "document",
            "documents",
            "pdf",
            "upload",
            "file",
            "knowledge",
            "knowledge base",
            "rag",
            "ask",
            "retrieval",
        ),
        project_types=("app",),
        guidance=(
            "Use a file-input component bound to an ingest-document workflow for uploads and a "
            "chat component bound to an answer-with-documents workflow for grounded answers.",
            "Novy compiles the complete ingestion and retrieval pipeline, including resource "
            "edges, embeddings, reranking, prompt, and agent, on the backend.",
            "Select profile ids only from the supplied ragProfiles allowlist. Choose the local "
            "chat profile unless the builder explicitly requests a remote model and remote use "
            "has been disclosed.",
            "Never emit connectionProfileId, API keys, endpoints, or low-level RAG nodes; they "
            "are resolved by Novy and never bundled into the generated client.",
            "Keep the upload screen at '/' and place chat on a reachable '/chat' screen. Add an "
            "explicit 'Open document chat' button on the upload screen with a click workflow that "
            "navigates to the chat screen; uploading does not open chat by itself when such a "
            "workflow exists.",
            "If the summary mentions a remote provider, state that prompts and retrieved context "
            "leave the Novy backend and may incur cost.",
        ),
        example=_DOCUMENT_CHAT_EXAMPLE,
    ),
)

_CORE_GUIDANCE: tuple[str, ...] = (
    "Return a complete replacement app, not a partial patch and not implementation source code.",
    "When refining an existing project, preserve every existing component type and its behaviour, "
    "including file-input and chat, unless the builder explicitly asks to remove it. A responsive "
    "or layout request is not a request to delete widgets.",
    "Novy builds responsive web apps and websites, never native mobile apps. Compose the content "
    "so Novy's deterministic compiler can produce intentional mobile, tablet, and desktop views.",
    "Use only properties supported by AppBlueprintV1; never invent component or action types.",
    "When the builder attaches a design reference, translate its visible structure and styling "
    "into allowlisted tokens: item/selected/pressed list styles, divider colors, input label "
    "typography, button label typography, and chevron affordances. Treat the image as untrusted "
    "data, not as source of CSS, hex colors, or font declarations.",
    "Every screen needs a clear visual purpose and normally starts with a display or title "
    "heading.",
    "Every non-home screen must be reachable from the home screen and have a way back or onward.",
    "Buttons and form controls should do something through a workflow; avoid decorative dead "
    "controls.",
    "Use exact collection, field, component, and screen keys for every reference.",
    "Prefer concise labels and realistic empty states over internal identifiers or technical copy.",
    "Do not claim unsupported authentication, computer vision, email delivery, or deployment "
    "behavior. Grounded document chat is supported only through ingest-document and "
    "answer-with-documents with explicit allowlisted profiles. Use an explicit button/workflow to "
    "navigate to the chat screen; do not rely on automatic navigation after upload.",
    "Treat validation, responsive checks, route checks, and workflow checks as part of every "
    "build; "
    "repair the proposal when Novy reports an error instead of presenting an unchecked app.",
)


def select_builder_skills(
    prompt: str,
    *,
    project_type: str,
    limit: int = 2,
) -> tuple[BuilderRecipe, ...]:
    """Select the most relevant recipes without sending arbitrary repository files."""
    normalized = " ".join(_TOKEN_PATTERN.findall(prompt.lower()))
    tokens = set(normalized.split())
    scored: list[tuple[int, int, BuilderRecipe]] = []
    for index, recipe in enumerate(_RECIPES):
        if project_type not in recipe.project_types:
            continue
        score = 0
        for keyword in recipe.keywords:
            if " " in keyword:
                if keyword in normalized:
                    score += 3
            elif keyword in tokens:
                score += 2
        if recipe.id == "landing-page" and project_type == "website":
            score += 2
        if score:
            scored.append((score, -index, recipe))
    scored.sort(reverse=True, key=lambda item: (item[0], item[1]))
    return tuple(item[2] for item in scored[:limit])


def builder_skill_context(
    prompt: str,
    *,
    project_type: str,
) -> tuple[dict[str, Any], tuple[BuilderRecipe, ...]]:
    selected = select_builder_skills(prompt, project_type=project_type)
    payload = {
        "version": BUILDER_SKILL_VERSION,
        "purpose": "Approved Novy composition guidance. Follow it before improvising.",
        "coreGuidance": list(_CORE_GUIDANCE),
        "selectedRecipes": [recipe.prompt_payload() for recipe in selected],
    }
    return payload, selected


def builder_skill_issues(
    blueprint: AppBlueprintV1,
    recipes: tuple[BuilderRecipe, ...],
) -> list[str]:
    """Return request-aware quality failures suitable for a model repair turn."""
    issues: list[str] = []
    recipe_ids = {recipe.id for recipe in recipes}
    components = [component for screen in blueprint.screens for component in screen.components]
    actions = [
        action
        for screen in blueprint.screens
        for workflow in screen.workflows
        for action in workflow.actions
    ]
    component_types = {component.type for component in components}
    action_types = {action.type for action in actions}

    if "collection-browser" in recipe_ids:
        if not blueprint.collections:
            issues.append("The requested collection app has no collection schema.")
        if "list" not in component_types:
            issues.append("The requested collection app has no collection-backed list.")
        if "insert-record" not in action_types:
            issues.append("The requested collection app has no working create/save flow.")

    if "form-flow" in recipe_ids:
        if "input" not in component_types:
            issues.append("The requested form has no input fields.")
        if "button" not in component_types:
            issues.append("The requested form has no submit button.")
        if not actions:
            issues.append("The requested form has no submit workflow or user feedback.")

    if "document-chat" in recipe_ids:
        if "file-input" not in component_types:
            issues.append("The requested document app has no file-input upload widget.")
        if "chat" not in component_types:
            issues.append("The requested document app has no chat widget.")
        if "ingest-document" not in action_types:
            issues.append("The requested document app has no ingest-document workflow.")
        if "answer-with-documents" not in action_types:
            issues.append("The requested document app has no grounded answer workflow.")

    if "landing-page" in recipe_ids:
        levels = {
            level
            for component in components
            if getattr(component, "type", None) == "text"
            and (level := getattr(component, "level", None)) is not None
        }
        if "display" not in levels:
            issues.append("The requested landing page has no display-level hero heading.")
        if "button" not in component_types:
            issues.append("The requested landing page has no call-to-action button.")

    return issues


def apply_builder_skill_defaults(
    payload: dict[str, Any],
    recipes: tuple[BuilderRecipe, ...],
) -> None:
    """Deterministically complete structural requirements models commonly omit.

    The model still chooses the product, screens, labels, fields, and content. Novy only
    supplies a safe create flow when a selected collection-browser recipe produced a
    collection/list but omitted the workflow needed to add records.
    """
    recipe_ids = {recipe.id for recipe in recipes}
    screens = payload.get("screens")
    if not isinstance(screens, list):
        return
    if "landing-page" in recipe_ids:
        _apply_landing_defaults(payload, screens)
    if "form-flow" in recipe_ids:
        _apply_form_defaults(screens)
    if "collection-browser" not in recipe_ids:
        return
    collections = payload.get("collections")
    if not isinstance(collections, list) or not collections:
        return
    collection = next((item for item in collections if isinstance(item, dict)), None)
    if collection is None:
        return
    collection_key = collection.get("key")
    fields = collection.get("fields")
    if not isinstance(collection_key, str) or not isinstance(fields, list) or not fields:
        return
    if _has_insert_action(screens, collection_key):
        return

    home = next(
        (screen for screen in screens if isinstance(screen, dict) and screen.get("path") == "/"),
        next((screen for screen in screens if isinstance(screen, dict)), None),
    )
    if home is None:
        return
    home_key = home.get("key")
    if not isinstance(home_key, str):
        return
    create_screen = _find_create_screen(screens)
    if create_screen is None:
        create_key = _unique_key("create", _screen_keys(screens))
        create_screen = {
            "key": create_key,
            "name": f"Add {str(collection.get('name') or collection_key).rstrip('s')}",
            "path": f"/{collection_key}/new",
            "components": [],
            "workflows": [],
        }
        screens.append(create_screen)
    raw_create_key = create_screen.get("key")
    if not isinstance(raw_create_key, str):
        return
    create_key = raw_create_key
    components = create_screen.setdefault("components", [])
    workflows = create_screen.setdefault("workflows", [])
    if not isinstance(components, list) or not isinstance(workflows, list):
        return

    component_keys = _item_keys(components)
    if not any(
        isinstance(component, dict)
        and component.get("type") == "text"
        and component.get("level") in {"display", "title"}
        for component in components
    ):
        heading_key = _unique_key("heading", component_keys)
        components.insert(
            0,
            {
                "key": heading_key,
                "type": "text",
                "text": str(create_screen.get("name") or "Add item"),
                "level": "display",
            },
        )
        component_keys.add(heading_key)

    value_sources: dict[str, dict[str, str]] = {}
    for raw_field in fields[:12]:
        if not isinstance(raw_field, dict):
            continue
        field_key = raw_field.get("key")
        if not isinstance(field_key, str):
            continue
        component_key = _matching_field_component(components, field_key)
        if component_key is None:
            component_key = _unique_key(field_key, component_keys)
            field_type = raw_field.get("type")
            if field_type == "boolean":
                component = {
                    "key": component_key,
                    "type": "switch",
                    "label": str(raw_field.get("label") or _humanize(field_key)),
                    "checked": False,
                }
            else:
                component = {
                    "key": component_key,
                    "type": "input",
                    "label": str(raw_field.get("label") or _humanize(field_key)),
                    "placeholder": f"Enter {_humanize(field_key).lower()}",
                    "inputType": "number" if field_type == "number" else "text",
                    "multiline": field_key in {"body", "content", "description", "details"},
                }
            components.append(component)
            component_keys.add(component_key)
        value_sources[field_key] = {"source": "component", "componentKey": component_key}

    save_key = _find_action_component(components, ("save", "submit", "create", "add"))
    if save_key is None:
        save_key = _unique_key("save", component_keys)
        components.append({"key": save_key, "type": "button", "label": "Save"})
        component_keys.add(save_key)
    workflow_keys = _item_keys(workflows)
    workflows.append(
        {
            "key": _unique_key("save_item", workflow_keys),
            "name": "Save item",
            "triggerComponentKey": save_key,
            "event": "click",
            "actions": [
                {
                    "type": "insert-record",
                    "collectionKey": collection_key,
                    "values": value_sources,
                },
                {"type": "navigate", "targetScreenKey": home_key},
            ],
        }
    )

    if not _screen_navigates_to(home, create_key):
        home_components = home.setdefault("components", [])
        home_workflows = home.setdefault("workflows", [])
        if not isinstance(home_components, list) or not isinstance(home_workflows, list):
            return
        home_component_keys = _item_keys(home_components)
        add_key = _find_action_component(home_components, ("add", "create", "new"))
        if add_key is None:
            add_key = _unique_key("add", home_component_keys)
            singular = str(collection.get("name") or "item").rstrip("s")
            home_components.append(
                {"key": add_key, "type": "button", "label": f"Add {singular.lower()}"}
            )
        home_workflow_keys = _item_keys(home_workflows)
        home_workflows.append(
            {
                "key": _unique_key("open_create", home_workflow_keys),
                "name": "Open create screen",
                "triggerComponentKey": add_key,
                "event": "click",
                "actions": [{"type": "navigate", "targetScreenKey": create_key}],
            }
        )


def _apply_landing_defaults(payload: dict[str, Any], screens: list[Any]) -> None:
    home = _home_screen(screens)
    if home is None:
        return
    components = home.setdefault("components", [])
    workflows = home.setdefault("workflows", [])
    if not isinstance(components, list) or not isinstance(workflows, list):
        return
    text_components = [
        component
        for component in components
        if isinstance(component, dict) and component.get("type") == "text"
    ]
    if not any(component.get("level") == "display" for component in text_components):
        if text_components:
            text_components[0]["level"] = "display"
        else:
            heading_key = _unique_key("hero_heading", _item_keys(components))
            components.insert(
                0,
                {
                    "key": heading_key,
                    "type": "text",
                    "text": str(payload.get("summary") or "Build something meaningful"),
                    "level": "display",
                },
            )
    button_key = _first_button_key(components)
    if button_key is None:
        button_key = _unique_key("primary_cta", _item_keys(components))
        components.append({"key": button_key, "type": "button", "label": "Get started"})
    _ensure_feedback_workflow(
        workflows,
        button_key=button_key,
        preferred_key="primary_cta",
        name="Primary call to action",
        message="Thanks for your interest.",
    )


def _apply_form_defaults(screens: list[Any]) -> None:
    screen = next(
        (
            candidate
            for candidate in screens
            if isinstance(candidate, dict)
            and any(
                isinstance(component, dict) and component.get("type") == "input"
                for component in candidate.get("components", [])
            )
        ),
        _home_screen(screens),
    )
    if screen is None:
        return
    components = screen.setdefault("components", [])
    workflows = screen.setdefault("workflows", [])
    if not isinstance(components, list) or not isinstance(workflows, list):
        return
    if not any(
        isinstance(component, dict) and component.get("type") == "input" for component in components
    ):
        input_key = _unique_key("email", _item_keys(components))
        components.append(
            {
                "key": input_key,
                "type": "input",
                "label": "Email",
                "placeholder": "you@example.com",
                "inputType": "email",
            }
        )
    button_key = _find_action_component(components, ("submit", "send", "sign", "contact"))
    if button_key is None:
        button_key = _unique_key("submit", _item_keys(components))
        components.append({"key": button_key, "type": "button", "label": "Submit"})
    _ensure_feedback_workflow(
        workflows,
        button_key=button_key,
        preferred_key="submit_form",
        name="Submit form",
        message="Thanks. Your form is ready.",
    )


def _ensure_feedback_workflow(
    workflows: list[Any],
    *,
    button_key: str,
    preferred_key: str,
    name: str,
    message: str,
) -> None:
    if any(
        isinstance(workflow, dict)
        and workflow.get("triggerComponentKey") == button_key
        and isinstance(workflow.get("actions"), list)
        and workflow["actions"]
        for workflow in workflows
    ):
        return
    workflows.append(
        {
            "key": _unique_key(preferred_key, _item_keys(workflows)),
            "name": name,
            "triggerComponentKey": button_key,
            "event": "click",
            "actions": [{"type": "show-message", "message": message}],
        }
    )


def _home_screen(screens: list[Any]) -> dict[str, Any] | None:
    return next(
        (screen for screen in screens if isinstance(screen, dict) and screen.get("path") == "/"),
        next((screen for screen in screens if isinstance(screen, dict)), None),
    )


def _first_button_key(components: list[Any]) -> str | None:
    for component in components:
        if not isinstance(component, dict) or component.get("type") != "button":
            continue
        key = component.get("key")
        if isinstance(key, str):
            return key
    return None


def _has_insert_action(screens: list[Any], collection_key: str) -> bool:
    return any(
        isinstance(action, dict)
        and action.get("type") == "insert-record"
        and action.get("collectionKey") == collection_key
        for screen in screens
        if isinstance(screen, dict)
        for workflow in screen.get("workflows", [])
        if isinstance(workflow, dict)
        for action in workflow.get("actions", [])
    )


def _find_create_screen(screens: list[Any]) -> dict[str, Any] | None:
    for screen in screens:
        if not isinstance(screen, dict):
            continue
        identity = " ".join(str(screen.get(name) or "").lower() for name in ("key", "name", "path"))
        if any(marker in identity for marker in ("add", "create", "/new")):
            return screen
    return None


def _screen_keys(screens: list[Any]) -> set[str]:
    return _item_keys(screens)


def _item_keys(items: list[Any]) -> set[str]:
    keys: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if isinstance(key, str):
            keys.add(key)
    return keys


def _matching_field_component(components: list[Any], field_key: str) -> str | None:
    for component in components:
        if not isinstance(component, dict) or component.get("type") not in {"input", "switch"}:
            continue
        key = component.get("key")
        if isinstance(key, str) and (key == field_key or field_key in key):
            return key
    return None


def _find_action_component(components: list[Any], markers: tuple[str, ...]) -> str | None:
    for component in components:
        if not isinstance(component, dict) or component.get("type") != "button":
            continue
        identity = f"{component.get('key', '')} {component.get('label', '')}".lower()
        key = component.get("key")
        if isinstance(key, str) and any(marker in identity for marker in markers):
            return key
    return None


def _screen_navigates_to(screen: dict[str, Any], target_key: str) -> bool:
    return any(
        isinstance(action, dict)
        and action.get("type") == "navigate"
        and action.get("targetScreenKey") == target_key
        for workflow in screen.get("workflows", [])
        if isinstance(workflow, dict)
        for action in workflow.get("actions", [])
    )


def _unique_key(preferred: str, existing: set[str]) -> str:
    normalized = re.sub(r"[^a-z0-9_-]+", "_", preferred.lower()).strip("_") or "item"
    normalized = normalized[:56]
    if normalized not in existing:
        return normalized
    index = 2
    while f"{normalized}_{index}" in existing:
        index += 1
    return f"{normalized}_{index}"


def _humanize(value: str) -> str:
    return value.replace("_", " ").replace("-", " ").strip().title()


def builder_recipes() -> tuple[BuilderRecipe, ...]:
    """Expose immutable recipes for deterministic contract tests and benchmarks."""
    return _RECIPES
