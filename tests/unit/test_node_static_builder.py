from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from app.domain.errors import DeploymentBuildFailedError
from app.infrastructure.build.node_static import NodeStaticSiteBuilder


class SimulatedNodeBuilder(NodeStaticSiteBuilder):
    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self.environment_files: list[str] = []

    async def _run(self, cwd: Path, *arguments: str) -> None:
        if arguments == ("run", "build"):
            environment = (cwd / ".env.production").read_text(encoding="utf-8")
            self.environment_files.append(environment)
            dist = cwd / "dist"
            dist.mkdir()
            (dist / "index.html").write_text("<main>Built</main>", encoding="utf-8")


def _builder() -> SimulatedNodeBuilder:
    return SimulatedNodeBuilder(
        npm_executable="npm",
        timeout_seconds=1,
        max_files=10,
        max_bytes=10_000,
    )


def _archive(path: str = "generated-app/package-lock.json") -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(path, "{}")
    return output.getvalue()


@pytest.mark.unit
async def test_node_builder_injects_runtime_origin_and_collects_dist() -> None:
    builder = _builder()

    result = await builder.build(_archive(), runtime_base_url="https://api.novy.test/")

    assert result.files[next(iter(result.files))] == b"<main>Built</main>"
    assert builder.environment_files == ["VITE_NOVY_RUNTIME_BASE_URL=https://api.novy.test\n"]


@pytest.mark.unit
async def test_node_builder_injects_optional_extra_runtime_headers() -> None:
    builder = _builder()

    await builder.build(
        _archive(),
        runtime_base_url="https://api.novy.test",
        extra_runtime_headers='{"ngrok-browser-warning":"bypass"}',
    )

    assert builder.environment_files == [
        "VITE_NOVY_RUNTIME_BASE_URL=https://api.novy.test\n"
        'VITE_NOVY_RUNTIME_EXTRA_HEADERS={"ngrok-browser-warning":"bypass"}\n'
    ]


@pytest.mark.unit
async def test_node_builder_rejects_windows_style_archive_traversal() -> None:
    builder = _builder()

    with pytest.raises(DeploymentBuildFailedError):
        await builder.build(
            _archive("generated-app\\..\\outside.txt"),
            runtime_base_url="https://api.novy.test",
        )
