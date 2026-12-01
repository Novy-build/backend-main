"""Supabase Auth adapter using the official REST endpoints over httpx.

Only a public publishable key (or legacy anon key) is required. Credentials and
tokens are never logged and never included in raised error messages.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx

from app.application.ports.auth_provider import (
    AuthIdentity,
    ProviderRegistration,
    ProviderSession,
)
from app.domain.errors import (
    AuthProviderRateLimitedError,
    AuthProviderUnavailableError,
    EmailAlreadyRegisteredError,
    EmailNotConfirmedError,
    InvalidAccessTokenError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    ValidationError,
)

_DEFAULT_EXPIRES_IN = 3600
_MAX_ERROR_BODY_BYTES = 16_384


class SupabaseAuthProvider:
    def __init__(
        self,
        *,
        url: str,
        api_key: str,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=f"{url.rstrip('/')}/auth/v1",
            timeout=httpx.Timeout(timeout_seconds),
            headers={
                "apikey": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            transport=transport,
        )

    async def register(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
    ) -> ProviderRegistration:
        response = await self._request(
            "POST",
            "/signup",
            json={
                "email": email,
                "password": password,
                "data": {"display_name": display_name},
            },
        )
        if response.status_code >= 400:
            raise self._map_signup_error(response)

        body = self._json(response)
        if body.get("access_token"):
            session = self._parse_session(body)
            return ProviderRegistration(identity=session.identity, session=session)

        user_payload = body.get("user")
        if not isinstance(user_payload, dict):
            user_payload = body
        return ProviderRegistration(identity=self._parse_identity(user_payload), session=None)

    async def login(self, *, email: str, password: str) -> ProviderSession:
        response = await self._request(
            "POST",
            "/token",
            params={"grant_type": "password"},
            json={"email": email, "password": password},
        )
        if response.status_code >= 400:
            raise self._map_login_error(response)
        return self._parse_session(self._json(response))

    async def refresh(self, *, refresh_token: str) -> ProviderSession:
        response = await self._request(
            "POST",
            "/token",
            params={"grant_type": "refresh_token"},
            json={"refresh_token": refresh_token},
        )
        if response.status_code >= 400:
            raise self._map_refresh_error(response)
        return self._parse_session(self._json(response))

    async def get_user(self, *, access_token: str) -> AuthIdentity:
        response = await self._request("GET", "/user", bearer=access_token)
        if response.status_code in {401, 403}:
            raise InvalidAccessTokenError()
        if response.status_code >= 400:
            raise self._map_generic_error(response)
        return self._parse_identity(self._json(response))

    async def logout(self, *, access_token: str) -> None:
        response = await self._request("POST", "/logout", bearer=access_token)
        if response.status_code in {401, 403, 404}:
            raise InvalidAccessTokenError()
        if response.status_code >= 400:
            raise self._map_generic_error(response)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        bearer: str | None = None,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            headers = {"Authorization": f"Bearer {bearer}"} if bearer else None
            response = await self._client.request(
                method,
                path,
                headers=headers,
                json=json,
                params=params,
            )
        except httpx.HTTPError:
            raise AuthProviderUnavailableError() from None

        if response.status_code == 429:
            raise self._rate_limit_error(response)
        if response.status_code >= 500:
            raise AuthProviderUnavailableError()
        return response

    @classmethod
    def _rate_limit_error(cls, response: httpx.Response) -> AuthProviderRateLimitedError:
        """Explain an email-confirmation limit instead of a generic limit."""
        text = cls._error_text(response)
        if _contains_any(text, "over_email_send_rate_limit", "email rate limit"):
            return AuthProviderRateLimitedError(
                "Too many confirmation emails were requested. Try again later, or ask an "
                "administrator to disable email confirmation."
            )
        return AuthProviderRateLimitedError()

    @staticmethod
    def _json(response: httpx.Response) -> dict[str, Any]:
        try:
            body = response.json()
        except ValueError:
            raise AuthProviderUnavailableError() from None
        if not isinstance(body, dict):
            raise AuthProviderUnavailableError()
        return body

    @staticmethod
    def _error_text(response: httpx.Response) -> str:
        raw = response.content[:_MAX_ERROR_BODY_BYTES].decode("utf-8", errors="ignore")
        try:
            body = response.json()
        except ValueError:
            return raw.lower()
        if not isinstance(body, dict):
            return ""
        parts = [
            body.get("error_code"),
            body.get("error"),
            body.get("msg"),
            body.get("message"),
            body.get("error_description"),
        ]
        return " ".join(str(part) for part in parts if part).lower()

    def _map_signup_error(self, response: httpx.Response) -> Exception:
        text = self._error_text(response)
        if _contains_any(
            text,
            "already registered",
            "already exists",
            "email_exists",
            "user_already_exists",
        ):
            return EmailAlreadyRegisteredError()
        if response.status_code == 422:
            return ValidationError("Unable to create an account with the provided details.")
        return self._map_generic_error(response)

    def _map_login_error(self, response: httpx.Response) -> Exception:
        text = self._error_text(response)
        if _contains_any(text, "email_not_confirmed", "email not confirmed", "not confirmed"):
            return EmailNotConfirmedError()
        if response.status_code in {400, 401, 422}:
            return InvalidCredentialsError()
        return self._map_generic_error(response)

    def _map_refresh_error(self, response: httpx.Response) -> Exception:
        if response.status_code in {400, 401, 403, 422}:
            return InvalidRefreshTokenError()
        return self._map_generic_error(response)

    def _map_generic_error(self, response: httpx.Response) -> Exception:
        text = self._error_text(response)
        if _contains_any(text, "over_email_send_rate_limit", "email rate limit"):
            return AuthProviderRateLimitedError(
                "Too many confirmation emails were requested. Try again later, or ask an "
                "administrator to disable email confirmation."
            )
        if _contains_any(
            text,
            "rate limit",
            "over_request_rate_limit",
        ):
            return AuthProviderRateLimitedError()
        return AuthProviderUnavailableError()

    def _parse_session(self, body: dict[str, Any]) -> ProviderSession:
        access_token = body.get("access_token")
        refresh_token = body.get("refresh_token")
        if not isinstance(access_token, str) or not access_token:
            raise AuthProviderUnavailableError()
        if not isinstance(refresh_token, str) or not refresh_token:
            raise AuthProviderUnavailableError()

        expires_in = body.get("expires_in", _DEFAULT_EXPIRES_IN)
        try:
            expires_seconds = int(expires_in)
        except (TypeError, ValueError):
            expires_seconds = _DEFAULT_EXPIRES_IN
        if expires_seconds <= 0:
            expires_seconds = _DEFAULT_EXPIRES_IN

        user_payload = body.get("user")
        if not isinstance(user_payload, dict):
            raise AuthProviderUnavailableError()

        return ProviderSession(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=expires_seconds,
            identity=self._parse_identity(user_payload),
        )

    @staticmethod
    def _parse_identity(payload: dict[str, Any]) -> AuthIdentity:
        raw_id = payload.get("id") or payload.get("user_id")
        email = payload.get("email")
        if not isinstance(raw_id, str) or not isinstance(email, str) or not email.strip():
            raise AuthProviderUnavailableError()
        try:
            user_id = UUID(raw_id)
        except ValueError:
            raise AuthProviderUnavailableError() from None

        metadata = payload.get("user_metadata")
        display_name: str | None = None
        if isinstance(metadata, dict):
            for key in ("display_name", "full_name", "name"):
                value = metadata.get(key)
                if isinstance(value, str) and value.strip():
                    display_name = value.strip()
                    break

        return AuthIdentity(id=user_id, email=email.strip().lower(), display_name=display_name)


def _contains_any(text: str, *needles: str) -> bool:
    return any(needle in text for needle in needles)
