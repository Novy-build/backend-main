from __future__ import annotations

from app.application.assistant.design_tokens import compile_design_system, field_style_for_design
from app.application.contracts.assistant import BlueprintDesign
from app.application.contracts.generated_app import AppDesignSystem


def test_every_allowlisted_palette_compiles_to_a_valid_complete_design_system() -> None:
    for palette in (
        "indigo",
        "ocean",
        "emerald",
        "amber",
        "rose",
        "violet",
        "slate",
        "monochrome",
    ):
        design = BlueprintDesign(palette=palette)
        compiled = compile_design_system(design)

        validated = AppDesignSystem.model_validate(compiled)

        assert len(validated.colors.model_dump()) == 11
        assert len(validated.darkColors.model_dump()) == 11
        assert {style.id for style in validated.styles} >= {
            "assistant_style_primary_button",
            "assistant_style_secondary_button",
            "assistant_style_tertiary_button",
            "assistant_style_input",
            "assistant_style_list",
            "assistant_style_section",
        }


def test_typography_and_radius_are_selected_only_from_presets() -> None:
    compiled = compile_design_system(
        BlueprintDesign(
            style="editorial",
            palette="monochrome",
            typography="editorial-serif",
            radius="sharp",
            density="spacious",
        )
    )

    assert compiled["typography"]["headingFontFamily"].startswith("Georgia")
    assert compiled["radii"] == {"small": 2, "medium": 4, "large": 8, "pill": 999}
    assert all(value.startswith("#") for value in compiled["colors"].values())


def test_design_style_maps_to_an_allowlisted_field_style() -> None:
    assert field_style_for_design(BlueprintDesign(style="product")) == "outline"
    assert field_style_for_design(BlueprintDesign(style="marketing")) == "outline"
    assert field_style_for_design(BlueprintDesign(style="editorial")) == "underline"
    assert field_style_for_design(BlueprintDesign(style="developer")) == "filled"
