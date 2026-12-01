from __future__ import annotations

from uuid import UUID

import pytest
from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.use_cases.app_versions import AppVersionService
from app.infrastructure.persistence.in_memory_app_versions import InMemoryAppVersionRepository

from tests.manifest_fixtures import blank_manifest


@pytest.mark.unit
async def test_app_versions_are_content_addressed_and_ignore_export_clock() -> None:
    service = AppVersionService(InMemoryAppVersionRepository())
    owner_id = UUID("00000000-0000-0000-0000-000000000050")
    first_payload = blank_manifest()
    second_payload = blank_manifest()
    second_payload["generatedAt"] = "2026-11-11T23:59:00Z"

    first, first_manifest = await service.create(
        owner_id, GeneratedAppManifest.model_validate(first_payload)
    )
    second, second_manifest = await service.create(
        owner_id, GeneratedAppManifest.model_validate(second_payload)
    )

    assert first.id == second.id
    assert first.id.startswith("app_")
    assert first_manifest.generatedAt == first_manifest.project.updatedAt
    assert second_manifest.generatedAt == second_manifest.project.updatedAt


@pytest.mark.unit
async def test_app_version_identity_is_scoped_to_the_builder() -> None:
    service = AppVersionService(InMemoryAppVersionRepository())
    manifest = GeneratedAppManifest.model_validate(blank_manifest())

    first, _ = await service.create(UUID("00000000-0000-0000-0000-000000000051"), manifest)
    second, _ = await service.create(UUID("00000000-0000-0000-0000-000000000052"), manifest)

    assert first.id != second.id
