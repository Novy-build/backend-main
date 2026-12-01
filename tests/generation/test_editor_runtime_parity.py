"""Editor/generated-runtime parity at every supported viewport."""

from __future__ import annotations

from pathlib import Path

from app.application.assistant.compiler import compile_blueprint
from app.application.assistant.verification import verify_compiled_blueprint
from app.application.contracts.assistant import AppBlueprintV1

from tests.assistant_fixtures import task_app_blueprint

ROOT = Path(__file__).parents[2]
VIEWPORTS = (("mobile", 390, 780), ("tablet", 768, 1024), ("desktop", 1200, 800))


def test_compiled_screen_has_intentional_geometry_at_every_viewport() -> None:
    blueprint = AppBlueprintV1.model_validate(task_app_blueprint())
    compiled = compile_blueprint(
        blueprint,
        project_id="parity",
        project_name="Parity",
        project_type="app",
        base_revision=1,
        created_at=compiled_time(),
        updated_at=compiled_time(),
    )
    for screen in compiled.document["screens"]:
        for node in screen["nodes"]:
            for viewport, width, height in VIEWPORTS:
                geometry = geometry_at(node, viewport)
                assert 0 <= geometry["x"] <= width
                assert 0 <= geometry["y"] <= height
                assert geometry["w"] > 0 and geometry["h"] > 0
    verification = verify_compiled_blueprint(compiled)
    for result in verification.viewports:
        assert result.passed is True


def test_editor_and_generated_layout_intent_rules_match() -> None:
    editor = (ROOT.parent / "novy-web" / "src" / "domain" / "entities" / "layoutIntent.ts")
    generated = (
        ROOT / "generator_template" / "generated-app" / "src" / "runtime" / "layoutIntent.ts"
    )
    editor_source = editor.read_text(encoding="utf-8")
    generated_source = generated.read_text(encoding="utf-8")
    for shared in (
        "bottomAnchorFrameStyle(y: number, anchored: boolean)",
        "viewportFillStyle(enabled: boolean, visualHeight: number)",
        "top: 'auto', bottom: 24",
        "minHeight: 'var(--novy-viewport-height, 100dvh)'",
        "`${visualHeight}px`",
    ):
        assert shared in editor_source, shared
        assert shared in generated_source, shared


def compiled_time():
    from datetime import UTC, datetime

    return datetime(2026, 11, 25, tzinfo=UTC)


def geometry_at(node: dict, viewport: str) -> dict:
    base = {"x": node["x"], "y": node["y"], "w": node["w"], "h": node["h"]}
    override = ((node.get("responsive") or {}).get(viewport)) or {}
    return {**base, **{key: override[key] for key in ("x", "y", "w", "h") if key in override}}
