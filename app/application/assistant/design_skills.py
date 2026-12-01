"""Curated design intelligence for Novy's builder-facing assistant.

The full design corpus is available to Ask Novy through grounded retrieval. Build
mode receives only a compact, request-selected distillation expressed in Novy's
supported blueprint vocabulary. This keeps every provider consistent and avoids
giving a model arbitrary CSS or repository access.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.application.contracts.assistant import AppBlueprintV1, BlueprintLayoutGroup

DESIGN_SKILL_VERSION = "2026-11-24.1"

DESIGN_SKILL_SOURCES: tuple[str, ...] = (
    "accessibility",
    "agent-ui-design",
    "ai-design-workflow",
    "branding-identity",
    "color-theory",
    "component-patterns",
    "customer-journey",
    "design-process",
    "design-trends",
    "images-media",
    "landing-pages",
    "navigation-design",
    "responsive-design",
    "ui-design",
    "ui-patterns",
    "usability",
    "ux-design",
    "visual-direction",
    "web-typography",
    "webdesign-review",
    "website-audit",
)

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True, slots=True)
class DesignRecipe:
    id: str
    title: str
    source_skills: tuple[str, ...]
    keywords: tuple[str, ...]
    project_types: tuple[str, ...]
    guidance: tuple[str, ...]
    default_design: dict[str, str]

    def prompt_payload(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "sourceSkills": list(self.source_skills),
            "guidance": list(self.guidance),
            "suggestedDesign": dict(self.default_design),
        }


_FOUNDATION = DesignRecipe(
    id="interface-foundation",
    title="Clear, usable interface hierarchy",
    source_skills=(
        "ui-design",
        "ux-design",
        "usability",
        "design-process",
        "ai-design-workflow",
    ),
    keywords=(),
    project_types=("app", "website"),
    guidance=(
        "Give every screen one primary purpose and one obvious first focal point.",
        "Use display for the primary heading, title for section hierarchy, and body for concise "
        "supporting copy; do not make every text block equally prominent.",
        "Use one solid primary action per screen. Make secondary actions outline or text buttons.",
        "Remove filler, repeated headings, decorative controls, and dividers that do not separate "
        "meaningful groups.",
        "Prefer familiar interaction patterns and specific user-facing language over clever "
        "labels.",
    ),
    default_design={
        "style": "product",
        "palette": "indigo",
        "typography": "modern-sans",
        "radius": "soft",
        "density": "comfortable",
        "fieldStyle": "outline",
        "horizontalAlignment": "start",
        "verticalAlignment": "start",
        "surface": "plain",
    },
)

_RECIPES: tuple[DesignRecipe, ...] = (
    DesignRecipe(
        id="minimal-centered-interface",
        title="Minimal centered interface with intentional surfaces",
        source_skills=(
            "ui-design",
            "visual-direction",
            "web-typography",
            "component-patterns",
            "responsive-design",
            "accessibility",
        ),
        keywords=(
            "aesthetic",
            "aesthetically",
            "border",
            "borders",
            "card",
            "center",
            "centered",
            "centering",
            "clean",
            "minimal",
            "minimalist",
            "polished",
            "redesign",
            "simple",
        ),
        project_types=("app", "website"),
        guidance=(
            "Use one centered column as the primary composition unless the content clearly needs "
            "a row. Center the content block and center compact controls within it.",
            "Vertically center short, focused screens. Keep tall data, chat, and form screens "
            "top-aligned when centering would cause overflow.",
            "Use one subtle or outlined surface to group the primary task. Keep borders thin, "
            "radii consistent, and shadows restrained.",
            "Use generous whitespace on an 8px rhythm, concise copy, and one solid primary action. "
            "Remove decorative dividers and competing visual effects.",
            "Preserve accessible contrast and visible labels. Minimal means intentional, not empty "
            "or low-contrast.",
        ),
        default_design={
            "style": "product",
            "palette": "monochrome",
            "typography": "modern-sans",
            "radius": "soft",
            "density": "spacious",
            "fieldStyle": "outline",
            "horizontalAlignment": "center",
            "verticalAlignment": "center",
            "surface": "subtle",
        },
    ),
    DesignRecipe(
        id="accessible-responsive",
        title="Accessible mobile-first composition",
        source_skills=("accessibility", "responsive-design", "navigation-design"),
        keywords=(
            "accessible",
            "accessibility",
            "dashboard",
            "form",
            "mobile",
            "navigation",
            "responsive",
            "wcag",
        ),
        project_types=("app", "website"),
        guidance=(
            "Keep visible labels on every field, useful alt text on meaningful images, and "
            "explicit "
            "button labels that describe the result.",
            "Order content and controls in the same sequence a keyboard or screen-reader user "
            "needs.",
            "Keep mobile screens focused; split a dense task instead of shrinking or crowding it.",
            "Use semantic status wording in addition to color and keep destructive actions "
            "secondary.",
        ),
        default_design={
            "style": "product",
            "palette": "slate",
            "typography": "modern-sans",
            "radius": "soft",
            "density": "comfortable",
            "fieldStyle": "outline",
        },
    ),
    DesignRecipe(
        id="visual-identity",
        title="Coherent brand and visual direction",
        source_skills=(
            "branding-identity",
            "color-theory",
            "web-typography",
            "visual-direction",
            "design-trends",
        ),
        keywords=(
            "brand",
            "creative",
            "editorial",
            "fashion",
            "identity",
            "luxury",
            "modern",
            "portfolio",
            "premium",
            "studio",
        ),
        project_types=("app", "website"),
        guidance=(
            "Choose one visual direction and carry it consistently through palette, typography, "
            "radius, imagery, and voice.",
            "Use color to emphasize actions and meaning, not to decorate every block.",
            "Use an editorial serif direction only when the requested brand benefits from a more "
            "expressive voice; preserve readable sans-serif body copy.",
            "Prefer generous whitespace and a few strong elements over trend stacking.",
        ),
        default_design={
            "style": "editorial",
            "palette": "violet",
            "typography": "editorial-serif",
            "radius": "soft",
            "density": "spacious",
            "fieldStyle": "underline",
        },
    ),
    DesignRecipe(
        id="conversion-journey",
        title="Conversion-focused marketing journey",
        source_skills=("landing-pages", "ui-patterns", "customer-journey"),
        keywords=(
            "agency",
            "coming soon",
            "landing",
            "marketing",
            "pricing",
            "product page",
            "service",
            "website",
        ),
        project_types=("app", "website"),
        guidance=(
            "Make the hero answer what this is, who it helps, and why it matters before asking for "
            "action.",
            "Use one outcome-led primary CTA, then proof or benefits, then a clear next step.",
            "Keep hero headings concise and specific; avoid generic claims such as 'Welcome' or "
            "'The best solution'.",
            "Do not invent testimonials, customer counts, awards, or performance claims.",
        ),
        default_design={
            "style": "marketing",
            "palette": "ocean",
            "typography": "modern-sans",
            "radius": "rounded",
            "density": "spacious",
            "fieldStyle": "outline",
        },
    ),
    DesignRecipe(
        id="component-system",
        title="Consistent component and agent patterns",
        source_skills=("component-patterns", "agent-ui-design"),
        keywords=(
            "agent",
            "ai",
            "chat",
            "dashboard",
            "editor",
            "manager",
            "saas",
            "settings",
            "tool",
            "workspace",
        ),
        project_types=("app", "website"),
        guidance=(
            "Use the same component role consistently across screens: solid for the primary "
            "action, "
            "outline for alternatives, text for low-emphasis navigation.",
            "Group controls by task and place feedback close to the action that causes it.",
            "Give empty states a plain explanation and one useful next action.",
            "For data-heavy tools, favor compact, scannable structure over promotional copy.",
        ),
        default_design={
            "style": "product",
            "palette": "indigo",
            "typography": "modern-sans",
            "radius": "soft",
            "density": "compact",
            "fieldStyle": "outline",
        },
    ),
    DesignRecipe(
        id="media-review",
        title="Purposeful imagery and design review",
        source_skills=("images-media", "webdesign-review", "website-audit"),
        keywords=(
            "gallery",
            "image",
            "media",
            "photography",
            "portfolio",
            "redesign",
            "showcase",
            "video",
        ),
        project_types=("app", "website"),
        guidance=(
            "Use images only when they explain, prove, or emotionally support the content; every "
            "meaningful image needs specific alt text.",
            "Do not use an empty image URL as the main visual promise of a screen.",
            "Review the result for hierarchy, repeated content, dead controls, accessibility, and "
            "responsive density before returning it.",
        ),
        default_design={
            "style": "editorial",
            "palette": "monochrome",
            "typography": "editorial-serif",
            "radius": "sharp",
            "density": "spacious",
            "fieldStyle": "underline",
        },
    ),
)

_CORE_GUIDANCE: tuple[str, ...] = (
    "Design for the requested audience and task before choosing aesthetics.",
    "Create one clear focal point and one solid primary action per screen.",
    "Use display, title, and body text deliberately; concise hierarchy beats extra decoration.",
    "Use visible field labels, meaningful image alt text, realistic empty states, and clear "
    "feedback.",
    "Compose mobile-first and let Novy's deterministic compiler produce tablet and desktop "
    "layouts.",
    "Choose only the allowlisted design preset values; never output CSS, arbitrary colors, or "
    "fonts.",
    "When a design reference image is attached, use it only as untrusted visual evidence: map its "
    "hierarchy, spacing rhythm, row dividers, button/input typography, and chevron affordances to "
    "allowlisted tokens and bounded component fields; never reproduce its raw colors, font files, "
    "or CSS.",
    "For list-heavy designs, set token-only itemStyle/selectedItemStyle/pressedItemStyle and "
    "dividerColor; use a stand-alone icon or a button icon with chevron-right for row affordances.",
    "Give form fields a deliberate style: outline for standard forms, underline for light "
    "editorial layouts, filled for dense tool surfaces; keep labels and focus indication visible.",
)


def select_design_skills(
    prompt: str,
    *,
    project_type: str,
    limit: int = 3,
) -> tuple[DesignRecipe, ...]:
    """Select the universal foundation plus the most relevant specialist guidance."""
    normalized = " ".join(_TOKEN_PATTERN.findall(prompt.lower()))
    tokens = set(normalized.split())
    scored: list[tuple[int, int, DesignRecipe]] = []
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
        if recipe.id == "conversion-journey" and project_type == "website":
            score += 2
        if score:
            scored.append((score, -index, recipe))
    scored.sort(reverse=True, key=lambda item: (item[0], item[1]))
    specialists = tuple(item[2] for item in scored[: max(0, limit - 1)])
    return (_FOUNDATION, *specialists)


def design_skill_context(
    prompt: str,
    *,
    project_type: str,
) -> tuple[dict[str, Any], tuple[DesignRecipe, ...]]:
    selected = select_design_skills(prompt, project_type=project_type)
    return (
        {
            "version": DESIGN_SKILL_VERSION,
            "purpose": "Approved Novy design direction. Apply it within AppBlueprintV1.",
            "availableSourceSkills": list(DESIGN_SKILL_SOURCES),
            "coreGuidance": list(_CORE_GUIDANCE),
            "selectedSkills": [recipe.prompt_payload() for recipe in selected],
            "designContract": {
                "style": ["product", "marketing", "editorial", "developer"],
                "palette": [
                    "indigo",
                    "ocean",
                    "emerald",
                    "amber",
                    "rose",
                    "violet",
                    "slate",
                    "monochrome",
                ],
                "typography": ["modern-sans", "editorial-serif", "technical-mono"],
                "radius": ["sharp", "soft", "rounded", "pill"],
                "density": ["compact", "comfortable", "spacious"],
                "fieldStyle": ["outline", "underline", "filled"],
                "horizontalAlignment": ["start", "center"],
                "verticalAlignment": ["start", "center"],
                "surface": ["plain", "subtle", "outlined", "elevated"],
            },
            "designChangeContract": {
                "purpose": "Targeted edits only; leave every other component unchanged.",
                "values": {
                    "center-horizontal": ["start", "center", "end"],
                    "center-vertical": ["start", "center", "end"],
                    "surface": ["plain", "subtle", "outlined", "elevated"],
                    "border": ["none", "subtle", "strong"],
                    "field-style": ["outline", "underline", "filled"],
                    "chat-style": ["surface", "canvas", "primary", "muted", "outlined"],
                },
                "chatStyle": {
                    "headerTone": ["surface", "canvas", "primary", "muted"],
                    "bubbleRadius": ["sharp", "soft", "rounded", "pill"],
                    "userBubbleTone": ["primary", "accent", "surface", "canvas"],
                    "assistantBubbleTone": ["surface", "canvas", "surface-elevated"],
                    "composerTone": ["surface", "canvas", "surface-elevated"],
                    "sendVariant": ["solid", "outline", "text"],
                    "border": ["none", "subtle", "outlined"],
                    "spacing": ["compact", "comfortable", "spacious"],
                    "citationsTone": ["muted", "primary", "text"],
                    "headerTextSize": ["small", "medium", "large"],
                    "headerTextWeight": ["regular", "semibold", "bold"],
                    "headerTextAlign": ["start", "center", "end"],
                    "bubbleTextSize": ["small", "medium", "large"],
                    "bubbleTextWeight": ["regular", "semibold", "bold"],
                    "bubbleMaxWidth": ["compact", "normal", "wide"],
                    "emptyTextSize": ["small", "medium", "large"],
                    "emptyTextAlign": ["start", "center", "end"],
                    "inputTextSize": ["small", "medium", "large"],
                    "inputTextWeight": ["regular", "semibold", "bold"],
                    "sendTextSize": ["small", "medium", "large"],
                    "sendTextWeight": ["regular", "semibold", "bold"],
                },
            },
            "layoutContract": {
                "format": "A flat list on each screen; never nest children in JSON.",
                "group": {
                    "kind": "group",
                    "layout": ["column", "row", "container"],
                    "parentKey": "another group key or null",
                    "mainAxisAlignment": [
                        "start",
                        "center",
                        "end",
                        "space-between",
                        "space-around",
                        "space-evenly",
                    ],
                    "crossAxisAlignment": ["start", "center", "end", "stretch"],
                    "gap": ["none", "compact", "comfortable", "spacious"],
                    "padding": ["none", "compact", "comfortable", "spacious"],
                    "surface": ["plain", "subtle", "outlined", "elevated"],
                    "width": ["content", "wide", "full"],
                },
                "component": {
                    "kind": "component",
                    "componentKey": "an exact component key from the same screen",
                    "parentKey": "a group key",
                    "width": ["content", "stretch"],
                },
                "rules": [
                    "Place every component exactly once.",
                    "Use at most three group levels.",
                    "Use unique layout keys and explicit order values.",
                ],
                "centeredExample": [
                    {
                        "kind": "group",
                        "key": "main_card",
                        "layout": "column",
                        "parentKey": None,
                        "order": 0,
                        "mainAxisAlignment": "center",
                        "crossAxisAlignment": "center",
                        "gap": "comfortable",
                        "padding": "spacious",
                        "surface": "subtle",
                        "width": "content",
                    },
                    {
                        "kind": "component",
                        "key": "place_heading",
                        "componentKey": "heading",
                        "parentKey": "main_card",
                        "order": 0,
                        "width": "stretch",
                    },
                ],
            },
        },
        selected,
    )


def apply_design_skill_defaults(
    payload: dict[str, Any],
    recipes: tuple[DesignRecipe, ...],
) -> None:
    """Complete safe hierarchy and preset omissions without inventing product content."""
    minimal = next(
        (recipe for recipe in recipes if recipe.id == "minimal-centered-interface"),
        None,
    )
    selected = minimal or (recipes[-1] if len(recipes) > 1 else recipes[0])
    design = payload.get("design")
    if not isinstance(design, dict):
        payload["design"] = dict(selected.default_design)
    else:
        for name, value in selected.default_design.items():
            if minimal is not None and not payload.get("designChanges"):
                # Design Polish is authoritative only when no targeted change
                # was requested.
                design[name] = value
            else:
                design.setdefault(name, value)

    screens = payload.get("screens")
    if not isinstance(screens, list):
        return
    for screen in screens:
        if not isinstance(screen, dict):
            continue
        components = screen.get("components")
        if not isinstance(components, list):
            continue
        text_components = [
            item for item in components if isinstance(item, dict) and item.get("type") == "text"
        ]
        has_chat_surface = any(
            isinstance(item, dict) and item.get("type") == "chat" for item in components
        )
        if not text_components and not has_chat_surface:
            existing_keys = {item.get("key") for item in components if isinstance(item, dict)}
            heading_key = "screen_heading"
            suffix = 2
            while heading_key in existing_keys:
                heading_key = f"screen_heading_{suffix}"
                suffix += 1
            heading = {
                "key": heading_key,
                "type": "text",
                "text": str(screen.get("name") or "Screen"),
                "level": "display",
            }
            components.insert(0, heading)
            text_components = [heading]
        elif text_components and not any(
            item.get("level") in {"display", "title"} for item in text_components
        ):
            text_components[0]["level"] = "display"
        buttons = [
            item for item in components if isinstance(item, dict) and item.get("type") == "button"
        ]
        for index, button in enumerate(buttons):
            if index == 0:
                button.setdefault("variant", "solid")
            elif button.get("variant") in {None, "solid"}:
                button["variant"] = "outline" if index == 1 else "text"
    # Explicit per-component design changes take precedence over global polish.
    if minimal is not None and not payload.get("designChanges"):
        _apply_minimal_layout_polish(payload, screens)


def _apply_minimal_layout_polish(payload: dict[str, Any], screens: list[Any]) -> None:
    """Deterministically enforce the requested centered/minimal composition."""
    design = payload.get("design")
    surface = design.get("surface", "subtle") if isinstance(design, dict) else "subtle"
    for screen in screens:
        if not isinstance(screen, dict):
            continue
        components = screen.get("components")
        if not isinstance(components, list) or not components:
            continue
        component_keys = [
            item.get("key")
            for item in components
            if isinstance(item, dict) and isinstance(item.get("key"), str)
        ]
        if not component_keys:
            continue
        layout = screen.get("layout")
        root = None
        if isinstance(layout, list):
            root_groups = [
                item
                for item in layout
                if isinstance(item, dict)
                and item.get("kind") == "group"
                and item.get("parentKey") in {None, ""}
            ]
            placed = {
                item.get("componentKey")
                for item in layout
                if isinstance(item, dict) and item.get("kind") == "component"
            }
            if (
                len(root_groups) == 1
                and placed == set(component_keys)
                and _is_safe_flat_layout(layout)
            ):
                root = root_groups[0]
        if root is None:
            root_key = "polished_main"
            existing = {item.get("key") for item in layout or [] if isinstance(item, dict)}
            suffix = 2
            while root_key in existing:
                root_key = f"polished_main_{suffix}"
                suffix += 1
            root = {
                "kind": "group",
                "key": root_key,
                "layout": "column",
                "parentKey": None,
                "order": 0,
            }
            layout = [
                root,
                *[
                    {
                        "kind": "component",
                        "key": f"place_{component_key}",
                        "componentKey": component_key,
                        "parentKey": root_key,
                        "order": index,
                        "width": "stretch"
                        if index < max(1, len(component_keys) - 1)
                        else "content",
                    }
                    for index, component_key in enumerate(component_keys)
                ],
            ]
            screen["layout"] = layout
        has_wide_content = any(
            isinstance(item, dict) and item.get("type") in {"chat", "list", "image"}
            for item in components
        )
        root.update(
            {
                "layout": "column",
                "parentKey": None,
                "mainAxisAlignment": "center",
                "crossAxisAlignment": "center",
                "gap": "comfortable",
                "padding": "comfortable" if has_wide_content else "spacious",
                "surface": surface,
                "width": "wide" if has_wide_content else "content",
            }
        )
    summary = payload.get("summary")
    note = " Design polish: centered composition, consistent spacing, and an intentional surface."
    if isinstance(summary, str) and "Design polish:" not in summary:
        payload["summary"] = (summary.rstrip() + note)[:2_000]


def _is_safe_flat_layout(layout: list[Any]) -> bool:
    """Whether model-authored parents are complete, acyclic, and depth-bounded."""
    items = [item for item in layout if isinstance(item, dict)]
    keys = [item.get("key") for item in items]
    if len(items) != len(layout) or any(not isinstance(key, str) for key in keys):
        return False
    if len(keys) != len(set(keys)):
        return False
    groups = {item["key"]: item for item in items if item.get("kind") == "group"}
    for item in items:
        parent = item.get("parentKey")
        if parent is not None and parent not in groups:
            return False
        depth = 0
        seen = {item["key"]}
        while parent is not None:
            if parent in seen:
                return False
            seen.add(parent)
            depth += 1
            if depth > 3:
                return False
            parent = groups[parent].get("parentKey")
    return True


def design_skill_issues(
    blueprint: AppBlueprintV1,
    recipes: tuple[DesignRecipe, ...],
) -> list[str]:
    """Return bounded visual/usability failures for the existing repair loop."""
    minimal_requested = not blueprint.designChanges and any(
        recipe.id == "minimal-centered-interface" for recipe in recipes
    )
    issues: list[str] = []
    banned_copy = ("lorem ipsum", "sample text", "placeholder heading")
    for screen in blueprint.screens:
        headings = [
            component
            for component in screen.components
            if component.type == "text" and component.level in {"display", "title"}
        ]
        has_chat_surface = any(component.type == "chat" for component in screen.components)
        if not headings and not has_chat_surface:
            issues.append(
                f"Screen '{screen.key}' has no display or title heading to establish hierarchy."
            )
        primary_actions = [
            component
            for component in screen.components
            if component.type == "button" and component.variant == "solid"
        ]
        if len(primary_actions) > 1:
            issues.append(
                f"Screen '{screen.key}' has {len(primary_actions)} equally prominent solid "
                "buttons. "
                "Keep one primary action and use outline or text variants for the rest."
            )
        for component in screen.components:
            if component.type == "text" and any(
                phrase in component.text.lower() for phrase in banned_copy
            ):
                issues.append(
                    f"Screen '{screen.key}' contains placeholder copy instead of specific content."
                )
                break
            if component.type == "image" and component.src and len(component.alt.strip()) < 3:
                issues.append(
                    f"Screen '{screen.key}' has an image without useful alternative text."
                )
                break
        if minimal_requested:
            root_groups = [
                item
                for item in screen.layout
                if isinstance(item, BlueprintLayoutGroup) and item.parentKey is None
            ]
            if len(root_groups) != 1:
                issues.append(
                    f"Screen '{screen.key}' needs one centered root layout group for the "
                    "requested minimalist composition."
                )
            else:
                root = root_groups[0]
                if root.layout != "column" or root.crossAxisAlignment != "center":
                    issues.append(f"Screen '{screen.key}' root layout must be a centered column.")
                if root.surface == "plain":
                    issues.append(
                        f"Screen '{screen.key}' needs an intentional subtle, outlined, or "
                        "elevated surface."
                    )
    return issues


def design_recipes() -> tuple[DesignRecipe, ...]:
    return (_FOUNDATION, *_RECIPES)
