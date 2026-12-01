"""Development-only in-memory identity provider.

This adapter exists solely so the builder and source export can be exercised
before Supabase is configured. It deliberately ignores and never stores the
submitted password. Production configuration rejects this provider.
"""

from __future__ import annotations

import secrets
from uuid import uuid4

from app.application.ports.auth_provider import AuthIdentity, ProviderRegistration, ProviderSession
from app.domain.errors import (
    EmailAlreadyRegisteredError,
    InvalidAccessTokenError,
    InvalidRefreshTokenError,
)


class DummyAuthProvider:
    """Ephemeral development auth; all valid login credentials are accepted."""

    def __init__(self) -> None:
        self._accounts: dict[str, AuthIdentity] = {}
        self._access_tokens: dict[str, AuthIdentity] = {}
        self._refresh_tokens: dict[str, AuthIdentity] = {}

    async def register(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
    ) -> ProviderRegistration:
        del password
        normalized = email.strip().lower()
        if normalized in self._accounts:
            raise EmailAlreadyRegisteredError()
        identity = AuthIdentity(
            id=uuid4(),
            email=normalized,
            display_name=display_name.strip(),
        )
        self._accounts[normalized] = identity
        return ProviderRegistration(identity=identity, session=self._issue(identity))

    async def login(self, *, email: str, password: str) -> ProviderSession:
        del password
        normalized = email.strip().lower()
        identity = self._accounts.get(normalized)
        if identity is None:
            local_part = normalized.partition("@")[0].strip()
            identity = AuthIdentity(
                id=uuid4(),
                email=normalized,
                display_name=(local_part or "Builder").replace(".", " ").title(),
            )
            self._accounts[normalized] = identity
        return self._issue(identity)

    async def refresh(self, *, refresh_token: str) -> ProviderSession:
        identity = self._refresh_tokens.pop(refresh_token, None)
        if identity is None:
            raise InvalidRefreshTokenError()
        return self._issue(identity)

    async def get_user(self, *, access_token: str) -> AuthIdentity:
        identity = self._access_tokens.get(access_token)
        if identity is None:
            raise InvalidAccessTokenError()
        return identity

    async def logout(self, *, access_token: str) -> None:
        if self._access_tokens.pop(access_token, None) is None:
            raise InvalidAccessTokenError()

    async def aclose(self) -> None:
        self._accounts.clear()
        self._access_tokens.clear()
        self._refresh_tokens.clear()

    def _issue(self, identity: AuthIdentity) -> ProviderSession:
        access_token = f"dummy-access-{secrets.token_urlsafe(32)}"
        refresh_token = f"dummy-refresh-{secrets.token_urlsafe(32)}"
        self._access_tokens[access_token] = identity
        self._refresh_tokens[refresh_token] = identity
        return ProviderSession(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=3_600,
            identity=identity,
        )
