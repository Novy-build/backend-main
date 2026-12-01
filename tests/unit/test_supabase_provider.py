from __future__ import annotations

import json
from collections.abc import Callable
from uuid import uuid4

import httpx
import pytest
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
from app.infrastructure.auth.supabase import SupabaseAuthProvider

USER_ID = str(uuid4())


def make_provider(
    handler: Callable[[httpx.Request], httpx.Response],
) -> SupabaseAuthProvider:
    return SupabaseAuthProvider(
        url="https://project.supabase.co",
        api_key="publishable-key",
        transport=httpx.MockTransport(handler),
    )


def user_payload(*, display_name: str | None = "Builder") -> dict[str, object]:
    return {
        "id": USER_ID,
        "email": "builder@example.com",
        "user_metadata": {"display_name": display_name} if display_name else {},
    }


def session_payload() -> dict[str, object]:
    return {
        "access_token": "access-token-value",
        "refresh_token": "refresh-token-value",
        "expires_in": 3600,
        "token_type": "bearer",
        "user": user_payload(),
    }


async def test_signup_returns_session_when_supabase_autoconfirms() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["apikey"] = request.headers.get("apikey")
        seen["authorization"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=session_payload(), request=request)

    provider = make_provider(handler)
    result = await provider.register(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    await provider.aclose()

    assert seen["path"] == "/auth/v1/signup"
    assert seen["apikey"] == "publishable-key"
    assert seen["authorization"] is None
    assert seen["body"]["data"] == {"display_name": "Builder"}
    assert result.session is not None
    assert result.session.access_token == "access-token-value"
    assert result.identity.display_name == "Builder"


async def test_signup_without_session_requires_email_confirmation() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=user_payload(), request=request)

    provider = make_provider(handler)
    result = await provider.register(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    await provider.aclose()

    assert result.session is None
    assert result.identity.email == "builder@example.com"


async def test_signup_duplicate_maps_to_email_already_registered() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={"error_code": "user_already_exists", "msg": "User already registered"},
            request=request,
        )

    provider = make_provider(handler)
    with pytest.raises(EmailAlreadyRegisteredError):
        await provider.register(
            email="builder@example.com",
            password="Password1",
            display_name="Builder",
        )
    await provider.aclose()


async def test_signup_validation_failure_is_sanitized() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={"msg": "Password should contain a number for builder@example.com"},
            request=request,
        )

    provider = make_provider(handler)
    with pytest.raises(ValidationError) as caught:
        await provider.register(
            email="builder@example.com",
            password="Password1",
            display_name="Builder",
        )
    await provider.aclose()

    assert "builder@example.com" not in str(caught.value)


async def test_login_maps_invalid_credentials_generically() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error_code": "invalid_credentials", "msg": "Invalid login credentials"},
            request=request,
        )

    provider = make_provider(handler)
    with pytest.raises(InvalidCredentialsError):
        await provider.login(email="builder@example.com", password="WrongPassword1")
    await provider.aclose()


async def test_login_maps_unconfirmed_email() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error_code": "email_not_confirmed", "msg": "Email not confirmed"},
            request=request,
        )

    provider = make_provider(handler)
    with pytest.raises(EmailNotConfirmedError):
        await provider.login(email="builder@example.com", password="Password1")
    await provider.aclose()


async def test_refresh_invalid_token_maps_to_invalid_refresh() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": "invalid_grant", "error_description": "Invalid Refresh Token"},
            request=request,
        )

    provider = make_provider(handler)
    with pytest.raises(InvalidRefreshTokenError):
        await provider.refresh(refresh_token="expired-refresh-token")
    await provider.aclose()


async def test_get_user_rejects_invalid_access_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Invalid JWT"}, request=request)

    provider = make_provider(handler)
    with pytest.raises(InvalidAccessTokenError):
        await provider.get_user(access_token="expired-access-token")
    await provider.aclose()


async def test_rate_limits_are_mapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"message": "Too many requests"}, request=request)

    provider = make_provider(handler)
    with pytest.raises(AuthProviderRateLimitedError):
        await provider.login(email="builder@example.com", password="Password1")
    await provider.aclose()


async def test_email_confirmation_rate_limit_explains_the_cause() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={
                "code": 429,
                "error_code": "over_email_send_rate_limit",
                "msg": "email rate limit exceeded",
            },
            request=request,
        )

    provider = make_provider(handler)
    with pytest.raises(AuthProviderRateLimitedError) as caught:
        await provider.register(
            email="builder@example.com",
            password="Password1",
            display_name="Builder",
        )
    await provider.aclose()

    assert "confirmation" in str(caught.value).lower()


async def test_provider_outage_is_mapped_without_leaking_tokens() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"message": "boom"}, request=request)

    provider = make_provider(handler)
    with pytest.raises(AuthProviderUnavailableError) as caught:
        await provider.login(email="builder@example.com", password="Password1")
    await provider.aclose()

    assert "Password1" not in str(caught.value)
    assert "builder@example.com" not in str(caught.value)


async def test_network_failure_is_mapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    provider = make_provider(handler)
    with pytest.raises(AuthProviderUnavailableError):
        await provider.get_user(access_token="access-token-value")
    await provider.aclose()


async def test_get_user_parses_identity_and_sends_bearer_token() -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["authorization"] = request.headers.get("authorization")
        return httpx.Response(200, json=user_payload(display_name=None), request=request)

    provider = make_provider(handler)
    identity = await provider.get_user(access_token="access-token-value")
    await provider.aclose()

    assert seen == {
        "path": "/auth/v1/user",
        "authorization": "Bearer access-token-value",
    }
    assert str(identity.id) == USER_ID
    assert identity.display_name is None
