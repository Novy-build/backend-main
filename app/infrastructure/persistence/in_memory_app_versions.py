"""Ephemeral app-version repository used by dummy authentication mode."""

from __future__ import annotations

from app.domain.entities.app_version import AppVersion


class InMemoryAppVersionRepository:
    def __init__(self) -> None:
        self._versions: dict[str, AppVersion] = {}

    async def get(self, app_id: str) -> AppVersion | None:
        return self._versions.get(app_id)

    async def create(self, version: AppVersion) -> AppVersion:
        return self._versions.setdefault(version.id, version)
