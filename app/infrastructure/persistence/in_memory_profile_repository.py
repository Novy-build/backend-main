"""Ephemeral profile repository used only with development dummy auth."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from app.domain.entities.profile import Profile, ProfileStatus


class InMemoryProfileRepository:
    def __init__(self) -> None:
        self._profiles: dict[UUID, Profile] = {}

    async def get_by_user_id(self, user_id: UUID) -> Profile | None:
        return self._profiles.get(user_id)

    async def upsert(
        self,
        *,
        user_id: UUID,
        display_name: str,
        email: str,
    ) -> Profile:
        now = datetime.now(UTC)
        existing = self._profiles.get(user_id)
        profile = Profile(
            user_id=user_id,
            display_name=display_name,
            email=email,
            status=existing.status if existing else ProfileStatus.ACTIVE,
            created_at=existing.created_at if existing else now,
            updated_at=now,
        )
        self._profiles[user_id] = profile
        return profile

    async def update_display_name(self, user_id: UUID, display_name: str) -> Profile | None:
        existing = self._profiles.get(user_id)
        if existing is None:
            return None
        updated = Profile(
            user_id=existing.user_id,
            display_name=display_name,
            email=existing.email,
            status=existing.status,
            created_at=existing.created_at,
            updated_at=datetime.now(UTC),
        )
        self._profiles[user_id] = updated
        return updated
