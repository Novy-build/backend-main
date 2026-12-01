"""Ephemeral runtime identity and biometric metadata for dummy mode."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from app.domain.entities.vision import (
    BiometricConsent,
    BiometricCredential,
    RuntimeSession,
    RuntimeUser,
    VisionChallenge,
)


class InMemoryVisionRepository:
    def __init__(self) -> None:
        self.users: dict[str, RuntimeUser] = {}
        self.codes: dict[str, tuple[str, str, datetime, datetime | None]] = {}
        self.sessions: dict[str, RuntimeSession] = {}
        self.revoked_sessions: set[str] = set()
        self.challenges: dict[str, VisionChallenge] = {}
        self.credentials: dict[tuple[str, str], BiometricCredential] = {}
        self.consents: list[BiometricConsent] = []

    async def get_or_create_user(self, user: RuntimeUser) -> RuntimeUser:
        existing = await self.get_user_by_email(user.project_id, user.email)
        if existing:
            return existing
        self.users[user.id] = user
        return user

    async def get_user_by_email(self, project_id: str, email: str) -> RuntimeUser | None:
        return next(
            (
                item
                for item in self.users.values()
                if item.project_id == project_id and item.email == email
            ),
            None,
        )

    async def get_user(self, project_id: str, user_id: str) -> RuntimeUser | None:
        user = self.users.get(user_id)
        return user if user and user.project_id == project_id else None

    async def create_login_code(
        self,
        *,
        code_id: str,
        user_id: str,
        code_hash: str,
        expires_at: datetime,
        created_at: datetime,
    ) -> None:
        del created_at
        self.codes[code_id] = (user_id, code_hash, expires_at, None)

    async def consume_login_code(self, *, user_id: str, code_hash: str, now: datetime) -> bool:
        for code_id, (
            candidate_user,
            candidate_hash,
            expires_at,
            consumed_at,
        ) in self.codes.items():
            if (
                candidate_user == user_id
                and candidate_hash == code_hash
                and expires_at > now
                and consumed_at is None
            ):
                self.codes[code_id] = (candidate_user, candidate_hash, expires_at, now)
                return True
        return False

    async def create_session(self, session: RuntimeSession) -> RuntimeSession:
        self.sessions[session.token_hash] = session
        return session

    async def get_session(self, token_hash: str, now: datetime) -> RuntimeSession | None:
        session = self.sessions.get(token_hash)
        if token_hash in self.revoked_sessions or session is None or session.expires_at <= now:
            return None
        return session

    async def revoke_session(self, token_hash: str, now: datetime) -> None:
        del now
        self.revoked_sessions.add(token_hash)

    async def create_challenge(self, challenge: VisionChallenge) -> VisionChallenge:
        self.challenges[challenge.id] = challenge
        return challenge

    async def consume_challenge(
        self, *, challenge_id: str, app_version_id: str, action_id: str, now: datetime
    ) -> VisionChallenge | None:
        challenge = self.challenges.get(challenge_id)
        if (
            challenge is None
            or challenge.app_version_id != app_version_id
            or challenge.action_id != action_id
            or challenge.expires_at <= now
            or challenge.consumed_at is not None
        ):
            return None
        consumed = replace(challenge, consumed_at=now)
        self.challenges[challenge_id] = consumed
        return consumed

    async def get_credential(self, project_id: str, user_id: str) -> BiometricCredential | None:
        credential = self.credentials.get((project_id, user_id))
        return credential if credential and credential.status == "active" else None

    async def get_credential_by_id(
        self, project_id: str, credential_id: str
    ) -> BiometricCredential | None:
        return next(
            (
                credential
                for credential in self.credentials.values()
                if credential.project_id == project_id
                and credential.id == credential_id
                and credential.status == "active"
            ),
            None,
        )

    async def save_credential(self, credential: BiometricCredential) -> BiometricCredential:
        self.credentials[(credential.project_id, credential.user_id)] = credential
        return credential

    async def record_consent(self, consent: BiometricConsent) -> BiometricConsent:
        self.consents.append(consent)
        return consent

    async def revoke_credential(self, project_id: str, user_id: str, now: datetime) -> None:
        credential = self.credentials.get((project_id, user_id))
        if credential:
            self.credentials[(project_id, user_id)] = replace(
                credential, provider_reference="revoked", status="revoked", revoked_at=now
            )
