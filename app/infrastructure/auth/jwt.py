"""Offline verification of Supabase access tokens against the project JWKS.

Supabase publishes the public keys that sign access tokens at
``/auth/v1/.well-known/jwks.json``. Verifying the token locally removes a
network round trip from every authenticated request, which matters when the
identity provider and the database sit in a different region than the caller.

Verification is deliberately strict: the signature must match a published key,
the token must not be expired, and the issuer and audience must belong to this
project. Anything else returns ``None`` so the caller falls back to the
provider instead of trusting unverified claims.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
from uuid import UUID

import httpx
import jwt
from jwt import PyJWKSet

from app.application.ports.auth_provider import AuthIdentity
from app.domain.errors import AuthProviderUnavailableError

_JWKS_PATH = "/.well-known/jwks.json"
_DEFAULT_AUDIENCE = "authenticated"
_DEFAULT_ISSUER_SUFFIX = "/auth/v1"

# Only asymmetric signature algorithms are accepted. Symmetric algorithms would
# require the signing secret, and "none" would accept unsigned tokens.
_ALLOWED_ALGORITHMS = frozenset({"ES256", "ES384", "ES512", "RS256", "RS384", "RS512"})

_DISPLAY_NAME_KEYS = ("display_name", "full_name", "name")


class SupabaseJwtVerifier:
    """Verify Supabase access tokens locally using the project JWKS."""

    def __init__(
        self,
        *,
        url: str,
        api_key: str,
        timeout_seconds: float = 10.0,
        jwks_cache_ttl_seconds: float = 3600.0,
        audience: str = _DEFAULT_AUDIENCE,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._url = url.rstrip("/")
        self._audience = audience
        self._issuer = f"{self._url}{_DEFAULT_ISSUER_SUFFIX}"
        self._jwks_cache_ttl_seconds = max(0.0, jwks_cache_ttl_seconds)
        self._keys: dict[str, jwt.PyJWK] = {}
        self._keys_fetched_at = 0.0
        self._lock = asyncio.Lock()
        self._client = httpx.AsyncClient(
            base_url=f"{self._url}/auth/v1",
            timeout=httpx.Timeout(timeout_seconds),
            headers={"apikey": api_key, "Accept": "application/json"},
            transport=transport,
        )

    async def verify(self, access_token: str) -> AuthIdentity | None:
        """Return the identity carried by the token, or ``None``.

        ``None`` means the token could not be verified here. The caller must
        then ask the provider rather than assuming the token is valid.
        """
        try:
            header = jwt.get_unverified_header(access_token)
        except jwt.PyJWTError:
            return None

        key = await self._key_for(header.get("kid"))
        if key is None:
            return None

        try:
            claims = jwt.decode(
                access_token,
                key=key.key,
                algorithms=[key.algorithm_name],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
            )
        except jwt.PyJWTError:
            return None

        return identity_from_claims(claims)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _key_for(self, key_id: str | None) -> jwt.PyJWK | None:
        """Find the signing key, refreshing the cache when the id is unknown."""
        async with self._lock:
            keys = await self._keys_locked(force_refresh=False)
            if key_id is not None:
                match = keys.get(key_id)
                if match is not None:
                    return match
                # An unknown key id usually means the provider rotated its
                # signing keys, so refresh once before giving up.
                keys = await self._keys_locked(force_refresh=True)
                return keys.get(key_id)

            # A token without a key id is only accepted when the project
            # publishes exactly one signing key.
            keys = await self._keys_locked(force_refresh=True)
            if len(keys) == 1:
                return next(iter(keys.values()))
            return None

    async def _keys_locked(self, *, force_refresh: bool) -> dict[str, jwt.PyJWK]:
        now = time.monotonic()
        if (
            not force_refresh
            and self._keys
            and (now - self._keys_fetched_at) <= self._jwks_cache_ttl_seconds
        ):
            return self._keys

        try:
            response = await self._client.get(_JWKS_PATH)
        except httpx.HTTPError:
            raise AuthProviderUnavailableError() from None
        if response.status_code >= 400:
            raise AuthProviderUnavailableError()

        try:
            key_set = PyJWKSet.from_dict(response.json())
        except Exception:
            raise AuthProviderUnavailableError() from None

        keys: dict[str, jwt.PyJWK] = {}
        for candidate in key_set.keys:
            if candidate.algorithm_name not in _ALLOWED_ALGORITHMS:
                continue
            if not candidate.key_id:
                continue
            keys[candidate.key_id] = candidate

        if not keys:
            raise AuthProviderUnavailableError()

        self._keys = keys
        self._keys_fetched_at = now
        return keys


def identity_from_claims(claims: dict[str, Any]) -> AuthIdentity | None:
    """Build an identity from verified token claims."""
    raw_id = claims.get("sub")
    email = claims.get("email")
    if not isinstance(raw_id, str) or not isinstance(email, str) or not email.strip():
        return None
    try:
        user_id = UUID(raw_id)
    except ValueError:
        return None

    display_name: str | None = None
    metadata = claims.get("user_metadata")
    if isinstance(metadata, dict):
        for key in _DISPLAY_NAME_KEYS:
            value = metadata.get(key)
            if isinstance(value, str) and value.strip():
                display_name = value.strip()
                break

    return AuthIdentity(id=user_id, email=email.strip().lower(), display_name=display_name)
