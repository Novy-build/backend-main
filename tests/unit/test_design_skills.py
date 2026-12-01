from __future__ import annotations

import pytest
from app.application.assistant.design_skills import (
    DESIGN_SKILL_SOURCES,
    DESIGN_SKILL_VERSION,
    apply_design_skill_defaults,
    design_skill_context,
    design_skill_issues,
    select_design_skills,
)
from app.application.contracts.assistant import AppBlueprintV1


def test_marketing_request_selects_foundation_and_conversion_guidance() -> None:
    selected = select_design_skills(
        "Build a responsive agency landing website",
        project_type="website",
    )

    assert selected[0].id == "interface-foundation"
    assert "conversion-journey" in {recipe.id for recipe in selected}


def test_design_context_is_bounded_and_accounts_for_every_source_skill() -> None:
    context, selected = design_skill_context(
        "Build a creative photography portfolio",
        project_type="website",
    )

    assert context["version"] == DESIGN_SKILL_VERSION
    assert tuple(context["availableSourceSkills"]) == DESIGN_SKILL_SOURCES
    assert 1 <= len(selected) <= 3
    serialized = str(context)
    assert "C:\\" not in serialized
    assert "password=" not in serialized
    assert len(serialized) < 9_000


def test_design_defaults_add_hierarchy_action_priority_and_safe_preset() -> None:
    payload = {
        "version": 1,
        "summary": "A contact screen.",
        "collections": [],
        "screens": [
            {
                "key": "home",
                "name": "Contact",
                "path": "/",
                "components": [
                    {"key": "send", "type": "button", "label": "Send"},
                    {"key": "cancel", "type": "button", "label": "Cancel"},
                ],
                "workflows": [
                    {
                        "key": "send_form",
                        "name": "Send",
                        "triggerComponentKey": "send",
                        "event": "click",
                        "actions": [{"type": "show-message", "message": "Sent"}],
                    },
                    {
                        "key": "cancel_form",
                        "name": "Cancel",
                        "triggerComponentKey": "cancel",
                        "event": "click",
                        "actions": [{"type": "show-message", "message": "Cancelled"}],
                    },
                ],
            }
        ],
    }
    selected = select_design_skills("Build a contact form", project_type="app")

    apply_design_skill_defaults(payload, selected)
    blueprint = AppBlueprintV1.model_validate(payload)

    screen = blueprint.screens[0]
    assert screen.components[0].type == "text"
    assert getattr(screen.components[0], "level", None) == "display"
    buttons = [component for component in screen.components if component.type == "button"]
    assert [button.variant for button in buttons] == ["solid", "outline"]
    assert blueprint.design.palette in {
        "indigo",
        "ocean",
        "emerald",
        "amber",
        "rose",
        "violet",
        "slate",
        "monochrome",
    }
    assert design_skill_issues(blueprint, selected) == []


def test_design_quality_gate_rejects_placeholder_copy_and_competing_actions() -> None:
    blueprint = AppBlueprintV1.model_validate(
        {
            "version": 1,
            "summary": "An unfinished screen.",
            "collections": [],
            "screens": [
                {
                    "key": "home",
                    "name": "Home",
                    "path": "/",
                    "components": [
                        {
                            "key": "heading",
                            "type": "text",
                            "text": "Lorem ipsum",
                            "level": "display",
                        },
                        {"key": "one", "type": "button", "label": "One"},
                        {"key": "two", "type": "button", "label": "Two"},
                    ],
                    "workflows": [],
                }
            ],
        }
    )
    selected = select_design_skills("Build a website", project_type="website")

    issues = design_skill_issues(blueprint, selected)

    assert any("equally prominent" in issue for issue in issues)
    assert any("placeholder copy" in issue for issue in issues)


def test_minimal_centered_request_gets_deterministic_design_polish() -> None:
    payload = {
        "version": 1,
        "summary": "A focused upload screen.",
        "collections": [],
        "screens": [
            {
                "key": "home",
                "name": "Upload",
                "path": "/",
                "components": [
                    {"key": "heading", "type": "text", "text": "Upload", "level": "display"},
                    {"key": "file", "type": "file-input", "label": "Choose a file"},
                    {"key": "continue", "type": "button", "label": "Continue"},
                ],
                "workflows": [
                    {
                        "key": "continue",
                        "name": "Continue",
                        "triggerComponentKey": "continue",
                        "event": "click",
                        "actions": [{"type": "show-message", "message": "Ready"}],
                    }
                ],
            }
        ],
    }
    selected = select_design_skills(
        "Redesign this aesthetically but minimalist and center every component",
        project_type="app",
    )

    apply_design_skill_defaults(payload, selected)
    blueprint = AppBlueprintV1.model_validate(payload)

    assert "minimal-centered-interface" in {recipe.id for recipe in selected}
    assert blueprint.design.horizontalAlignment == "center"
    assert blueprint.design.verticalAlignment == "center"
    assert blueprint.design.surface == "subtle"
    root = blueprint.screens[0].layout[0]
    assert root.kind == "group"
    assert getattr(root, "crossAxisAlignment", None) == "center"
    assert getattr(root, "surface", None) == "subtle"
    assert "Design polish:" in blueprint.summary
    assert design_skill_issues(blueprint, selected) == []


def test_layout_contract_rejects_cycles_and_unplaced_components() -> None:
    base = {
        "version": 1,
        "summary": "Layout test",
        "screens": [
            {
                "key": "home",
                "name": "Home",
                "path": "/",
                "components": [{"key": "heading", "type": "text", "text": "Home"}],
                "workflows": [],
                "layout": [
                    {
                        "kind": "group",
                        "key": "one",
                        "layout": "column",
                        "parentKey": "two",
                    },
                    {
                        "kind": "group",
                        "key": "two",
                        "layout": "column",
                        "parentKey": "one",
                    },
                    {
                        "kind": "component",
                        "key": "place_heading",
                        "componentKey": "heading",
                        "parentKey": "one",
                    },
                ],
            }
        ],
    }

    with pytest.raises(ValueError, match=r"no root|cycle"):
        AppBlueprintV1.model_validate(base)

    base["screens"][0]["layout"] = [{"kind": "group", "key": "root", "layout": "column"}]
    with pytest.raises(ValueError, match="place every component"):
        AppBlueprintV1.model_validate(base)
