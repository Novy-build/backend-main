"""Persisted builder project aggregate."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Project:
    """One owner-scoped project document with optimistic-concurrency metadata.

    ``document`` is the canonical frontend ProjectDTO shape. It is stored as a
    versioned aggregate so the backend never has to relationalize components.
    """

    id: str
    owner_id: UUID
    name: str
    schema_version: int
    document: dict[str, Any]
    revision: int
    created_at: datetime
    updated_at: datetime
    project_type: Literal["app", "website"] = "app"
    deleted_at: datetime | None = None
    imported_at: datetime | None = None
