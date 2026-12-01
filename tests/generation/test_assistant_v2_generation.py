from __future__ import annotations

import io
import shutil
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from app.application.assistant.capability_catalog import build_capability_catalog
from app.application.assistant.feasibility import evaluate_feasibility
from app.application.assistant.v2_blueprint import compile_v2_blueprint, derive_v2_blueprint
from app.application.contracts.assistant import AppBlueprintV1
from app.application.contracts.assistant_design import DesignIntentV1
from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import ManifestLimits, validate_manifest
from app.application.ports.project_generator import GeneratedRuntimeConfig
from app.domain.errors import InvalidManifestError
from app.infrastructure.generation.react_vite import ReactViteProjectGenerator

from tests.assistant_fixtures import design_intent, task_app_blueprint
from tests.manifest_fixtures import _layout_node, blank_manifest


def _without_style_id(node: dict[str, Any]) -> dict[str, Any]:
    """The frontend mapper resolves reusable styles into appearance before export."""
    result = {key: value for key, value in node.items() if key != "styleId"}
    if isinstance(result.get("children"), list):
        result["children"] = [_without_style_id(child) for child in result["children"]]
    item_frame = result.get("itemFrame")
    if isinstance(item_frame, dict) and isinstance(item_frame.get("children"), list):
        item_frame["children"] = [_without_style_id(child) for child in item_frame["children"]]
    return result


def _with_style_ids(
    layout_nodes: list[dict[str, Any]], project_nodes: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Reattach style ids, which the shared layout helper intentionally omits."""
    def collect(nodes: list[dict[str, Any]]) -> dict[str, str]:
        found: dict[str, str] = {}
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if isinstance(node.get("styleId"), str):
                found[node["id"]] = node["styleId"]
            children = node.get("children")
            if isinstance(children, list):
                found.update(collect(children))
            frame = node.get("itemFrame")
            if isinstance(frame, dict) and isinstance(frame.get("children"), list):
                found.update(collect(frame["children"]))
        return found

    styles = collect(project_nodes)
    for node in layout_nodes:
        if not isinstance(node, dict):
            continue
        if node["id"] in styles:
            node["styleId"] = styles[node["id"]]
        children = node.get("children")
        if isinstance(children, list):
            _with_style_ids(children, project_nodes)
        frame = node.get("itemFrame")
        if isinstance(frame, dict) and isinstance(frame.get("children"), list):
            _with_style_ids(frame["children"], project_nodes)
    return layout_nodes


def _v2_manifest() -> dict[str, Any]:
    v1 = AppBlueprintV1.model_validate(task_app_blueprint())
    intent = DesignIntentV1.model_validate(design_intent())
    feasibility = evaluate_feasibility(intent, build_capability_catalog(), project_type="app")
    blueprint = derive_v2_blueprint(v1, intent=intent, feasibility=feasibility)
    compiled = compile_v2_blueprint(
        blueprint,
        project_id="project_v2_export",
        project_name="V2 Export",
        project_type="app",
        base_revision=1,
        created_at=datetime(2026, 11, 24, tzinfo=UTC),
        updated_at=datetime(2026, 11, 24, tzinfo=UTC),
    )
    manifest = blank_manifest()
    document = compiled.compiled.document
    manifest["project"] = {
        **document,
        "createdAt": "2026-11-24T00:00:00Z",
        "updatedAt": "2026-11-24T00:00:00Z",
    }
    manifest["layout"] = {
        "layoutVersion": 2,
        "designSystem": document["designSystem"],
        "screens": [
            {
                "screenId": screen["id"],
                "path": screen.get("path"),
                "appearance": screen.get("appearance"),
                "viewportFill": screen.get("viewportFill"),
                "bottomAnchorNodeId": screen.get("bottomAnchorNodeId"),
                "nodes": _with_style_ids(
                    [_layout_node(node) for node in screen["nodes"]], screen["nodes"]
                ),
            }
            for screen in document["screens"]
        ],
    }
    manifest["runtime"]["routes"] = [
        {"screenId": screen["id"], "path": screen.get("path", "/")}
        for screen in document["screens"]
    ]
    manifest["runtime"]["requirements"] = [
        {
            "capability": "deployment",
            "configurationOwner": "backend",
            "requiredBinding": "deployment.provider",
            "requiredBy": ["project_v2_export"],
        },
        {
            "capability": "database",
            "configurationOwner": "backend",
            "requiredBinding": "data.repository",
            "requiredBy": ["database_v2"],
        },
    ]
    manifest["appData"] = {
        "database": {
            "id": "database_v2",
            "projectId": "project_v2_export",
            "name": "V2 data",
            "createdAt": "2026-11-24T00:00:00Z",
            "updatedAt": "2026-11-24T00:00:00Z",
        },
        "collections": [
            {
                "id": collection.id,
                "projectId": "project_v2_export",
                "databaseId": "database_v2",
                "name": collection.name,
                "createdAt": "2026-11-24T00:00:00Z",
                "updatedAt": "2026-11-24T00:00:00Z",
                "fields": [
                    {
                        "id": field.id,
                        "key": field.key,
                        "label": field.label,
                        "type": field.type,
                        "required": field.required,
                    }
                    for field in collection.fields
                ],
            }
            for collection in compiled.compiled.collections
        ],
        "recordsIncluded": False,
    }
    return manifest


def _generate(payload: dict[str, Any]) -> bytes:
    manifest = GeneratedAppManifest.model_validate(payload)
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
    return ReactViteProjectGenerator(
        max_archive_bytes=10_485_760,
        max_source_bytes=25_165_824,
        max_files=100,
    ).generate(
        manifest,
        report,
        GeneratedRuntimeConfig(app_id="app_v2_export"),
    ).content


@pytest.mark.generation
def test_v2_compiled_archive_is_deterministic_and_path_safe() -> None:
    payload = _v2_manifest()
    first = _generate(payload)
    second = _generate(payload)

    assert first == second
    with zipfile.ZipFile(io.BytesIO(first)) as archive:
        names = archive.namelist()
        assert "generated-app/src/generated/project.ts" in names
        assert "generated-app/src/generated/layout.ts" in names
        assert all(name.startswith("generated-app/") for name in names)
        assert all(".." not in name.split("/") for name in names)
        assert all(not name.startswith(("/", "\\")) for name in names)
        project = archive.read("generated-app/src/generated/project.ts").decode("utf-8")
        assert "novy_access_token" not in project
        assert "provider secret" not in project


@pytest.mark.generation
def test_layout_must_mirror_phase5_screen_intent() -> None:
    payload = _v2_manifest()
    payload["layout"]["screens"][0]["viewportFill"] = not payload["layout"]["screens"][0].get(
        "viewportFill"
    )
    manifest = GeneratedAppManifest.model_validate(payload)
    with pytest.raises(InvalidManifestError, match="not valid for export"):
        validate_manifest(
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


@pytest.mark.generation
def test_v2_compiled_project_builds_with_pinned_toolchain(tmp_path: Path) -> None:
    npm = shutil.which("npm")
    if npm is None:
        pytest.skip("npm is required to verify generated React projects.")
    content = _generate(_v2_manifest())
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        archive.extractall(tmp_path)
    project_dir = tmp_path / "generated-app"

    install = subprocess.run(  # noqa: S603 - resolved npm binary and fixed archive contents.
        [npm, "ci", "--no-audit", "--no-fund"],
        cwd=project_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert install.returncode == 0, install.stdout + install.stderr
    build = subprocess.run(  # noqa: S603 - fixed npm command against generated files.
        [npm, "run", "build"],
        cwd=project_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert build.returncode == 0, build.stdout + build.stderr
