from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from app.factory import create_app
from app.infrastructure.config import Settings
from asgi_lifespan import LifespanManager

from tests.conftest import csrf_headers


@pytest_asyncio.fixture
async def dummy_client(
    test_settings: Settings,
) -> AsyncIterator[httpx.AsyncClient]:
    settings = test_settings.model_copy(update={"auth_mode": "dummy"})
    app = create_app(settings=settings)
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


@pytest.mark.api
async def test_dummy_registration_creates_ephemeral_cookie_session(
    dummy_client: httpx.AsyncClient,
) -> None:
    response = await dummy_client.post(
        "/api/v1/auth/register",
        json={
            "displayName": "Local Builder",
            "email": "local@example.com",
            "password": "Password1",
        },
    )

    assert response.status_code == 201
    assert response.json()["displayName"] == "Local Builder"
    assert dummy_client.cookies.get("novy_access_token")
    assert "dummy-access" not in response.text

    session = await dummy_client.get("/api/v1/auth/session")
    assert session.status_code == 200
    assert session.json() == response.json()


@pytest.mark.api
async def test_dummy_login_accepts_any_valid_credentials_without_registration(
    dummy_client: httpx.AsyncClient,
) -> None:
    response = await dummy_client.post(
        "/api/v1/auth/login",
        json={"email": "any.builder@example.com", "password": "AnyPassword1"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "any.builder@example.com"
    assert response.json()["displayName"] == "Any Builder"


@pytest.mark.api
async def test_dummy_password_is_not_used_as_a_credential(
    dummy_client: httpx.AsyncClient,
) -> None:
    await dummy_client.post(
        "/api/v1/auth/register",
        json={
            "displayName": "Local Builder",
            "email": "local@example.com",
            "password": "Password1",
        },
    )
    await dummy_client.post(
        "/api/v1/auth/logout",
        headers=csrf_headers(dummy_client),
    )

    response = await dummy_client.post(
        "/api/v1/auth/login",
        json={"email": "local@example.com", "password": "DifferentPassword1"},
    )

    assert response.status_code == 200
    assert response.json()["displayName"] == "Local Builder"
