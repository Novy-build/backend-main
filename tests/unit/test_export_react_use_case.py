from __future__ import annotations

import time
from uuid import UUID

import pytest
from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import ManifestLimits, ManifestValidationReport
from app.application.ports.project_generator import (
    GeneratedArchive,
    GeneratedRuntimeConfig,
)
from app.application.use_cases.app_versions import AppVersionService
from app.application.use_cases.export_react import ExportReactProjectUseCase
from app.domain.errors import GenerationTimeoutError
from app.infrastructure.persistence.in_memory_app_versions import InMemoryAppVersionRepository

from tests.manifest_fixtures import blank_manifest


class SlowGenerator:
    def generate(
        self,
        manifest: GeneratedAppManifest,
        report: ManifestValidationReport,
        runtime: GeneratedRuntimeConfig,
    ) -> GeneratedArchive:
        del manifest, report, runtime
        time.sleep(0.02)
        return GeneratedArchive(filename="late.zip", content=b"late", file_count=1)


@pytest.mark.unit
async def test_generation_timeout_uses_stable_error() -> None:
    use_case = ExportReactProjectUseCase(
        generator=SlowGenerator(),
        app_versions=AppVersionService(InMemoryAppVersionRepository()),
        limits=ManifestLimits(
            max_screens=50,
            max_routes=50,
            max_nodes=5_000,
            max_depth=30,
            max_graphs=500,
            max_logic_nodes=1_000,
            max_edges=2_000,
        ),
        timeout_seconds=0.001,
    )

    with pytest.raises(GenerationTimeoutError) as raised:
        await use_case.execute(
            UUID("00000000-0000-0000-0000-000000000001"),
            GeneratedAppManifest.model_validate(blank_manifest()),
        )

    assert raised.value.code == "generation_timeout"
