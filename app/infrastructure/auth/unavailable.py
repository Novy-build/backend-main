"""Placeholder provider used when Supabase is not configured."""

from __future__ import annotations

from app.application.ports.auth_provider import AuthIdentity, ProviderRegistration, ProviderSession
from app.domain.errors import AuthNotConfiguredError


class UnavailableAuthProvider:
    async def register(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
    ) -> ProviderRegistration:
        raise AuthNotConfiguredError()

    async def login(self, *, email: str, password: str) -> ProviderSession:
        raise AuthNotConfiguredError()

    async def refresh(self, *, refresh_token: str) -> ProviderSession:
        raise AuthNotConfiguredError()

    async def get_user(self, *, access_token: str) -> AuthIdentity:
        raise AuthNotConfiguredError()

    async def logout(self, *, access_token: str) -> None:
        raise AuthNotConfiguredError()

    async def aclose(self) -> None:
        return None
