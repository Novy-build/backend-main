"""Creation of content-addressed immutable generated-app versions."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID

from app.application.contracts.generated_app import GeneratedAppManifest
from app.domain.entities.app_version import LIVE_DATA_SCOPE, AppVersion
from app.domain.repositories.app_version_repository import AppVersionRepository


class AppVersionService:
    def __init__(self, repository: AppVersionRepository) -> None:
        self._repository = repository

    async def create(
        self,
        owner_id: UUID,
        manifest: GeneratedAppManifest,
        *,
        data_scope: str = LIVE_DATA_SCOPE,
    ) -> tuple[AppVersion, GeneratedAppManifest]:
        payload = manifest.model_dump(mode="json", exclude_none=True)
        # Export timestamps are request metadata, not application semantics. Pin
        # them to the saved project revision so equivalent versions have one ID.
        payload["generatedAt"] = manifest.project.updatedAt.isoformat()
        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        # The data scope participates in the content hash so an identical
        # manifest prepared for the editor sandbox can never reuse a published
        # version (or the other way around).
        digest = hashlib.sha256(f"{owner_id}:{data_scope}:{canonical}".encode()).hexdigest()
        normalized = GeneratedAppManifest.model_validate(payload)
        version = AppVersion(
            id=f"app_{digest}",
            owner_id=owner_id,
            project_id=normalized.project.id,
            manifest=payload,
            created_at=datetime.now(UTC),
            data_scope=data_scope,
        )
        return await self._repository.create(version), normalized
