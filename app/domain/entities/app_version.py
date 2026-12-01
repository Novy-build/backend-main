"""Immutable generated-application version entity."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

LIVE_DATA_SCOPE = "live"
PREVIEW_DATA_SCOPE = "preview"
DATA_SCOPES = (LIVE_DATA_SCOPE, PREVIEW_DATA_SCOPE)


@dataclass(frozen=True, slots=True)
class AppVersion:
    id: str
    owner_id: UUID
    project_id: str
    manifest: dict[str, Any]
    created_at: datetime
    data_scope: str = LIVE_DATA_SCOPE
