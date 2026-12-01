"""Profile persistence contract."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.domain.entities.profile import Profile


class ProfileRepository(Protocol):
    async def get_by_user_id(self, user_id: UUID) -> Profile | None: ...

    async def upsert(
        self,
        *,
        user_id: UUID,
        display_name: str,
        email: str,
    ) -> Profile: ...

    async def update_display_name(self, user_id: UUID, display_name: str) -> Profile | None: ...
