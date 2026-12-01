from __future__ import annotations

import httpx
import pytest
from app.application.ports.deployment_provider import ProviderDeploymentStatus
from fastapi import FastAPI

from tests.conftest import csrf_headers
from tests.manifest_fixtures import blank_manifest
from tests.project_fixtures import blank_project

API = "/api/v1"


async def _authenticate(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={
            "displayName": "Builder Name",
            "email": "deploy@example.com",
            "password": "Password1",
        },
    )
    assert response.status_code == 201


async def _import_project(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/projects/import",
        json={"project": blank_project()},
        headers=csrf_headers(client),
    )
    assert response.status_code == 201, response.text


@pytest.mark.api
async def test_publish_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/projects/project_blank/deployments",
        json={
            "manifest": blank_manifest(),
            "environment": "preview",
            "provider": "development",
        },
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_required"


@pytest.mark.api
async def test_publish_tracks_real_backend_history(client: httpx.AsyncClient) -> None:
    await _authenticate(client)
    await _import_project(client)

    providers = await client.get(f"{API}/deployments/providers")
    assert providers.status_code == 200
    assert providers.json() == {"providers": ["development"]}

    published = await client.post(
        f"{API}/projects/project_blank/deployments",
        json={
            "manifest": blank_manifest(),
            "environment": "preview",
            "provider": "development",
        },
        headers=csrf_headers(client),
    )
    assert published.status_code == 202, published.text
    assert published.json()["status"] == "building"
    deployment_id = published.json()["id"]

    refreshed = await client.get(f"{API}/projects/project_blank/deployments/{deployment_id}")
    assert refreshed.status_code == 200
    assert refreshed.json()["status"] == "live"
    assert refreshed.json()["url"].startswith("https://")

    history = await client.get(f"{API}/projects/project_blank/deployments")
    assert history.status_code == 200
    assert history.json()["deployments"][0]["id"] == deployment_id


@pytest.mark.api
async def test_published_list_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/deployments/published")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_required"


@pytest.mark.api
async def test_published_list_summarizes_live_projects(client: httpx.AsyncClient) -> None:
    await _authenticate(client)
    empty = await client.get(f"{API}/deployments/published")
    assert empty.status_code == 200
    assert empty.json() == {"applications": []}

    await _import_project(client)
    published = await client.post(
        f"{API}/projects/project_blank/deployments",
        json={
            "manifest": blank_manifest(),
            "environment": "production",
            "provider": "development",
        },
        headers=csrf_headers(client),
    )
    assert published.status_code == 202, published.text
    deployment_id = published.json()["id"]

    # Refresh the still-building record so the dev provider reports it live.
    refreshed = await client.get(f"{API}/projects/project_blank/deployments/{deployment_id}")
    assert refreshed.status_code == 200
    assert refreshed.json()["status"] == "live"

    response = await client.get(f"{API}/deployments/published")
    assert response.status_code == 200
    applications = response.json()["applications"]
    assert len(applications) == 1
    application = applications[0]
    assert application["projectId"] == "project_blank"
    assert application["projectName"] == "Blank App"
    assert application["active"] is True
    assert application["status"] == "live"
    assert application["url"].startswith("https://")
    assert application["environment"] == "production"
    assert application["provider"] == "development"
    assert application["deploymentCount"] == 1
    assert application["lastPublishedAt"].endswith("Z")


@pytest.mark.api
async def test_published_list_reflects_a_deleted_provider_project(
    client: httpx.AsyncClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _authenticate(client)
    await _import_project(client)
    published = await client.post(
        f"{API}/projects/project_blank/deployments",
        json={
            "manifest": blank_manifest(),
            "environment": "production",
            "provider": "development",
        },
        headers=csrf_headers(client),
    )
    assert published.status_code == 202, published.text
    deployment_id = published.json()["id"]
    refreshed = await client.get(f"{API}/projects/project_blank/deployments/{deployment_id}")
    assert refreshed.json()["status"] == "live"

    async def missing(*args: object, **kwargs: object) -> ProviderDeploymentStatus:
        del args, kwargs
        return ProviderDeploymentStatus(
            status="failed",
            error_code="provider_project_missing",
            error_message="The provider project no longer exists.",
        )

    monkeypatch.setattr(app.state.deployment_providers["development"], "get_status", missing)

    response = await client.get(f"{API}/deployments/published")
    assert response.status_code == 200, response.text
    application = response.json()["applications"][0]
    assert application["active"] is False
    assert application["status"] == "failed"


@pytest.mark.api
async def test_published_list_is_owner_scoped(
    client: httpx.AsyncClient,
    app: object,
) -> None:
    await _authenticate(client)
    await _import_project(client)
    published = await client.post(
        f"{API}/projects/project_blank/deployments",
        json={
            "manifest": blank_manifest(),
            "environment": "production",
            "provider": "development",
        },
        headers=csrf_headers(client),
    )
    assert published.status_code == 202, published.text

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),  # type: ignore[arg-type]
        base_url="http://testserver",
        follow_redirects=False,
    ) as other_client:
        registered = await other_client.post(
            f"{API}/auth/register",
            json={
                "displayName": "Other Builder",
                "email": "other-deploy@example.com",
                "password": "Password1",
            },
        )
        assert registered.status_code == 201
        response = await other_client.get(f"{API}/deployments/published")
        assert response.status_code == 200
        assert response.json() == {"applications": []}


@pytest.mark.api
async def test_publish_rejects_unsaved_manifest(client: httpx.AsyncClient) -> None:
    await _authenticate(client)
    await _import_project(client)
    manifest = blank_manifest()
    manifest["project"]["name"] = "Unsaved Name"

    response = await client.post(
        f"{API}/projects/project_blank/deployments",
        json={
            "manifest": manifest,
            "environment": "production",
            "provider": "development",
        },
        headers=csrf_headers(client),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "project_changed"
