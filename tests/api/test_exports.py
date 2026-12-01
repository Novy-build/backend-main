from __future__ import annotations

import io
import zipfile

import httpx
import pytest

from tests.conftest import csrf_headers
from tests.manifest_fixtures import blank_manifest

REGISTER_PAYLOAD = {
    "displayName": "Builder Name",
    "email": "builder@example.com",
    "password": "Password1",
}


async def _authenticate(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert response.status_code == 201


@pytest.mark.api
async def test_export_requires_authenticated_builder(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/exports/react", json=blank_manifest())

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_required"


@pytest.mark.api
async def test_export_requires_csrf_for_cookie_session(client: httpx.AsyncClient) -> None:
    await _authenticate(client)

    response = await client.post("/api/v1/exports/react", json=blank_manifest())

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


@pytest.mark.api
async def test_authenticated_builder_downloads_react_archive(client: httpx.AsyncClient) -> None:
    await _authenticate(client)

    response = await client.post(
        "/api/v1/exports/react",
        json=blank_manifest(),
        headers=csrf_headers(client),
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"] == 'attachment; filename="blank-app-react.zip"'
    assert response.headers["cache-control"] == "no-store"
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert "generated-app/package.json" in archive.namelist()


@pytest.mark.api
async def test_authenticated_builder_prepares_real_runtime_preview(
    client: httpx.AsyncClient,
) -> None:
    await _authenticate(client)
    manifest = blank_manifest()
    imported = await client.post(
        "/api/v1/projects/import",
        headers=csrf_headers(client),
        json={
            "project": manifest["project"],
            "appData": {"databases": [], "collections": [], "records": []},
        },
    )
    assert imported.status_code == 201, imported.text

    response = await client.post(
        "/api/v1/exports/runtime-preview",
        json=manifest,
        headers=csrf_headers(client),
    )

    assert response.status_code == 200, response.text
    assert response.json()["appId"].startswith("app_")


@pytest.mark.api
async def test_runtime_preview_reset_requires_a_builder(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/exports/runtime-preview/reset",
        json={"projectId": "project_blank"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_required"


@pytest.mark.api
async def test_runtime_preview_reset_clears_only_owned_preview_data(
    client: httpx.AsyncClient,
) -> None:
    await _authenticate(client)
    manifest = blank_manifest()
    imported = await client.post(
        "/api/v1/projects/import",
        headers=csrf_headers(client),
        json={
            "project": manifest["project"],
            "appData": {"databases": [], "collections": [], "records": []},
        },
    )
    assert imported.status_code == 201, imported.text

    reset = await client.post(
        "/api/v1/exports/runtime-preview/reset",
        json={"projectId": manifest["project"]["id"]},
        headers=csrf_headers(client),
    )

    assert reset.status_code == 200, reset.text
    assert reset.json() == {"clearedRecords": 0}

    foreign = await client.post(
        "/api/v1/exports/runtime-preview/reset",
        json={"projectId": "project_not_owned"},
        headers=csrf_headers(client),
    )

    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "project_not_found"


@pytest.mark.api
async def test_export_returns_semantic_manifest_errors(client: httpx.AsyncClient) -> None:
    await _authenticate(client)
    payload = blank_manifest()
    payload["project"]["schemaVersion"] = 12

    response = await client.post(
        "/api/v1/exports/react",
        json=payload,
        headers=csrf_headers(client),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_manifest"
    assert response.json()["error"]["details"]["issues"][0]["path"] == "project.schemaVersion"


@pytest.mark.api
async def test_export_rejects_non_json_content_type(client: httpx.AsyncClient) -> None:
    await _authenticate(client)

    response = await client.post(
        "/api/v1/exports/react",
        content="not json",
        headers={**csrf_headers(client), "Content-Type": "text/plain"},
    )

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"


@pytest.mark.api
async def test_export_rejects_oversized_manifest_before_parsing(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/exports/react",
        content=b"x" * 5_242_881,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"
