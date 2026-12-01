from __future__ import annotations

import httpx
import pytest
from app.application.assistant.design_tokens import compile_design_system
from app.application.contracts.assistant import BlueprintDesign

from tests.conftest import csrf_headers
from tests.project_fixtures import (
    blank_project,
    imported_app_data,
    legacy_project,
    notes_template,
)

API = "/api/v1"


async def authenticate(
    client: httpx.AsyncClient,
    *,
    email: str = "builder@example.com",
) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={
            "displayName": "Builder Name",
            "email": email,
            "password": "Password1",
        },
    )
    assert response.status_code == 201, response.text


def write_headers(client: httpx.AsyncClient) -> dict[str, str]:
    return csrf_headers(client)


async def create_blank_project(
    client: httpx.AsyncClient,
    *,
    name: str = "Blank",
    project_type: str | None = None,
) -> dict:
    template = {
        "id": "template_blank",
        "name": "Blank",
        "description": "Empty",
        "screens": blank_project()["screens"],
    }
    if project_type is not None:
        template["projectType"] = project_type
    response = await client.post(
        f"{API}/projects",
        headers=write_headers(client),
        json={
            "name": name,
            "template": template,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.api
async def test_website_project_type_round_trip(client: httpx.AsyncClient) -> None:
    await authenticate(client)
    project = await create_blank_project(client, name="Acme site", project_type="website")

    assert project["projectType"] == "website"

    listed = await client.get(f"{API}/projects")
    assert listed.status_code == 200
    assert listed.json()["projects"][0]["projectType"] == "website"

    saved = await client.put(
        f"{API}/projects/{project['id']}/document",
        headers={**write_headers(client), "If-Match": '"1"'},
        json={"schemaVersion": 13, "screens": project["screens"]},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["projectType"] == "website"

    duplicated = await client.post(
        f"{API}/projects/{project['id']}/duplicate",
        headers=write_headers(client),
    )
    assert duplicated.status_code == 201, duplicated.text
    assert duplicated.json()["projectType"] == "website"


@pytest.mark.api
async def test_design_system_round_trips_through_project_document_save(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    project = await create_blank_project(client)
    design_system = compile_design_system(BlueprintDesign(palette="emerald"))

    saved = await client.put(
        f"{API}/projects/{project['id']}/document",
        headers={**write_headers(client), "If-Match": '"1"'},
        json={
            "schemaVersion": 14,
            "designSystem": design_system,
            "screens": project["screens"],
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["designSystem"] == design_system

    reloaded = await client.get(f"{API}/projects/{project['id']}")
    assert reloaded.json()["designSystem"] == design_system

    listed = await client.get(f"{API}/projects")
    assert listed.json()["projects"][0]["previewDesignSystem"] == design_system


@pytest.mark.api
async def test_legacy_template_defaults_to_app_project_type(client: httpx.AsyncClient) -> None:
    await authenticate(client)
    project = await create_blank_project(client)
    assert project["projectType"] == "app"


@pytest.mark.api
async def test_projects_require_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/projects")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_required"


@pytest.mark.api
async def test_project_crud_round_trip(client: httpx.AsyncClient) -> None:
    await authenticate(client)

    created = await client.post(
        f"{API}/projects",
        headers=write_headers(client),
        json={"name": "Notes", "template": notes_template()},
    )
    assert created.status_code == 201, created.text
    assert created.headers["etag"] == '"1"'
    project = created.json()
    project_id = project["id"]
    assert project["revision"] == 1
    assert project["screens"][0]["nodes"][0]["props"]["dataSource"]["collectionId"].startswith(
        "collection_"
    )

    listed = await client.get(f"{API}/projects")
    assert listed.status_code == 200
    summaries = listed.json()["projects"]
    assert [summary["id"] for summary in summaries] == [project_id]
    assert summaries[0]["screenCount"] == 1
    assert summaries[0]["previewScreen"]["id"] == project["screens"][0]["id"]

    fetched = await client.get(f"{API}/projects/{project_id}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Notes"
    assert fetched.headers["etag"] == '"1"'

    renamed = await client.patch(
        f"{API}/projects/{project_id}",
        headers=write_headers(client),
        json={"name": "Renamed"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "Renamed"
    assert renamed.json()["revision"] == 2

    duplicated = await client.post(
        f"{API}/projects/{project_id}/duplicate",
        headers=write_headers(client),
    )
    assert duplicated.status_code == 201, duplicated.text
    assert duplicated.json()["id"] != project_id
    assert duplicated.json()["name"] == "Renamed (copy)"

    deleted = await client.delete(
        f"{API}/projects/{project_id}",
        headers=write_headers(client),
    )
    assert deleted.status_code == 204

    missing = await client.get(f"{API}/projects/{project_id}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "project_not_found"


@pytest.mark.api
async def test_projects_are_scoped_to_the_authenticated_owner(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client, email="first@example.com")
    project = await create_blank_project(client)

    await authenticate(client, email="second@example.com")

    response = await client.get(f"{API}/projects/{project['id']}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "project_not_found"

    listed = await client.get(f"{API}/projects")
    assert listed.json()["projects"] == []

    delete = await client.delete(
        f"{API}/projects/{project['id']}",
        headers=write_headers(client),
    )
    assert delete.status_code == 404


@pytest.mark.api
async def test_autosave_requires_matching_revision(client: httpx.AsyncClient) -> None:
    await authenticate(client)
    project = await create_blank_project(client)
    project_id = project["id"]
    screens = blank_project()["screens"]

    missing = await client.put(
        f"{API}/projects/{project_id}/document",
        headers=write_headers(client),
        json={"schemaVersion": 13, "screens": screens},
    )
    assert missing.status_code == 428
    assert missing.json()["error"]["code"] == "precondition_required"

    saved = await client.put(
        f"{API}/projects/{project_id}/document",
        headers={**write_headers(client), "If-Match": '"1"'},
        json={"schemaVersion": 13, "screens": screens},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 2
    assert saved.headers["etag"] == '"2"'

    stale = await client.put(
        f"{API}/projects/{project_id}/document",
        headers={**write_headers(client), "If-Match": '"1"'},
        json={"schemaVersion": 13, "screens": screens},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "stale_revision"


@pytest.mark.api
async def test_invalid_and_unsupported_documents_are_rejected(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    project = await create_blank_project(client)

    bad_screens = blank_project()["screens"]
    bad_screens[0]["nodes"] = [{"id": "bad", "type": "unknown", "x": 0, "y": 0, "w": 1, "h": 1}]
    invalid = await client.put(
        f"{API}/projects/{project['id']}/document",
        headers={**write_headers(client), "If-Match": '"1"'},
        json={"schemaVersion": 13, "screens": bad_screens},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "invalid_project"

    unsupported = await client.put(
        f"{API}/projects/{project['id']}/document",
        headers={**write_headers(client), "If-Match": '"1"'},
        json={"schemaVersion": 99, "screens": []},
    )
    assert unsupported.status_code == 422
    assert unsupported.json()["error"]["code"] == "unsupported_schema_version"


@pytest.mark.api
async def test_template_provisioning_is_visible_through_app_data_api(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)

    created = await client.post(
        f"{API}/projects",
        headers=write_headers(client),
        json={"name": "Notes", "template": notes_template()},
    )
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]

    databases = await client.get(f"{API}/projects/{project_id}/databases")
    assert databases.status_code == 200
    assert len(databases.json()) == 1
    database = databases.json()[0]
    assert database["name"] == "Notes data"

    collections = await client.get(
        f"{API}/projects/{project_id}/collections",
        params={"databaseId": database["id"]},
    )
    assert collections.status_code == 200
    assert len(collections.json()) == 1
    collection = collections.json()[0]
    assert collection["identifier"]["key"] == "noteId"

    records = await client.get(
        f"{API}/projects/{project_id}/collections/{collection['id']}/records"
    )
    assert records.status_code == 200
    assert records.json()[0]["values"] == {
        "field_title": "First note",
        "field_done": False,
    }


@pytest.mark.api
async def test_import_preserves_ids_and_rejects_duplicates(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    payload = {
        "project": blank_project(project_id="project_local"),
        "appData": imported_app_data("project_local"),
    }

    imported = await client.post(
        f"{API}/projects/import",
        headers=write_headers(client),
        json=payload,
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["id"] == "project_local"
    assert imported.json()["revision"] == 1

    databases = await client.get(f"{API}/projects/project_local/databases")
    assert [database["id"] for database in databases.json()] == ["database_local"]
    collections = await client.get(f"{API}/projects/project_local/collections")
    assert [collection["id"] for collection in collections.json()] == ["collection_local"]
    records = await client.get(f"{API}/projects/project_local/collections/collection_local/records")
    assert [record["id"] for record in records.json()] == ["record_local"]

    duplicate = await client.post(
        f"{API}/projects/import",
        headers=write_headers(client),
        json=payload,
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "project_already_exists"


@pytest.mark.api
async def test_import_accepts_legacy_schema_versions(client: httpx.AsyncClient) -> None:
    await authenticate(client)

    imported = await client.post(
        f"{API}/projects/import",
        headers=write_headers(client),
        json={"project": legacy_project(project_id="project_legacy")},
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["schemaVersion"] == 6
    assert imported.json()["screens"][0]["nodes"][0]["type"] == "unknown-legacy-widget"

    fetched = await client.get(f"{API}/projects/project_legacy")
    assert fetched.status_code == 200
    assert fetched.json()["screens"][0]["nodes"][0]["type"] == "unknown-legacy-widget"
