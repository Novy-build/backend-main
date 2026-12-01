from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from app.factory import create_app
from app.infrastructure.config import Settings
from app.infrastructure.persistence.models import ProfileModel
from asgi_lifespan import LifespanManager
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from tests.conftest import csrf_headers
from tests.fakes import FakeAuthProvider

REGISTER_PAYLOAD = {
    "displayName": "Builder Name",
    "email": "builder@example.com",
    "password": "Password1",
}
LOGIN_PAYLOAD = {
    "email": "builder@example.com",
    "password": "Password1",
}


async def test_register_creates_profile_and_session_cookies(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "displayName", "email"}
    assert body["displayName"] == "Builder Name"
    assert body["email"] == "builder@example.com"
    assert "access-" not in response.text
    assert "refresh-" not in response.text
    assert response.headers["cache-control"] == "no-store"

    cookies = response.headers.get_list("set-cookie")
    access_cookie = next(cookie for cookie in cookies if cookie.startswith("novy_access_token="))
    refresh_cookie = next(cookie for cookie in cookies if cookie.startswith("novy_refresh_token="))
    csrf_cookie = next(cookie for cookie in cookies if cookie.startswith("novy_csrf="))
    assert "HttpOnly" in access_cookie
    assert "Path=/" in access_cookie
    assert "SameSite=lax" in access_cookie
    assert "HttpOnly" in refresh_cookie
    assert "Path=/api/v1/auth" in refresh_cookie
    assert "HttpOnly" not in csrf_cookie

    async with session_factory() as session:
        profiles = (await session.execute(select(ProfileModel))).scalars().all()
    assert len(profiles) == 1
    assert profiles[0].display_name == "Builder Name"
    assert profiles[0].email == "builder@example.com"
    assert profiles[0].status == "active"


async def test_register_returns_conflict_for_existing_email(
    client: httpx.AsyncClient,
) -> None:
    await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    response = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_already_registered"
    assert response.json()["error"]["requestId"]


async def test_register_requires_confirmation_when_supabase_requires_it(
    client: httpx.AsyncClient,
    fake_auth_provider: FakeAuthProvider,
) -> None:
    fake_auth_provider.auto_confirm = False

    response = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)

    assert response.status_code == 202
    body = response.json()
    assert body["requiresEmailConfirmation"] is True
    assert body["user"]["email"] == "builder@example.com"
    assert not any(
        cookie.startswith(("novy_access_token=", "novy_refresh_token="))
        for cookie in response.headers.get_list("set-cookie")
    )

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "builder@example.com", "password": "Password1"},
    )
    assert login.status_code == 403
    assert login.json()["error"]["code"] == "email_not_confirmed"


async def test_invalid_login_is_generic_for_unknown_email_and_wrong_password(
    client: httpx.AsyncClient,
    fake_auth_provider: FakeAuthProvider,
) -> None:
    fake_auth_provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )

    unknown = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "Password1"},
    )
    wrong = await client.post(
        "/api/v1/auth/login",
        json={"email": "builder@example.com", "password": "WrongPassword1"},
    )

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["error"]["code"] == wrong.json()["error"]["code"] == "invalid_credentials"
    assert unknown.json()["error"]["message"] == wrong.json()["error"]["message"]


async def test_login_and_session_restore(
    client: httpx.AsyncClient,
    fake_auth_provider: FakeAuthProvider,
) -> None:
    fake_auth_provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    login = await client.post("/api/v1/auth/login", json=LOGIN_PAYLOAD)
    assert login.status_code == 200
    assert login.json()["displayName"] == "Builder Name"

    session = await client.get("/api/v1/auth/session")
    assert session.status_code == 200
    assert session.json() == login.json()


async def test_session_without_cookies_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/auth/session")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_required"


async def test_session_refreshes_an_expired_access_token(
    client: httpx.AsyncClient,
    fake_auth_provider: FakeAuthProvider,
) -> None:
    fake_auth_provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    login = await client.post("/api/v1/auth/login", json=LOGIN_PAYLOAD)
    old_access = client.cookies.get("novy_access_token")
    assert login.status_code == 200

    fake_auth_provider.expire_all_access_tokens()
    response = await client.get("/api/v1/auth/session")

    assert response.status_code == 200
    assert fake_auth_provider.refresh_calls == 1
    assert client.cookies.get("novy_access_token") != old_access


async def test_refresh_requires_csrf_and_rotates_tokens(
    client: httpx.AsyncClient,
    fake_auth_provider: FakeAuthProvider,
) -> None:
    fake_auth_provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    await client.post("/api/v1/auth/login", json=LOGIN_PAYLOAD)
    old_refresh = client.cookies.get("novy_refresh_token")
    assert old_refresh

    missing_csrf = await client.post("/api/v1/auth/refresh")
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "csrf_failed"

    refreshed = await client.post("/api/v1/auth/refresh", headers=csrf_headers(client))
    assert refreshed.status_code == 200
    assert fake_auth_provider.refresh_calls == 1
    assert client.cookies.get("novy_refresh_token") != old_refresh
    assert old_refresh not in fake_auth_provider.refresh_tokens


async def test_logout_clears_cookies_and_revokes_provider_session(
    client: httpx.AsyncClient,
    fake_auth_provider: FakeAuthProvider,
) -> None:
    fake_auth_provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    await client.post("/api/v1/auth/login", json=LOGIN_PAYLOAD)
    access_token = client.cookies.get("novy_access_token")
    assert access_token

    logout = await client.post("/api/v1/auth/logout", headers=csrf_headers(client))

    assert logout.status_code == 204
    assert fake_auth_provider.logout_calls == 1
    assert access_token not in fake_auth_provider.access_tokens
    assert client.cookies.get("novy_access_token") is None
    assert client.cookies.get("novy_refresh_token") is None
    assert client.cookies.get("novy_csrf") is None

    session = await client.get("/api/v1/auth/session")
    assert session.status_code == 401


async def test_logout_requires_csrf_when_session_cookies_exist(
    client: httpx.AsyncClient,
    fake_auth_provider: FakeAuthProvider,
) -> None:
    fake_auth_provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    await client.post("/api/v1/auth/login", json=LOGIN_PAYLOAD)

    response = await client.post("/api/v1/auth/logout")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
    assert client.cookies.get("novy_access_token") is not None


async def test_validation_errors_do_not_echo_submitted_passwords(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "displayName": "Builder",
            "email": "builder@example.com",
            "password": "secret",
        },
    )

    assert response.status_code == 422
    assert "secret" not in response.text
    details = response.json()["error"]["details"]
    assert details
    assert all(set(item) == {"location", "message", "type"} for item in details)


async def test_request_id_is_echoed_and_attached_to_errors(
    client: httpx.AsyncClient,
) -> None:
    live = await client.get("/health/live", headers={"X-Request-ID": "trace-123"})
    assert live.headers["X-Request-ID"] == "trace-123"

    error = await client.post(
        "/api/v1/auth/login",
        headers={"X-Request-ID": "trace-456"},
        json={"email": "nobody@example.com", "password": "Password1"},
    )
    assert error.headers["X-Request-ID"] == "trace-456"
    assert error.json()["error"]["requestId"] == "trace-456"


async def test_rate_limiting_login_attempts(
    test_settings: Settings,
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    settings = test_settings.model_copy(
        update={
            "rate_limit_enabled": True,
            "auth_login_rate_limit": "2/minute",
        }
    )
    provider = FakeAuthProvider()
    provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    app = create_app(
        settings=settings,
        auth_provider=provider,
        engine=engine,
        session_factory=session_factory,
    )

    async with (
        LifespanManager(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        payload = {"email": "builder@example.com", "password": "WrongPassword1"}
        assert (await client.post("/api/v1/auth/login", json=payload)).status_code == 401
        assert (await client.post("/api/v1/auth/login", json=payload)).status_code == 401
        limited = await client.post("/api/v1/auth/login", json=payload)

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
    assert int(limited.headers["Retry-After"]) >= 1


async def test_cors_allows_only_exact_configured_origins(client: httpx.AsyncClient) -> None:
    allowed = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert allowed.headers["access-control-allow-credentials"] == "true"

    denied = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in denied.headers


@pytest.mark.api
async def test_cors_allows_every_configured_loopback_origin(
    client: httpx.AsyncClient,
) -> None:
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173", "http://[::1]:5173"):
        allowed = await client.options(
            "/api/v1/auth/login",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )
        assert allowed.headers["access-control-allow-origin"] == origin


@pytest_asyncio.fixture
async def small_body_client(
    test_settings: Settings,
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[httpx.AsyncClient]:
    settings = test_settings.model_copy(update={"max_request_body_bytes": 100})
    app = create_app(
        settings=settings,
        auth_provider=FakeAuthProvider(),
        engine=engine,
        session_factory=session_factory,
    )
    async with (
        LifespanManager(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        yield client


async def test_oversized_bodies_are_rejected_before_parsing(
    small_body_client: httpx.AsyncClient,
) -> None:
    response = await small_body_client.post(
        "/api/v1/auth/login",
        content=b"{" + b" " * 200 + b"}",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


@pytest.mark.parametrize("method", ["get", "post"])
async def test_unknown_routes_use_the_error_envelope(
    client: httpx.AsyncClient,
    method: str,
) -> None:
    response = await getattr(client, method)("/api/v1/does-not-exist")

    assert response.status_code in {404, 405}
    assert response.json()["error"]["code"] in {"not_found", "method_not_allowed"}
