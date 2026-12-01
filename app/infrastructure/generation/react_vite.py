"""Deterministic React/Vite source and ZIP generation."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import ManifestValidationReport
from app.application.ports.project_generator import GeneratedArchive, GeneratedRuntimeConfig
from app.domain.errors import GenerationFailedError, InvalidManifestError

_TEMPLATE_ROOT = Path(__file__).resolve().parents[3] / "generator_template" / "generated-app"
_ARCHIVE_ROOT = PurePosixPath("generated-app")
_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9._-]+$")


class ReactViteProjectGenerator:
    """Render a fixed runtime plus canonical generated project data."""

    def __init__(
        self,
        *,
        max_archive_bytes: int,
        max_source_bytes: int,
        max_files: int,
    ) -> None:
        self._max_archive_bytes = max_archive_bytes
        self._max_source_bytes = max_source_bytes
        self._max_files = max_files

    def generate(
        self,
        manifest: GeneratedAppManifest,
        report: ManifestValidationReport,
        runtime: GeneratedRuntimeConfig,
    ) -> GeneratedArchive:
        files = self._template_files()
        files.update(self._generated_files(manifest, report, runtime))
        self._validate_files(files)
        content = self._create_archive(files)
        if len(content) > self._max_archive_bytes:
            raise InvalidManifestError(
                details={
                    "issues": [
                        {
                            "path": "archive",
                            "message": "Generated archive exceeds the configured size limit.",
                        }
                    ],
                    "issueCount": 1,
                }
            )
        return GeneratedArchive(
            filename=f"{_slug(manifest.project.name)}-react.zip",
            content=content,
            file_count=len(files),
        )

    def _template_files(self) -> dict[PurePosixPath, bytes]:
        if not _TEMPLATE_ROOT.is_dir():
            raise GenerationFailedError("The generated-app template is unavailable.")
        files: dict[PurePosixPath, bytes] = {}
        for source in sorted(path for path in _TEMPLATE_ROOT.rglob("*") if path.is_file()):
            relative = PurePosixPath(source.relative_to(_TEMPLATE_ROOT).as_posix())
            if "node_modules" in relative.parts or relative.name in {
                "README.md",
                "UNSUPPORTED_FEATURES.md",
            }:
                continue
            files[relative] = source.read_bytes()
        return files

    def _generated_files(
        self,
        manifest: GeneratedAppManifest,
        report: ManifestValidationReport,
        runtime: GeneratedRuntimeConfig,
    ) -> dict[PurePosixPath, bytes]:
        project = manifest.project.model_dump(mode="json", exclude_none=True)
        layout = manifest.layout.model_dump(mode="json", exclude_none=True)
        routes = [
            route.model_dump(mode="json", exclude_none=True) for route in manifest.runtime.routes
        ]
        app_data = manifest.appData.model_dump(mode="json", exclude_none=True)
        # `database` is nullable but not optional in the generated app-data
        # contract, so keep the key present when the project has no database.
        app_data.setdefault("database", None)
        return {
            PurePosixPath("src/generated/project.ts"): _typed_typescript_constant(
                "project",
                "RuntimeProject",
                "../runtime/types",
                project,
            ),
            PurePosixPath("src/generated/layout.ts"): _typed_typescript_constant(
                "layout",
                "GeneratedLayout",
                "../runtime/types",
                layout,
            ),
            PurePosixPath("src/generated/routes.ts"): _typed_typescript_constant(
                "routes",
                "GeneratedRoute[]",
                "../runtime/types",
                routes,
            ),
            PurePosixPath("src/generated/runtime.ts"): _typescript_constant(
                "runtimeConfig", {"appId": runtime.app_id}
            ),
            PurePosixPath("src/generated/appData.ts"): _typed_typescript_constant(
                "appData",
                "GeneratedAppData",
                "../runtime/types",
                app_data,
            ),
            PurePosixPath("README.md"): _readme(manifest).encode("utf-8"),
            PurePosixPath("UNSUPPORTED_FEATURES.md"): _unsupported_features(report).encode("utf-8"),
        }

    def _validate_files(self, files: dict[PurePosixPath, bytes]) -> None:
        if len(files) > self._max_files:
            raise InvalidManifestError(
                details={
                    "issues": [
                        {
                            "path": "archive",
                            "message": "Generated project exceeds the configured file-count limit.",
                        }
                    ],
                    "issueCount": 1,
                }
            )
        source_size = 0
        for path, content in files.items():
            _validate_archive_path(path)
            source_size += len(content)
        if source_size > self._max_source_bytes:
            raise InvalidManifestError(
                details={
                    "issues": [
                        {
                            "path": "archive",
                            "message": "Generated source exceeds the configured size limit.",
                        }
                    ],
                    "issueCount": 1,
                }
            )

    def _create_archive(self, files: dict[PurePosixPath, bytes]) -> bytes:
        output = io.BytesIO()
        with zipfile.ZipFile(
            output,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
        ) as archive:
            for relative in sorted(files, key=str):
                archive_path = _ARCHIVE_ROOT / relative
                _validate_archive_path(archive_path)
                info = zipfile.ZipInfo(str(archive_path), date_time=_ZIP_TIMESTAMP)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.flag_bits = 0x800
                archive.writestr(info, files[relative], compresslevel=9)
        return output.getvalue()


def _canonical_json(value: Any) -> str:
    rendered = json.dumps(
        value,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        separators=(",", ": "),
    )
    # Keep generated modules safe for tooling that still treats these Unicode
    # separators as source boundaries.
    return rendered.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _typescript_constant(name: str, value: Any) -> bytes:
    source = (
        "// Generated by Novy. Edit with care.\n"
        f"export const {name} = {_canonical_json(value)} as const;\n"
    )
    return source.encode("utf-8")


def _typed_typescript_constant(
    name: str,
    type_name: str,
    import_path: str,
    value: Any,
) -> bytes:
    source = (
        f'import type {{ {type_name.removesuffix("[]")} }} from "{import_path}";\n\n'
        f"// Generated by Novy. Edit with care.\n"
        f"export const {name}: {type_name} = {_canonical_json(value)};\n"
    )
    return source.encode("utf-8")


def _readme(manifest: GeneratedAppManifest) -> str:
    return f"""# {manifest.project.name}

This editable React/Vite project was generated by Novy from manifest v2,
Project schema v13/v14, and generated layout v2.

## Run locally

```bash
npm ci
npm run dev
```

## Verify and build

```bash
npm run typecheck
npm run build
```

The production files are written to `dist/`. Configure your static host to
serve `index.html` as the fallback for unknown paths so direct loading of
React Router routes works.

## Generated boundaries

- `src/generated/project.ts` contains the project document and workflow metadata.
- `src/generated/layout.ts` contains the validated static layout.
- `src/generated/routes.ts` contains the route table.
- `src/generated/runtime.ts` identifies the immutable backend app version.
- `src/runtime/` contains the editable renderer, graph executor, and runtime API client.
- Browser actions execute locally. Declared CRUD, email, and Computer Vision actions are resolved by
  ID by Novy. Camera captures remain in-memory blobs and use challenged multipart requests.

Set `VITE_NOVY_RUNTIME_BASE_URL` to the public Novy backend origin before building for a separate
host. Leave it empty only when the generated app and `/runtime/v1` share an origin.

See `UNSUPPORTED_FEATURES.md` before publishing this app.
"""


def _unsupported_features(report: ManifestValidationReport) -> str:
    lines = [
        "# Unsupported and deferred features",
        "",
        "This export executes supported browser workflows and calls the Novy runtime for declared ",
        "CRUD, email, and Computer Vision actions. No unsupported action reports success and no "
        "builder session or provider secret is bundled.",
        "",
    ]
    if report.has_logic:
        lines.extend(
            [
                "## Exported workflow metadata",
                "",
                "The project contains workflow graphs. Supported client nodes execute in ",
                "`src/runtime/logic.ts`; protected actions are resolved from the immutable app "
                "version.",
                "",
            ]
        )
    if report.action_types:
        lines.extend(["Action types present in this project:", ""])
        lines.extend(f"- `{action_type}`" for action_type in report.action_types)
        lines.append("")
    if report.collection_list_view_ids:
        lines.extend(
            [
                "## Collection-backed lists",
                "",
                "Manifest v2 excludes records. Collection-backed ListViews load canonical records ",
                "from `/runtime/v1` and render their configured empty state when no records exist.",
                "",
            ]
        )
    if report.warnings:
        lines.extend(["## Validation warnings", ""])
        lines.extend(f"- {warning}" for warning in report.warnings)
        lines.append("")
    lines.extend(
        [
            "## Always deferred in this static export",
            "",
            "- Production biometric processing until the backend has an explicitly selected "
            "provider",
            "- Deployment-provider orchestration",
            "",
        ]
    )
    return "\n".join(lines)


def _validate_archive_path(path: PurePosixPath) -> None:
    if path.is_absolute() or not path.parts:
        raise GenerationFailedError("Generated archive contains an unsafe path.")
    for part in path.parts:
        if part in {"", ".", ".."} or not _SAFE_SEGMENT.fullmatch(part):
            raise GenerationFailedError("Generated archive contains an unsafe path.")


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return (slug or "novy-project")[:80].rstrip("-") or "novy-project"
