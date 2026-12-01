from __future__ import annotations

import httpx
import pytest

from tests.api.test_projects import API, authenticate, create_blank_project, write_headers


async def create_database(client: httpx.AsyncClient, project_id: str) -> dict:
    response = await client.post(
        f"{API}/projects/{project_id}/databases",
        headers=write_headers(client),
        json={"name": "Notes data"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_collection(
    client: httpx.AsyncClient,
    project_id: str,
    database_id: str,
) -> dict:
    response = await client.post(
        f"{API}/projects/{project_id}/collections",
        headers=write_headers(client),
        json={
            "name": "Notes",
            "databaseId": database_id,
            "fields": [
                {
                    "id": "field_title",
                    "key": "title",
                    "label": "Title",
                    "type": "text",
                    "required": True,
                },
                {
                    "id": "field_done",
                    "key": "done",
                    "label": "Done",
                    "type": "boolean",
                    "required": False,
                },
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.api
async def test_app_data_crud_and_validation(client: httpx.AsyncClient) -> None:
    await authenticate(client)
    project = await create_blank_project(client)
    project_id = project["id"]

    database = await create_database(client, project_id)
    assert database["projectId"] == project_id
    assert database["id"].startswith("database_")

    renamed = await client.patch(
        f"{API}/projects/{project_id}/databases/{database['id']}",
        headers=write_headers(client),
        json={"name": "Renamed data"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Renamed data"

    collection = await create_collection(client, project_id, database["id"])
    assert collection["identifier"]["key"] == "noteId"
    assert [field["id"] for field in collection["fields"]] == ["field_title", "field_done"]

    record = await client.post(
        f"{API}/projects/{project_id}/collections/{collection['id']}/records",
        headers=write_headers(client),
        json={"values": {"field_title": "First note", "field_done": False}},
    )
    assert record.status_code == 201, record.text
    record_body = record.json()
    assert record_body["values"] == {"field_title": "First note", "field_done": False}

    listed = await client.get(f"{API}/projects/{project_id}/collections/{collection['id']}/records")
    assert [item["id"] for item in listed.json()] == [record_body["id"]]

    updated = await client.put(
        f"{API}/projects/{project_id}/collections/{collection['id']}/records/{record_body['id']}",
        headers=write_headers(client),
        json={"values": {"field_title": "Updated", "field_done": True}},
    )
    assert updated.status_code == 200
    assert updated.json()["values"] == {"field_title": "Updated", "field_done": True}

    deleted = await client.delete(
        f"{API}/projects/{project_id}/collections/{collection['id']}/records/{record_body['id']}",
        headers=write_headers(client),
    )
    assert deleted.status_code == 204

    missing = await client.get(
        f"{API}/projects/{project_id}/collections/{collection['id']}/records"
    )
    assert missing.json() == []


@pytest.mark.api
async def test_app_data_validation_errors_use_stable_codes(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    project = await create_blank_project(client)
    project_id = project["id"]
    database = await create_database(client, project_id)
    collection = await create_collection(client, project_id, database["id"])

    unknown = await client.post(
        f"{API}/projects/{project_id}/collections/{collection['id']}/records",
        headers=write_headers(client),
        json={"values": {"field_title": "First", "unknown": 1}},
    )
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "invalid_app_data"

    missing_required = await client.post(
        f"{API}/projects/{project_id}/collections/{collection['id']}/records",
        headers=write_headers(client),
        json={"values": {"field_done": True}},
    )
    assert missing_required.status_code == 422
    assert missing_required.json()["error"]["code"] == "invalid_app_data"

    duplicate_fields = await client.post(
        f"{API}/projects/{project_id}/collections",
        headers=write_headers(client),
        json={
            "name": "Broken",
            "databaseId": database["id"],
            "fields": [
                {"id": "one", "key": "title", "label": "One", "type": "text", "required": False},
                {"id": "two", "key": "title", "label": "Two", "type": "text", "required": False},
            ],
        },
    )
    assert duplicate_fields.status_code == 422
    assert duplicate_fields.json()["error"]["code"] == "invalid_app_data"


@pytest.mark.api
async def test_app_data_is_owner_scoped(client: httpx.AsyncClient) -> None:
    await authenticate(client, email="first@example.com")
    project = await create_blank_project(client)
    project_id = project["id"]
    database = await create_database(client, project_id)

    await authenticate(client, email="second@example.com")

    databases = await client.get(f"{API}/projects/{project_id}/databases")
    assert databases.status_code == 404
    assert databases.json()["error"]["code"] == "project_not_found"

    collection = await client.post(
        f"{API}/projects/{project_id}/collections",
        headers=write_headers(client),
        json={"name": "Intrusion", "databaseId": database["id"], "fields": []},
    )
    assert collection.status_code == 404
    assert collection.json()["error"]["code"] == "project_not_found"


@pytest.mark.api
async def test_cross_project_database_reference_is_rejected(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    first = await create_blank_project(client, name="First")
    second = await create_blank_project(client, name="Second")
    database = await create_database(client, first["id"])

    response = await client.post(
        f"{API}/projects/{second['id']}/collections",
        headers=write_headers(client),
        json={"name": "Wrong", "databaseId": database["id"], "fields": []},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "app_data_not_found"


@pytest.mark.api
async def test_app_data_snapshot_returns_everything_in_one_request(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    project = await create_blank_project(client)
    project_id = project["id"]
    database = await create_database(client, project_id)
    collection = await create_collection(client, project_id, database["id"])
    record = await client.post(
        f"{API}/projects/{project_id}/collections/{collection['id']}/records",
        headers=write_headers(client),
        json={"values": {"field_title": "First note", "field_done": False}},
    )
    assert record.status_code == 201, record.text
    record_body = record.json()

    snapshot = await client.get(f"{API}/projects/{project_id}/app-data")
    assert snapshot.status_code == 200, snapshot.text
    body = snapshot.json()

    assert [item["id"] for item in body["databases"]] == [database["id"]]
    assert [item["id"] for item in body["collections"]] == [collection["id"]]
    assert [item["id"] for item in body["recordsByCollection"][collection["id"]]] == [
        record_body["id"]
    ]


@pytest.mark.api
async def test_app_data_snapshot_of_a_project_without_data_is_empty(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    project = await create_blank_project(client)

    snapshot = await client.get(f"{API}/projects/{project['id']}/app-data")

    assert snapshot.status_code == 200, snapshot.text
    assert snapshot.json() == {"databases": [], "collections": [], "recordsByCollection": {}}


@pytest.mark.api
async def test_app_data_snapshot_is_owner_scoped(client: httpx.AsyncClient) -> None:
    await authenticate(client, email="first@example.com")
    project = await create_blank_project(client)
    database = await create_database(client, project["id"])
    await create_collection(client, project["id"], database["id"])

    await authenticate(client, email="second@example.com")

    snapshot = await client.get(f"{API}/projects/{project['id']}/app-data")
    assert snapshot.status_code == 404
    assert snapshot.json()["error"]["code"] == "project_not_found"
