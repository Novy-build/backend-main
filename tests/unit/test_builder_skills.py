from __future__ import annotations

from app.application.assistant.builder_skills import (
    BUILDER_SKILL_VERSION,
    apply_builder_skill_defaults,
    builder_skill_context,
    builder_skill_issues,
    select_builder_skills,
)
from app.application.assistant.normalization import (
    blueprint_semantic_issues,
    normalize_blueprint_payload,
)
from app.application.contracts.assistant import AppBlueprintV1

from tests.assistant_fixtures import task_app_blueprint


def test_collection_request_selects_collection_recipe() -> None:
    selected = select_builder_skills(
        "Build a notes app where I can add notes and open their details",
        project_type="app",
    )

    assert [recipe.id for recipe in selected] == ["collection-browser"]


def test_website_request_selects_landing_recipe() -> None:
    selected = select_builder_skills(
        "Create an agency website with a contact form",
        project_type="website",
    )

    assert [recipe.id for recipe in selected] == ["landing-page", "form-flow"]


def test_skill_context_is_bounded_curated_model_context() -> None:
    context, selected = builder_skill_context(
        "Build a task manager",
        project_type="app",
    )

    assert context["version"] == BUILDER_SKILL_VERSION
    assert len(context["selectedRecipes"]) == 1
    assert selected[0].id == "collection-browser"
    serialized = str(context)
    assert "app/application" not in serialized
    assert "password=" not in serialized
    assert "responsive web apps" in serialized
    assert "dense create/detail flows" in serialized


def test_collection_recipe_quality_gate_accepts_complete_task_blueprint() -> None:
    blueprint = AppBlueprintV1.model_validate(task_app_blueprint())
    selected = select_builder_skills("Build a task manager", project_type="app")

    assert builder_skill_issues(blueprint, selected) == []


def test_collection_recipe_quality_gate_rejects_decorative_only_output() -> None:
    blueprint = AppBlueprintV1.model_validate(
        {
            "version": 1,
            "summary": "A decorative notes heading.",
            "screens": [
                {
                    "key": "home",
                    "name": "Home",
                    "path": "/",
                    "components": [
                        {"key": "heading", "type": "text", "text": "Notes", "level": "display"}
                    ],
                    "workflows": [],
                }
            ],
            "collections": [],
        }
    )
    selected = select_builder_skills("Build a notes app", project_type="app")

    issues = builder_skill_issues(blueprint, selected)

    assert "The requested collection app has no collection schema." in issues
    assert "The requested collection app has no collection-backed list." in issues
    assert "The requested collection app has no working create/save flow." in issues


def test_collection_recipe_completes_a_missing_create_workflow() -> None:
    payload = {
        "version": 1,
        "summary": "A notes app with an incomplete create screen.",
        "collections": [
            {
                "key": "notes",
                "name": "Notes",
                "fields": [
                    {"key": "title", "label": "Title", "type": "text", "required": True},
                    {"key": "content", "label": "Content", "type": "text"},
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
                    },
                ],
                "workflows": [],
            },
            {
                "key": "create",
                "name": "Add note",
                "path": "/notes/new",
                "components": [{"key": "title", "type": "input", "label": "Title"}],
                "workflows": [],
            },
        ],
    }
    selected = select_builder_skills("Build a notes app", project_type="app")
    normalize_blueprint_payload(payload, collection_fields={"notes": ["title", "content"]})

    apply_builder_skill_defaults(payload, selected)
    normalize_blueprint_payload(payload, collection_fields={"notes": ["title", "content"]})
    blueprint = AppBlueprintV1.model_validate(payload)

    assert builder_skill_issues(blueprint, selected) == []
    assert blueprint_semantic_issues(blueprint) == []
    home = blueprint.screens[0]
    create = blueprint.screens[1]
    assert any(action.type == "navigate" for flow in home.workflows for action in flow.actions)
    assert any(
        action.type == "insert-record" for flow in create.workflows for action in flow.actions
    )


def test_website_skills_complete_hero_hierarchy_and_form_feedback() -> None:
    payload = {
        "version": 1,
        "summary": "An agency site.",
        "collections": [],
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [
                    {"key": "hero", "type": "text", "text": "We build useful products"},
                    {"key": "email", "type": "input", "label": "Email"},
                    {"key": "contact", "type": "button", "label": "Contact us"},
                ],
                "workflows": [],
            }
        ],
    }
    selected = select_builder_skills(
        "Create an agency website with a contact form",
        project_type="website",
    )
    normalize_blueprint_payload(payload)

    apply_builder_skill_defaults(payload, selected)
    normalize_blueprint_payload(payload)
    blueprint = AppBlueprintV1.model_validate(payload)

    assert builder_skill_issues(blueprint, selected) == []
    assert blueprint_semantic_issues(blueprint) == []
    assert getattr(blueprint.screens[0].components[0], "level", None) == "display"
    assert any(
        action.type == "show-message"
        for workflow in blueprint.screens[0].workflows
        for action in workflow.actions
    )
