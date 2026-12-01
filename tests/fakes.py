"""Deterministic test doubles for external services."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.ports.auth_provider import (
    AuthIdentity,
    ProviderRegistration,
    ProviderSession,
)
from app.domain.entities.profile import Profile, ProfileStatus
from app.domain.errors import (
    EmailAlreadyRegisteredError,
    EmailNotConfirmedError,
    InvalidAccessTokenError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
)


@dataclass
class FakeAccount:
    identity: AuthIdentity
    password: str
    confirmed: bool = True


class FakeAuthProvider:
    def __init__(self, *, auto_confirm: bool = True) -> None:
        self.auto_confirm = auto_confirm
        self.accounts: dict[str, FakeAccount] = {}
        self.access_tokens: dict[str, AuthIdentity] = {}
        self.refresh_tokens: dict[str, AuthIdentity] = {}
        self.register_calls = 0
        self.login_calls = 0
        self.refresh_calls = 0
        self.logout_calls = 0
        self.get_user_calls = 0

    async def register(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
    ) -> ProviderRegistration:
        self.register_calls += 1
        normalized = email.strip().lower()
        if normalized in self.accounts:
            raise EmailAlreadyRegisteredError()
        identity = AuthIdentity(id=uuid4(), email=normalized, display_name=display_name.strip())
        self.accounts[normalized] = FakeAccount(
            identity=identity,
            password=password,
            confirmed=self.auto_confirm,
        )
        if not self.auto_confirm:
            return ProviderRegistration(identity=identity, session=None)
        return ProviderRegistration(identity=identity, session=self._issue(identity))

    async def login(self, *, email: str, password: str) -> ProviderSession:
        self.login_calls += 1
        account = self.accounts.get(email.strip().lower())
        if account is None or account.password != password:
            raise InvalidCredentialsError()
        if not account.confirmed:
            raise EmailNotConfirmedError()
        return self._issue(account.identity)

    async def refresh(self, *, refresh_token: str) -> ProviderSession:
        self.refresh_calls += 1
        identity = self.refresh_tokens.pop(refresh_token, None)
        if identity is None:
            raise InvalidRefreshTokenError()
        return self._issue(identity)

    async def get_user(self, *, access_token: str) -> AuthIdentity:
        self.get_user_calls += 1
        identity = self.access_tokens.get(access_token)
        if identity is None:
            raise InvalidAccessTokenError()
        return identity

    async def logout(self, *, access_token: str) -> None:
        self.logout_calls += 1
        if access_token not in self.access_tokens:
            raise InvalidAccessTokenError()
        self.access_tokens.pop(access_token, None)

    async def aclose(self) -> None:
        return None

    def expire_all_access_tokens(self) -> None:
        self.access_tokens.clear()

    def add_account(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
        confirmed: bool = True,
        user_id: UUID | None = None,
    ) -> AuthIdentity:
        identity = AuthIdentity(
            id=user_id or uuid4(),
            email=email.strip().lower(),
            display_name=display_name,
        )
        self.accounts[identity.email] = FakeAccount(
            identity=identity,
            password=password,
            confirmed=confirmed,
        )
        return identity

    def _issue(self, identity: AuthIdentity) -> ProviderSession:
        access_token = f"access-{uuid4().hex}"
        refresh_token = f"refresh-{uuid4().hex}"
        self.access_tokens[access_token] = identity
        self.refresh_tokens[refresh_token] = identity
        return ProviderSession(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=3600,
            identity=identity,
        )


class InMemoryProfileRepository:
    def __init__(self) -> None:
        self.profiles: dict[UUID, Profile] = {}
        self.read_count = 0
        self.write_count = 0

    async def get_by_user_id(self, user_id: UUID) -> Profile | None:
        self.read_count += 1
        return self.profiles.get(user_id)

    async def upsert(
        self,
        *,
        user_id: UUID,
        display_name: str,
        email: str,
    ) -> Profile:
        self.write_count += 1
        now = datetime.now(UTC)
        existing = self.profiles.get(user_id)
        profile = Profile(
            user_id=user_id,
            display_name=display_name,
            email=email,
            status=existing.status if existing else ProfileStatus.ACTIVE,
            created_at=existing.created_at if existing else now,
            updated_at=now,
        )
        self.profiles[user_id] = profile
        return profile

    async def update_display_name(self, user_id: UUID, display_name: str) -> Profile | None:
        existing = self.profiles.get(user_id)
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
        self.profiles[user_id] = updated
        return updated
