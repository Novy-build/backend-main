"""Builder identity exposed to API clients."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class User:
    """Authenticated builder profile.

    The shape maps directly to the frontend `User` entity:
    `{ id, displayName, email }`.
    """

    id: UUID
    display_name: str
    email: str
