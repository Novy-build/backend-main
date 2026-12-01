"""Authentication use cases.

Supabase owns credentials. This service synchronizes a local profile and
returns provider sessions; cookie transport is a presentation concern.
"""

from __future__ import annotations

import hashlib
import re
from time import monotonic
from uuid import UUID

from app.application.dto.auth import (
    AuthResult,
    AuthSession,
    LoginCommand,
    RegisterCommand,
    RegistrationResult,
    SessionResult,
)
from app.application.ports.auth_provider import (
    AccessTokenVerifier,
    AuthIdentity,
    AuthProvider,
    ProviderSession,
)
from app.domain.entities.profile import Profile, ProfileStatus
from app.domain.errors import (
    AuthProviderUnavailableError,
    ForbiddenError,
    InvalidAccessTokenError,
    InvalidSessionError,
)
from app.domain.repositories.profile_repository import ProfileRepository

_EMAIL_LOCAL_PART = re.compile(r"^[^@]+")
_MAX_DISPLAY_NAME_LENGTH = 120
_MAX_CACHED_SESSIONS = 512


class AuthService:
    def __init__(
        self,
        *,
        auth_provider: AuthProvider,
        profiles: ProfileRepository,
        profile_cache_ttl_seconds: float = 60.0,
        token_verifier: AccessTokenVerifier | None = None,
        session_cache_ttl_seconds: float = 60.0,
    ) -> None:
        self._auth_provider = auth_provider
        self._profiles = profiles
        self._profile_cache_ttl_seconds = max(0.0, profile_cache_ttl_seconds)
        self._profile_cache: dict[UUID, tuple[float, Profile]] = {}
        self._token_verifier = token_verifier
        self._session_cache_ttl_seconds = max(0.0, session_cache_ttl_seconds)
        self._session_cache: dict[str, tuple[float, AuthIdentity]] = {}

    async def register(self, command: RegisterCommand) -> RegistrationResult:
        registration = await self._auth_provider.register(
            email=command.email,
            password=command.password,
            display_name=command.display_name,
        )
        profile = await self._sync_profile(registration.identity)
        session = self._to_session(registration.session)
        return RegistrationResult(
            user=profile.to_user(),
            session=session,
            requires_email_confirmation=session is None,
        )

    async def login(self, command: LoginCommand) -> AuthResult:
        provider_session = await self._auth_provider.login(
            email=command.email,
            password=command.password,
        )
        profile = await self._sync_profile(provider_session.identity)
        return AuthResult(
            user=profile.to_user(),
            session=self._require_session(provider_session),
        )

    async def get_session(
        self,
        *,
        access_token: str | None,
        refresh_token: str | None,
    ) -> SessionResult:
        if access_token:
            identity = await self._resolve_identity(access_token)
            if identity is not None:
                cached = await self._cached_profile(identity.id)
                if cached is not None:
                    return SessionResult(user=cached.to_user(), session=None)
                profile = await self._sync_profile(identity)
                return SessionResult(user=profile.to_user(), session=None)

        if not refresh_token:
            raise InvalidSessionError()

        provider_session = await self._auth_provider.refresh(refresh_token=refresh_token)
        profile = await self._sync_profile(provider_session.identity)
        return SessionResult(
            user=profile.to_user(),
            session=self._require_session(provider_session),
        )

    async def refresh(self, *, refresh_token: str) -> AuthResult:
        provider_session = await self._auth_provider.refresh(refresh_token=refresh_token)
        profile = await self._sync_profile(provider_session.identity)
        return AuthResult(
            user=profile.to_user(),
            session=self._require_session(provider_session),
        )

    async def logout(self, *, access_token: str | None) -> None:
        if access_token:
            self._session_cache.pop(_session_cache_key(access_token), None)
        if not access_token:
            return
        try:
            await self._auth_provider.logout(access_token=access_token)
        except (InvalidAccessTokenError, AuthProviderUnavailableError):
            # Local cookies are cleared regardless; an unreachable provider must
            # not keep the browser in a half-signed-in state.
            return

    async def _resolve_identity(self, access_token: str) -> AuthIdentity | None:
        """Identify the caller without a network round trip when possible.

        The token is verified offline against the provider's published keys.
        Only when that fails does the provider get involved, and the provider
        answer is cached briefly so repeated failures cost one request per
        token rather than one per request.
        """
        if self._token_verifier is not None:
            try:
                verified = await self._token_verifier.verify(access_token)
            except AuthProviderUnavailableError:
                verified = None
            if verified is not None:
                return verified

        return await self._cached_provider_identity(access_token)

    async def _cached_provider_identity(self, access_token: str) -> AuthIdentity | None:
        """Ask the provider, reusing a recent answer for the same token."""
        key = _session_cache_key(access_token)
        cached = self._session_cache.get(key)
        if cached is not None:
            stored_at, identity = cached
            if (monotonic() - stored_at) <= self._session_cache_ttl_seconds:
                return identity
            self._session_cache.pop(key, None)

        try:
            identity = await self._auth_provider.get_user(access_token=access_token)
        except InvalidAccessTokenError:
            return None

        if self._session_cache_ttl_seconds > 0:
            self._prune_session_cache()
            self._session_cache[key] = (monotonic(), identity)
        return identity

    def _prune_session_cache(self) -> None:
        if len(self._session_cache) < _MAX_CACHED_SESSIONS:
            return
        expiry = monotonic() - self._session_cache_ttl_seconds
        for cache_key, (stored_at, _) in list(self._session_cache.items()):
            if stored_at <= expiry:
                self._session_cache.pop(cache_key, None)
        if len(self._session_cache) >= _MAX_CACHED_SESSIONS:
            # The cache is still full of live entries; drop the oldest ones so
            # a burst of new tokens cannot grow it without bound.
            for cache_key in list(self._session_cache)[: len(self._session_cache) // 2]:
                self._session_cache.pop(cache_key, None)

    async def _sync_profile(self, identity: AuthIdentity) -> Profile:
        existing = await self._profiles.get_by_user_id(identity.id)
        if existing is not None and existing.status is ProfileStatus.DISABLED:
            raise ForbiddenError("This account is disabled.")

        existing_name = existing.display_name if existing else None
        display_name = self._resolve_display_name(identity, existing_name)
        email = identity.email.strip().lower()
        if (
            existing is not None
            and existing.display_name == display_name
            and existing.email == email
        ):
            # Nothing changed, so avoid a pointless write round trip.
            self._cache_profile(existing)
            return existing
        profile = await self._profiles.upsert(
            user_id=identity.id,
            display_name=display_name,
            email=email,
        )
        self._cache_profile(profile)
        return profile

    async def _cached_profile(self, user_id: UUID) -> Profile | None:
        """Return a recently seen profile without a database round trip.

        The cache shortens the window in which a newly disabled account is
        still accepted, but only by the configured time-to-live. Set the
        time-to-live to zero to check the stored profile on every request.
        """
        if self._profile_cache_ttl_seconds <= 0:
            return None
        cached = self._profile_cache.get(user_id)
        if cached is None:
            return None
        stored_at, profile = cached
        if profile.status is ProfileStatus.DISABLED:
            raise ForbiddenError("This account is disabled.")
        if (monotonic() - stored_at) > self._profile_cache_ttl_seconds:
            self._profile_cache.pop(user_id, None)
            return None
        return profile

    def _cache_profile(self, profile: Profile) -> None:
        if self._profile_cache_ttl_seconds <= 0:
            return
        self._profile_cache[profile.user_id] = (monotonic(), profile)

    @staticmethod
    def _resolve_display_name(identity: AuthIdentity, existing: str | None) -> str:
        candidate = (identity.display_name or "").strip()
        if candidate:
            return candidate[:_MAX_DISPLAY_NAME_LENGTH]
        if existing:
            return existing
        local_part = _EMAIL_LOCAL_PART.match(identity.email.strip())
        return (local_part.group(0) if local_part else "Builder")[:_MAX_DISPLAY_NAME_LENGTH]

    @staticmethod
    def _to_session(provider_session: ProviderSession | None) -> AuthSession | None:
        if provider_session is None:
            return None
        return AuthSession(
            access_token=provider_session.access_token,
            refresh_token=provider_session.refresh_token,
            expires_in=provider_session.expires_in,
        )

    def _require_session(self, provider_session: ProviderSession) -> AuthSession:
        session = self._to_session(provider_session)
        if session is None:  # pragma: no cover - defensive
            raise AuthProviderUnavailableError()
        return session


def _session_cache_key(access_token: str) -> str:
    """Key a cached session by a digest so raw tokens are never retained."""
    return hashlib.sha256(access_token.encode("utf-8")).hexdigest()
