"""Prepare immutable app versions for real editor runtime previews."""

from __future__ import annotations

import hashlib
from uuid import UUID

from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import ManifestLimits, validate_manifest
from app.application.use_cases.app_versions import AppVersionService
from app.domain.entities.app_version import LIVE_DATA_SCOPE, PREVIEW_DATA_SCOPE
from app.domain.errors import ProjectNotFoundError
from app.domain.repositories.app_data_repository import AppDataRepository
from app.domain.repositories.project_repository import ProjectRepository


class RuntimePreviewService:
    def __init__(
        self,
        *,
        projects: ProjectRepository,
        app_versions: AppVersionService,
        app_data: AppDataRepository,
        limits: ManifestLimits,
        max_seed_records: int = 5000,
    ) -> None:
        self._projects = projects
        self._app_versions = app_versions
        self._app_data = app_data
        self._limits = limits
        self._max_seed_records = max_seed_records

    async def prepare(self, owner_id: UUID, manifest: GeneratedAppManifest) -> str:
        project = await self._projects.get(manifest.project.id, owner_id)
        if project is None:
            raise ProjectNotFoundError()
        isolated = _with_preview_vector_namespace(owner_id, manifest)
        validate_manifest(isolated, self._limits)
        version, _ = await self._app_versions.create(
            owner_id,
            isolated,
            data_scope=PREVIEW_DATA_SCOPE,
        )
        await self._app_data.copy_records_to_scope(
            version.project_id,
            owner_id,
            source_scope=LIVE_DATA_SCOPE,
            target_scope=PREVIEW_DATA_SCOPE,
            limit=self._max_seed_records,
        )
        return version.id

    async def reset_data(self, owner_id: UUID, project_id: str) -> int:
        project = await self._projects.get(project_id, owner_id)
        if project is None:
            raise ProjectNotFoundError()
        return await self._app_data.clear_records_scope(
            project_id,
            owner_id,
            scope=PREVIEW_DATA_SCOPE,
        )


def _with_preview_vector_namespace(
    owner_id: UUID,
    manifest: GeneratedAppManifest,
) -> GeneratedAppManifest:
    payload = manifest.model_dump(mode="json", exclude_none=True)
    digest = hashlib.sha256(f"{owner_id}:{manifest.project.id}".encode()).hexdigest()[:24]
    namespace = f"novy-preview-{digest}"
    for screen in payload["project"]["screens"]:
        for graph in screen["logicGraphs"]:
            for node in graph["nodes"]:
                action = node.get("payload") if node.get("kind") == "action" else None
                if isinstance(action, dict) and action.get("type") in {
                    "vector-store",
                    "vector-upsert",
                    "vector-delete",
                    "vector-retrieve",
                }:
                    action["namespace"] = namespace
    return GeneratedAppManifest.model_validate(payload)
