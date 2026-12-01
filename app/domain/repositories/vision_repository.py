"""Persistence boundary for runtime identity and biometric metadata."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.domain.entities.vision import (
    BiometricConsent,
    BiometricCredential,
    RuntimeSession,
    RuntimeUser,
    VisionChallenge,
)


class VisionRepository(Protocol):
    async def get_or_create_user(self, user: RuntimeUser) -> RuntimeUser: ...

    async def get_user_by_email(self, project_id: str, email: str) -> RuntimeUser | None: ...

    async def get_user(self, project_id: str, user_id: str) -> RuntimeUser | None: ...

    async def create_login_code(
        self,
        *,
        code_id: str,
        user_id: str,
        code_hash: str,
        expires_at: datetime,
        created_at: datetime,
    ) -> None: ...

    async def consume_login_code(
        self,
        *,
        user_id: str,
        code_hash: str,
        now: datetime,
    ) -> bool: ...

    async def create_session(self, session: RuntimeSession) -> RuntimeSession: ...

    async def get_session(self, token_hash: str, now: datetime) -> RuntimeSession | None: ...

    async def revoke_session(self, token_hash: str, now: datetime) -> None: ...

    async def create_challenge(self, challenge: VisionChallenge) -> VisionChallenge: ...

    async def consume_challenge(
        self,
        *,
        challenge_id: str,
        app_version_id: str,
        action_id: str,
        now: datetime,
    ) -> VisionChallenge | None: ...

    async def get_credential(self, project_id: str, user_id: str) -> BiometricCredential | None: ...

    async def get_credential_by_id(
        self, project_id: str, credential_id: str
    ) -> BiometricCredential | None: ...

    async def save_credential(self, credential: BiometricCredential) -> BiometricCredential: ...

    async def record_consent(self, consent: BiometricConsent) -> BiometricConsent: ...

    async def revoke_credential(self, project_id: str, user_id: str, now: datetime) -> None: ...
