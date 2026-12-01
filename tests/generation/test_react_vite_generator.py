from __future__ import annotations

import io
import shutil
import subprocess
import zipfile
from copy import deepcopy
from pathlib import Path

import pytest
from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import ManifestLimits, validate_manifest
from app.application.ports.project_generator import GeneratedRuntimeConfig
from app.infrastructure.generation.react_vite import ReactViteProjectGenerator

from tests.manifest_fixtures import (
    _layout_node,
    blank_manifest,
    chart_manifest,
    component_manifest,
    design_manifest,
    runtime_manifest,
    runtime_upload_manifest,
    vision_manifest,
)


def _generate(payload: dict[str, object] | None = None) -> bytes:
    manifest = GeneratedAppManifest.model_validate(payload or component_manifest())
    report = validate_manifest(
        manifest,
        ManifestLimits(
            max_screens=50,
            max_routes=50,
            max_nodes=5_000,
            max_depth=30,
            max_graphs=500,
            max_logic_nodes=1_000,
            max_edges=2_000,
        ),
    )
    generator = ReactViteProjectGenerator(
        max_archive_bytes=10_485_760,
        max_source_bytes=25_165_824,
        max_files=100,
    )
    return generator.generate(
        manifest,
        report,
        GeneratedRuntimeConfig(app_id="app_test_version"),
    ).content


@pytest.mark.generation
def test_equivalent_manifest_produces_deterministic_archive() -> None:
    assert _generate() == _generate()


@pytest.mark.generation
def test_archive_has_safe_paths_and_required_editable_project_files() -> None:
    content = _generate()

    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names = archive.namelist()
        assert "generated-app/package-lock.json" in names
        assert "generated-app/.env.example" in names
        assert "generated-app/src/generated/project.ts" in names
        assert "generated-app/src/generated/layout.ts" in names
        assert "generated-app/src/generated/routes.ts" in names
        assert "generated-app/src/generated/runtime.ts" in names
        assert "generated-app/src/generated/appData.ts" in names
        assert "generated-app/src/runtime/logic.ts" in names
        assert "generated-app/src/runtime/client.ts" in names
        assert "generated-app/src/runtime/ComponentRenderer.tsx" in names
        assert "generated-app/UNSUPPORTED_FEATURES.md" in names
        assert all(name.startswith("generated-app/") for name in names)
        assert all(".." not in name.split("/") for name in names)
        assert all(not name.startswith(("/", "\\")) for name in names)
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())


@pytest.mark.generation
def test_generated_project_exports_static_records_and_no_secrets() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate())) as archive:
        layout = archive.read("generated-app/src/generated/layout.ts").decode("utf-8")
        unsupported = archive.read("generated-app/UNSUPPORTED_FEATURES.md").decode("utf-8")

    assert "Ada Lovelace" in layout
    assert "supported browser workflows" in unsupported
    assert "provider secret" in unsupported
    assert "novy_access_token" not in layout


@pytest.mark.generation
def test_generated_layout_preserves_input_text_typography() -> None:
    payload = component_manifest()
    text_style = {
        "fontFamily": "Georgia",
        "fontSize": 18,
        "fontWeight": "semibold",
        "fontStyle": "italic",
        "textAlign": "center",
    }
    for tree in ("project", "layout"):
        email = payload[tree]["screens"][0]["nodes"][1]["children"][0]
        email["props"]["textStyle"] = text_style

    with zipfile.ZipFile(io.BytesIO(_generate(payload))) as archive:
        layout = archive.read("generated-app/src/generated/layout.ts").decode("utf-8")
        renderer = archive.read("generated-app/src/runtime/ComponentRenderer.tsx").decode("utf-8")

    assert "Georgia" in layout
    assert "semibold" in layout
    assert "inputTextStyleCss" in renderer


@pytest.mark.generation
def test_generated_layout_preserves_actions_menu_icon_size() -> None:
    payload = component_manifest()
    menu_node = {
        "id": "menu_sized",
        "type": "dropdown",
        "x": 0,
        "y": 0,
        "w": 44,
        "h": 44,
        "props": {
            "label": "Actions",
            "placeholder": "",
            "options": ["Edit"],
            "selectedIndex": -1,
            "presentation": "menu",
            "menuIconSize": 36,
            "menuBackgroundColor": "#123456",
            "menuTextColor": "#ffffff",
            "menuHoverColor": "#654321",
        },
    }
    for tree in ("project", "layout"):
        payload[tree]["screens"][0]["nodes"].append(menu_node)

    with zipfile.ZipFile(io.BytesIO(_generate(payload))) as archive:
        layout = archive.read("generated-app/src/generated/layout.ts").decode("utf-8")
        renderer = archive.read("generated-app/src/runtime/ComponentRenderer.tsx").decode("utf-8")

    assert "menuIconSize" in layout
    assert "menuBackgroundColor" in layout
    assert "menuHoverColor" in layout
    assert "menuIconSize" in renderer
    assert "--novy-menu-hover" in renderer


@pytest.mark.generation
def test_generated_app_uses_a_full_viewport_screen_surface() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate())) as archive:
        renderer = archive.read("generated-app/src/runtime/ScreenRenderer.tsx").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")

    stage_styles = styles.split(".novy-stage {", 1)[1].split("}", 1)[0]
    screen_styles = styles.split(".novy-screen {", 1)[1].split("}", 1)[0]
    assert "className={`novy-screen novy-screen-${breakpoint}`}" in renderer
    assert 'className="novy-screen-content"' in renderer
    assert "padding: 0;" in stage_styles
    assert "background: var(--novy-surface);" in stage_styles
    assert "min-height: 100dvh;" in stage_styles
    assert "width: 100%;" in screen_styles
    assert "background: var(--novy-surface);" in screen_styles
    assert "padding: 24px 12px;" not in stage_styles


@pytest.mark.generation
def test_generated_app_fills_the_viewport_and_uses_theme_aware_chat_text() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate(runtime_upload_manifest()))) as archive:
        renderer = archive.read("generated-app/src/runtime/ScreenRenderer.tsx").decode("utf-8")
        responsive = archive.read("generated-app/src/runtime/responsive.ts").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")

    assert "resolveCanvasMetrics" in renderer
    assert "useViewportSize" in renderer
    assert "frameHeight" in renderer
    assert "export function resolveCanvasMetrics" in responsive
    assert "Math.min(width / design.width, height / design.height)" in responsive
    assistant_bubble = styles.split(".novy-chat-bubble-assistant {", 1)[1].split("}", 1)[0]
    assert "var(--novy-component-text, var(--novy-app-text, #191b22))" in assistant_bubble


@pytest.mark.generation
def test_generated_listview_style_overrides_survive_export() -> None:
    manifest = component_manifest()
    node = next(
        item for item in manifest["project"]["screens"][0]["nodes"] if item["type"] == "listview"
    )
    style = {
        "itemAppearance": {
            "backgroundColor": "#ffffff",
            "borderColor": "#111111",
            "borderWidth": 1,
            "borderRadius": 12,
        },
        "itemSelectedAppearance": {"backgroundColor": "#eeeeee"},
        "itemPressedAppearance": {"backgroundColor": "#dddddd"},
        "selectionEnabled": True,
        "dividerColor": "#222222",
        "dividerThickness": 2,
        "emptyStateAppearance": {"backgroundColor": "#fafafa"},
        "emptyStateTextStyle": {"fontSize": 13},
        "scrollbarVisibility": "hidden",
    }
    node["props"].update(style)

    def sync_layout(nodes: list[dict[str, object]]) -> None:
        for candidate in nodes:
            if candidate["id"] == node["id"]:
                props = candidate["props"]
                assert isinstance(props, dict)
                props.update(style)
            children = candidate.get("children") or candidate.get("itemFrame", {}).get("children")
            if isinstance(children, list):
                sync_layout(children)

    for layout_screen in manifest["layout"]["screens"]:
        sync_layout(layout_screen["nodes"])

    with zipfile.ZipFile(io.BytesIO(_generate(manifest))) as archive:
        project_source = archive.read("generated-app/src/generated/project.ts").decode("utf-8")
        layout_source = archive.read("generated-app/src/generated/layout.ts").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")
        renderer = archive.read("generated-app/src/runtime/ComponentRenderer.tsx").decode("utf-8")

    assert "itemSelectedAppearance" in project_source
    assert "itemSelectedAppearance" in layout_source
    assert "dividerThickness" in project_source
    assert "novy-listview-no-scrollbar" in styles
    assert "selectListItem" in renderer


@pytest.mark.generation
def test_generated_widget_typography_and_divider_color_survive_export() -> None:
    manifest = component_manifest()
    project_nodes = manifest["project"]["screens"][0]["nodes"]

    def tweak(nodes: list[dict[str, object]]) -> None:
        for node in nodes:
            props = node["props"]
            assert isinstance(props, dict)
            if node["type"] == "button":
                props["textStyle"] = {
                    "fontSize": 18,
                    "fontWeight": "bold",
                    "textTransform": "uppercase",
                }
                props["icon"] = "chevron-right"
            if node["type"] == "input":
                props["labelStyle"] = {"fontSize": 11, "textTransform": "uppercase"}
            children = node.get("children")
            if isinstance(children, list):
                tweak(children)

    tweak(project_nodes)
    divider = {
        "id": "accent_divider",
        "type": "divider",
        "x": 20,
        "y": 700,
        "w": 300,
        "h": 2,
        "props": {"orientation": "horizontal", "thickness": 2, "color": "#222222"},
    }
    project_nodes.append(divider)

    layout_nodes = manifest["layout"]["screens"][0]["nodes"]
    layout_nodes.append(_layout_node(divider))

    def sync(project: list[dict[str, object]], layout: list[dict[str, object]]) -> None:
        for project_node, layout_node in zip(project, layout, strict=False):
            layout_node["props"] = deepcopy(project_node["props"])
            project_children = project_node.get("children")
            layout_children = layout_node.get("children")
            if isinstance(project_children, list) and isinstance(layout_children, list):
                sync(project_children, layout_children)

    sync(project_nodes, layout_nodes)

    with zipfile.ZipFile(io.BytesIO(_generate(manifest))) as archive:
        project_source = archive.read("generated-app/src/generated/project.ts").decode("utf-8")
        renderer = archive.read("generated-app/src/runtime/ComponentRenderer.tsx").decode("utf-8")

    assert '"textStyle"' in project_source
    assert '"labelStyle"' in project_source
    assert "chevron-right" in project_source
    assert '"color": "#222222"' in project_source
    assert "inputTextStyleCss(node.props.textStyle)" in renderer
    assert "inputTextStyleCss(node.props.labelStyle)" in renderer
    assert "node.props.color" in renderer


@pytest.mark.generation
def test_generated_app_mounts_passwordless_runtime_identity_ui() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate(vision_manifest()))) as archive:
        app = archive.read("generated-app/src/App.tsx").decode("utf-8")
        auth_panel = archive.read("generated-app/src/runtime/RuntimeAuthPanel.tsx").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")

    assert "<RuntimeAccount />" in app
    assert "requestRuntimeCode" in auth_panel
    assert "verifyRuntimeCode" in auth_panel
    assert 'role="dialog"' in auth_panel
    assert "Sign out" in auth_panel
    assert ".novy-auth-backdrop" in styles


@pytest.mark.generation
def test_generated_face_camera_guides_and_automatically_captures_locally() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate(vision_manifest()))) as archive:
        renderer = archive.read("generated-app/src/runtime/ComponentRenderer.tsx").decode("utf-8")
        guidance = archive.read("generated-app/src/runtime/guidedFaceCapture.ts").decode("utf-8")
        project = archive.read("generated-app/src/generated/project.ts").decode("utf-8")
        package = archive.read("generated-app/package.json").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")

    assert '"captureMode": "guided-face"' in project
    assert '"@mediapipe/tasks-vision": "1.2.3"' in package
    assert "landmarker.detectForVideo(video, now)" in renderer
    assert "FACE_STABLE_DURATION_MS" in renderer
    assert "void runtime.trigger(screenId, node.id, 'change')" in renderer
    assert "Camera frames never leave the page" in guidance
    assert "Only one person should be visible." in guidance
    assert ".novy-face-oval" in styles
    assert "prefers-reduced-motion: reduce" in styles


@pytest.mark.generation
def test_generated_chat_optimistically_renders_and_exposes_thinking_state() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate(runtime_upload_manifest()))) as archive:
        renderer = archive.read("generated-app/src/runtime/ComponentRenderer.tsx").decode("utf-8")
        provider = archive.read("generated-app/src/runtime/RuntimeProvider.tsx").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")

    assert "runtime.submitChat(screenId, node.id, question)" in renderer
    assert 'aria-label="Assistant is thinking"' in renderer
    assert "disabled={isThinking}" in renderer
    assert "optimisticChatMessagesRef" in provider
    assert "pendingChatNodeIds" in provider
    assert "novy-chat-thinking-dot" in styles
    assert "prefers-reduced-motion: reduce" in styles


@pytest.mark.generation
def test_generated_chat_preserves_custom_token_style() -> None:
    manifest = runtime_upload_manifest()
    chat = next(
        node for node in manifest["project"]["screens"][0]["nodes"] if node["type"] == "chat"
    )
    chat["props"]["style"] = {
        "headerTone": "primary",
        "bubbleRadius": "pill",
        "userBubbleTone": "accent",
        "assistantBubbleTone": "surface-elevated",
        "composerTone": "canvas",
        "sendVariant": "outline",
        "border": "outlined",
        "spacing": "spacious",
        "citationsTone": "primary",
        "headerTextSize": "large",
        "headerTextWeight": "bold",
        "headerTextAlign": "center",
        "bubbleTextSize": "medium",
        "bubbleTextWeight": "semibold",
        "bubbleMaxWidth": "wide",
        "emptyTextSize": "large",
        "emptyTextAlign": "start",
        "inputTextSize": "large",
        "inputTextWeight": "semibold",
        "sendTextSize": "large",
        "sendTextWeight": "bold",
    }
    layout_chat = next(
        node for node in manifest["layout"]["screens"][0]["nodes"] if node["type"] == "chat"
    )
    layout_chat["props"]["style"] = chat["props"]["style"]

    with zipfile.ZipFile(io.BytesIO(_generate(manifest))) as archive:
        project = archive.read("generated-app/src/generated/project.ts").decode("utf-8")
        layout = archive.read("generated-app/src/generated/layout.ts").decode("utf-8")
        renderer = archive.read("generated-app/src/runtime/ComponentRenderer.tsx").decode("utf-8")
        types = archive.read("generated-app/src/runtime/types.ts").decode("utf-8")

    assert '"headerTone": "primary"' in project
    assert '"headerTextSize": "large"' in project
    assert '"bubbleMaxWidth": "wide"' in layout
    assert '"sendTextWeight": "bold"' in project
    assert "style.sendVariant === 'outline'" in renderer
    assert "style.headerTextSize" in renderer
    assert "interface ChatStyle" in types


@pytest.mark.generation
def test_generated_chart_renders_static_and_collection_data_without_a_chart_library() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate(chart_manifest()))) as archive:
        names = archive.namelist()
        layout = archive.read("generated-app/src/generated/layout.ts").decode("utf-8")
        project = archive.read("generated-app/src/generated/project.ts").decode("utf-8")
        renderer = archive.read("generated-app/src/runtime/ComponentRenderer.tsx").decode("utf-8")
        chart_view = archive.read("generated-app/src/runtime/ChartView.tsx").decode("utf-8")
        chart_graphic = archive.read("generated-app/src/runtime/ChartGraphic.tsx").decode("utf-8")
        chart_data = archive.read("generated-app/src/runtime/chartData.ts").decode("utf-8")
        types = archive.read("generated-app/src/runtime/types.ts").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")
        package = archive.read("generated-app/package.json").decode("utf-8")

    assert "generated-app/src/runtime/ChartView.tsx" in names
    assert "generated-app/src/runtime/ChartGraphic.tsx" in names
    assert "generated-app/src/runtime/chartData.ts" in names
    assert '"chartType": "bar"' in layout
    assert '"collectionId": "sales_records"' not in layout
    assert '"type": "load-chart-data"' in project
    assert '"type": "load-list-items"' in project
    assert '"collectionId": "sales_records"' in project
    assert "case 'chart':" in renderer
    assert 'role="img"' in chart_graphic
    assert "viewBox={`0 0 ${viewWidth} ${viewHeight}`}" in chart_graphic
    assert "runtime.chartDataByNode[node.id]" in chart_view
    assert "resolveChartData" in chart_data
    assert "export interface ChartLayoutNode" in types
    assert ".novy-chart-empty" in styles
    assert "container-type: size" in styles
    assert "data-content-size={contentSize.tier}" in renderer
    assert "recharts" not in package
    assert "chart.js" not in package


@pytest.mark.generation
def test_generated_website_supports_scrolling_page_height() -> None:
    manifest = component_manifest()
    manifest["project"]["projectType"] = "website"

    with zipfile.ZipFile(io.BytesIO(_generate(manifest))) as archive:
        project = archive.read("generated-app/src/generated/project.ts").decode("utf-8")
        renderer = archive.read("generated-app/src/runtime/ScreenRenderer.tsx").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")

    assert '"projectType": "website"' in project
    assert "const isWebsite = project.projectType === 'website';" in renderer
    assert "isWebsite ? contentBottom : 0" in renderer
    assert "designHeight" in renderer
    assert ".novy-screen[data-project-type='website']" in styles


@pytest.mark.generation
def test_generated_app_data_keeps_a_null_database() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate(blank_manifest()))) as archive:
        app_data = archive.read("generated-app/src/generated/appData.ts").decode("utf-8")

    assert '"database": null' in app_data


@pytest.mark.generation
def test_generated_typography_and_color_assets_preserve_widget_defaults() -> None:
    with zipfile.ZipFile(io.BytesIO(_generate(design_manifest()))) as archive:
        main = archive.read("generated-app/src/main.tsx").decode("utf-8")
        styles = archive.read("generated-app/src/styles.css").decode("utf-8")
        project = archive.read("generated-app/src/generated/project.ts").decode("utf-8")

    assert "@fontsource-variable/inter/wght-italic.css" in main
    assert "@fontsource-variable/jetbrains-mono/wght-italic.css" in main
    assert '"fontStyle": "italic"' in project
    assert "  color: inherit !important;" not in styles
    assert "color: var(--novy-component-text, #ffffff)" in styles
    assert ".novy-node-background > *" in styles


@pytest.mark.generation
def test_generated_project_typechecks_and_builds(tmp_path: Path) -> None:
    npm = shutil.which("npm")
    if npm is None:
        pytest.skip("npm is required to verify generated React projects.")
    with zipfile.ZipFile(io.BytesIO(_generate(runtime_manifest()))) as archive:
        archive.extractall(tmp_path)
    project = tmp_path / "generated-app"
    install = subprocess.run(  # noqa: S603 - npm path is resolved from the test environment.
        [npm, "ci", "--no-audit", "--no-fund"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert install.returncode == 0, install.stderr
    runtime_tests = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "test", "--", "--run"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert runtime_tests.returncode == 0, runtime_tests.stdout + runtime_tests.stderr
    build = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "run", "build"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert build.returncode == 0, build.stdout + build.stderr

    # Reuse the pinned install to verify the broader component/dynamic-route
    # fixture against the same typed generated-project contract.
    with zipfile.ZipFile(io.BytesIO(_generate(component_manifest()))) as archive:
        archive.extractall(tmp_path)
    component_build = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "run", "build"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert component_build.returncode == 0, component_build.stdout + component_build.stderr

    # Schema-v14 design tokens, responsive typography, effects, and standalone
    # icons must compile in the generated runtime, not only in the editor.
    with zipfile.ZipFile(io.BytesIO(_generate(design_manifest()))) as archive:
        archive.extractall(tmp_path)
    design_build = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "run", "build"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert design_build.returncode == 0, design_build.stdout + design_build.stderr

    # The RAG demo assets add a runtime File input and a stateful Chat widget.
    with zipfile.ZipFile(io.BytesIO(_generate(runtime_upload_manifest()))) as archive:
        archive.extractall(tmp_path)
    rag_build = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "run", "build"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert rag_build.returncode == 0, rag_build.stdout + rag_build.stderr

    # A project without a database must still satisfy the generated
    # app-data contract, so its production build has to succeed too.
    with zipfile.ZipFile(io.BytesIO(_generate(blank_manifest()))) as archive:
        archive.extractall(tmp_path)
    blank_build = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "run", "build"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert blank_build.returncode == 0, blank_build.stdout + blank_build.stderr

    # Camera media stays in the generated runtime's in-memory Blob registry,
    # while CV actions use the protected multipart runtime endpoint.
    with zipfile.ZipFile(io.BytesIO(_generate(vision_manifest()))) as archive:
        archive.extractall(tmp_path)
    vision_build = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "run", "build"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert vision_build.returncode == 0, vision_build.stdout + vision_build.stderr

    # Charts render through the generated runtime's SVG viewer with no extra
    # npm dependency, for both static series and collection-backed sources.
    with zipfile.ZipFile(io.BytesIO(_generate(chart_manifest()))) as archive:
        archive.extractall(tmp_path)
    chart_build = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "run", "build"],
        cwd=project,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    assert chart_build.returncode == 0, chart_build.stdout + chart_build.stderr
