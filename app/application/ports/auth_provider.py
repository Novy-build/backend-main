"""Identity-provider contract used by authentication use cases."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AuthIdentity:
    id: UUID
    email: str
    display_name: str | None = None


@dataclass(frozen=True, slots=True)
class ProviderSession:
    access_token: str
    refresh_token: str
    expires_in: int
    identity: AuthIdentity


@dataclass(frozen=True, slots=True)
class ProviderRegistration:
    identity: AuthIdentity
    session: ProviderSession | None


class AccessTokenVerifier(Protocol):
    """Offline verification of provider-issued access tokens.

    Implementations validate the token signature and expiry against the
    provider's published keys and return the identity the token carries.
    A token that cannot be verified must not be trusted: implementations
    return ``None`` so the caller can fall back to the provider.

    Implementations must never log token contents.
    """

    async def verify(self, access_token: str) -> AuthIdentity | None: ...

    async def aclose(self) -> None: ...


class AuthProvider(Protocol):
    """Adapter around the external identity provider.

    Implementations must never log credentials or token contents.
    """

    async def register(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
    ) -> ProviderRegistration: ...

    async def login(self, *, email: str, password: str) -> ProviderSession: ...

    async def refresh(self, *, refresh_token: str) -> ProviderSession: ...

    async def get_user(self, *, access_token: str) -> AuthIdentity: ...

    async def logout(self, *, access_token: str) -> None: ...

    async def aclose(self) -> None: ...
