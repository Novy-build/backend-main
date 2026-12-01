"""Persistence boundary for immutable generated-application versions."""

from __future__ import annotations

from typing import Protocol

from app.domain.entities.app_version import AppVersion


class AppVersionRepository(Protocol):
    async def get(self, app_id: str) -> AppVersion | None: ...

    async def create(self, version: AppVersion) -> AppVersion: ...
