"""Deterministic visual-direction presets for assistant-generated projects.

The builder model only chooses semantic preset names. It never supplies CSS,
font declarations, raw colors, shadows, or reusable style payloads. This module
turns the bounded choice into the complete Project v14 design system.
"""

from __future__ import annotations

from typing import Any

from app.application.contracts.assistant import BlueprintDesign

_PALETTES: dict[str, tuple[dict[str, str], dict[str, str]]] = {
    "indigo": (
        {
            "primary": "#4f46e5",
            "accent": "#db2777",
            "canvas": "#f7f7fb",
            "surface": "#ffffff",
            "surfaceElevated": "#ffffff",
            "text": "#111827",
            "textMuted": "#596174",
            "border": "#e1e4eb",
            "success": "#087f5b",
            "warning": "#b45309",
            "danger": "#c81e3a",
        },
        {
            "primary": "#a5b4fc",
            "accent": "#f9a8d4",
            "canvas": "#0c0d13",
            "surface": "#171923",
            "surfaceElevated": "#202330",
            "text": "#f4f5f8",
            "textMuted": "#b8bdc9",
            "border": "#303442",
            "success": "#5ee3b3",
            "warning": "#fbbf69",
            "danger": "#fda4af",
        },
    ),
    "ocean": (
        {
            "primary": "#0369a1",
            "accent": "#0f766e",
            "canvas": "#f4f9fc",
            "surface": "#ffffff",
            "surfaceElevated": "#ffffff",
            "text": "#10212d",
            "textMuted": "#526773",
            "border": "#d8e5eb",
            "success": "#087f5b",
            "warning": "#a95b08",
            "danger": "#c0263d",
        },
        {
            "primary": "#7dd3fc",
            "accent": "#5eead4",
            "canvas": "#07141c",
            "surface": "#0d202b",
            "surfaceElevated": "#13303d",
            "text": "#edf8fc",
            "textMuted": "#abc1cb",
            "border": "#274451",
            "success": "#6ee7b7",
            "warning": "#fbbf69",
            "danger": "#fda4af",
        },
    ),
    "emerald": (
        {
            "primary": "#047857",
            "accent": "#0e7490",
            "canvas": "#f4f9f6",
            "surface": "#ffffff",
            "surfaceElevated": "#ffffff",
            "text": "#12211b",
            "textMuted": "#52645b",
            "border": "#d9e5de",
            "success": "#047857",
            "warning": "#a95b08",
            "danger": "#c0263d",
        },
        {
            "primary": "#6ee7b7",
            "accent": "#67e8f9",
            "canvas": "#07140f",
            "surface": "#0e2018",
            "surfaceElevated": "#173126",
            "text": "#effaf5",
            "textMuted": "#afc5ba",
            "border": "#29483a",
            "success": "#6ee7b7",
            "warning": "#fbbf69",
            "danger": "#fda4af",
        },
    ),
    "amber": (
        {
            "primary": "#a35305",
            "accent": "#9f1239",
            "canvas": "#fcf8f1",
            "surface": "#ffffff",
            "surfaceElevated": "#ffffff",
            "text": "#261b10",
            "textMuted": "#6b5c4d",
            "border": "#eadfce",
            "success": "#087f5b",
            "warning": "#a35305",
            "danger": "#bd1e3a",
        },
        {
            "primary": "#fbbf69",
            "accent": "#fda4af",
            "canvas": "#161009",
            "surface": "#241a10",
            "surfaceElevated": "#332417",
            "text": "#fcf7ef",
            "textMuted": "#cbbdaf",
            "border": "#4b3928",
            "success": "#6ee7b7",
            "warning": "#fbbf69",
            "danger": "#fda4af",
        },
    ),
    "rose": (
        {
            "primary": "#be123c",
            "accent": "#7c3aed",
            "canvas": "#fcf6f8",
            "surface": "#ffffff",
            "surfaceElevated": "#ffffff",
            "text": "#28141a",
            "textMuted": "#70535c",
            "border": "#eadbe0",
            "success": "#087f5b",
            "warning": "#a95b08",
            "danger": "#be123c",
        },
        {
            "primary": "#fda4af",
            "accent": "#c4b5fd",
            "canvas": "#170a0f",
            "surface": "#261219",
            "surfaceElevated": "#361a23",
            "text": "#fff2f5",
            "textMuted": "#d0b3bc",
            "border": "#4c2934",
            "success": "#6ee7b7",
            "warning": "#fbbf69",
            "danger": "#fda4af",
        },
    ),
    "violet": (
        {
            "primary": "#6d28d9",
            "accent": "#c026d3",
            "canvas": "#f8f6fc",
            "surface": "#ffffff",
            "surfaceElevated": "#ffffff",
            "text": "#1d1630",
            "textMuted": "#625873",
            "border": "#e3ddec",
            "success": "#087f5b",
            "warning": "#a95b08",
            "danger": "#c0263d",
        },
        {
            "primary": "#c4b5fd",
            "accent": "#f0abfc",
            "canvas": "#100a19",
            "surface": "#1c1329",
            "surfaceElevated": "#281b3a",
            "text": "#f8f3ff",
            "textMuted": "#c3b7d2",
            "border": "#3e3052",
            "success": "#6ee7b7",
            "warning": "#fbbf69",
            "danger": "#fda4af",
        },
    ),
    "slate": (
        {
            "primary": "#334155",
            "accent": "#0369a1",
            "canvas": "#f5f7f9",
            "surface": "#ffffff",
            "surfaceElevated": "#ffffff",
            "text": "#101923",
            "textMuted": "#566575",
            "border": "#dce2e8",
            "success": "#087f5b",
            "warning": "#a95b08",
            "danger": "#c0263d",
        },
        {
            "primary": "#cbd5e1",
            "accent": "#7dd3fc",
            "canvas": "#0b1016",
            "surface": "#151c24",
            "surfaceElevated": "#202a35",
            "text": "#f1f5f9",
            "textMuted": "#b5c0cc",
            "border": "#344150",
            "success": "#6ee7b7",
            "warning": "#fbbf69",
            "danger": "#fda4af",
        },
    ),
    "monochrome": (
        {
            "primary": "#171717",
            "accent": "#525252",
            "canvas": "#f7f7f6",
            "surface": "#ffffff",
            "surfaceElevated": "#ffffff",
            "text": "#171717",
            "textMuted": "#5f5f5f",
            "border": "#dededb",
            "success": "#087f5b",
            "warning": "#a95b08",
            "danger": "#c0263d",
        },
        {
            "primary": "#f5f5f5",
            "accent": "#d4d4d4",
            "canvas": "#0d0d0d",
            "surface": "#181818",
            "surfaceElevated": "#242424",
            "text": "#f5f5f5",
            "textMuted": "#bdbdbd",
            "border": "#383838",
            "success": "#6ee7b7",
            "warning": "#fbbf69",
            "danger": "#fda4af",
        },
    ),
}

_TYPOGRAPHY = {
    "modern-sans": {
        "bodyFontFamily": "Inter Variable, Inter, system-ui, sans-serif",
        "headingFontFamily": "Inter Variable, Inter, system-ui, sans-serif",
    },
    "editorial-serif": {
        "bodyFontFamily": "Inter Variable, Inter, system-ui, sans-serif",
        "headingFontFamily": "Georgia, Cambria, Times New Roman, serif",
    },
    "technical-mono": {
        "bodyFontFamily": "Inter Variable, Inter, system-ui, sans-serif",
        "headingFontFamily": ("JetBrains Mono Variable, JetBrains Mono, ui-monospace, monospace"),
    },
}

_RADII = {
    "sharp": {"small": 2, "medium": 4, "large": 8, "pill": 999},
    "soft": {"small": 6, "medium": 12, "large": 24, "pill": 999},
    "rounded": {"small": 10, "medium": 18, "large": 32, "pill": 999},
    "pill": {"small": 12, "medium": 22, "large": 36, "pill": 999},
}


def compile_design_system(design: BlueprintDesign) -> dict[str, Any]:
    """Compile an allowlisted direction into a complete Project v14 design system."""
    colors, dark_colors = _PALETTES[design.palette]
    radii = _RADII[design.radius]
    elevated_shadow = (
        [{"x": 0, "y": 18, "blur": 44, "spread": -24, "color": "#11182733"}]
        if design.style in {"marketing", "editorial"}
        else [{"x": 0, "y": 10, "blur": 28, "spread": -20, "color": "#1118272e"}]
    )
    styles: list[dict[str, Any]] = [
        {
            "id": "assistant_style_primary_button",
            "name": "Primary action",
            "componentType": "button",
            "appearance": {
                "backgroundColor": colors["primary"],
                "textColor": "#ffffff",
                "borderColor": colors["primary"],
                "borderStyle": "solid",
                "borderWidth": 1,
                "borderRadius": radii["pill"] if design.radius == "pill" else radii["medium"],
                "dark": {
                    "backgroundColor": dark_colors["primary"],
                    "textColor": dark_colors["canvas"],
                    "borderColor": dark_colors["primary"],
                },
            },
            "textStyle": {"fontWeight": "semibold"},
        },
        {
            "id": "assistant_style_secondary_button",
            "name": "Secondary action",
            "componentType": "button",
            "appearance": {
                "backgroundColor": "transparent",
                "textColor": colors["text"],
                "borderColor": colors["border"],
                "borderStyle": "solid",
                "borderWidth": 1,
                "borderRadius": radii["pill"] if design.radius == "pill" else radii["medium"],
                "dark": {
                    "backgroundColor": "transparent",
                    "textColor": dark_colors["text"],
                    "borderColor": dark_colors["border"],
                },
            },
            "textStyle": {"fontWeight": "medium"},
        },
        {
            "id": "assistant_style_tertiary_button",
            "name": "Tertiary action",
            "componentType": "button",
            "appearance": {
                "backgroundColor": "transparent",
                "textColor": colors["primary"],
                "borderStyle": "none",
                "borderWidth": 0,
                "borderRadius": radii["small"],
                "dark": {
                    "backgroundColor": "transparent",
                    "textColor": dark_colors["primary"],
                },
            },
            "textStyle": {"fontWeight": "medium"},
        },
        {
            "id": "assistant_style_input",
            "name": "Form field",
            "componentType": "input",
            "appearance": {
                "backgroundColor": colors["surface"],
                "textColor": colors["text"],
                "borderColor": colors["border"],
                "borderStyle": "solid",
                "borderWidth": 1,
                "borderRadius": radii["small"],
                "dark": {
                    "backgroundColor": dark_colors["surface"],
                    "textColor": dark_colors["text"],
                    "borderColor": dark_colors["border"],
                },
            },
        },
        {
            "id": "assistant_style_list",
            "name": "Collection surface",
            "componentType": "listview",
            "appearance": {
                "backgroundColor": colors["surfaceElevated"],
                "textColor": colors["text"],
                "borderColor": colors["border"],
                "borderStyle": "solid",
                "borderWidth": 1,
                "borderRadius": radii["large"],
                "boxShadows": elevated_shadow,
                "clipContent": True,
                "dark": {
                    "backgroundColor": dark_colors["surfaceElevated"],
                    "textColor": dark_colors["text"],
                    "borderColor": dark_colors["border"],
                },
            },
        },
        {
            "id": "assistant_style_section",
            "name": "Page section",
            "componentType": "column",
            "appearance": {
                "backgroundColor": colors["canvas"],
                "textColor": colors["text"],
                "borderStyle": "none",
                "dark": {
                    "backgroundColor": dark_colors["canvas"],
                    "textColor": dark_colors["text"],
                },
            },
        },
    ]
    return {
        "colors": dict(colors),
        "darkColors": dict(dark_colors),
        "typography": dict(_TYPOGRAPHY[design.typography]),
        "radii": dict(radii),
        "styles": styles,
    }


_FIELD_STYLES = {
    "product": "outline",
    "marketing": "outline",
    "editorial": "underline",
    "developer": "filled",
}


def field_style_for_design(design: BlueprintDesign) -> str:
    """Return the form-control style that matches the selected visual direction."""
    return _FIELD_STYLES[design.style]


def design_density_values(design: BlueprintDesign) -> tuple[float, float, int, int]:
    """Return mobile top/gap and website gap/padding values on the 8px grid."""
    return {
        "compact": (24.0, 8.0, 16, 20),
        "comfortable": (32.0, 16.0, 20, 24),
        "spacious": (40.0, 24.0, 28, 32),
    }[design.density]
