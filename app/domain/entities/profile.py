"""Persisted builder profile."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.domain.entities.user import User


class ProfileStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class Profile:
    user_id: UUID
    display_name: str
    email: str
    status: ProfileStatus
    created_at: datetime
    updated_at: datetime

    def to_user(self) -> User:
        return User(id=self.user_id, display_name=self.display_name, email=self.email)
