from __future__ import annotations

import io
import json
import zipfile

import httpx
import pytest
from app.infrastructure.persistence.models import BiometricCredentialModel
from app.infrastructure.vision.deepface import (
    DeepFaceVisionProvider,
    EmbeddingAnalysis,
    FaceAnalysis,
    VisionTemplateCipher,
)
from fastapi import FastAPI
from sqlalchemy import select

from tests.conftest import csrf_headers
from tests.manifest_fixtures import runtime_manifest, vision_manifest

REGISTER_PAYLOAD = {
    "displayName": "Runtime Builder",
    "email": "runtime@example.com",
    "password": "Password1",
}


class ApiVisionEngine:
    def initialize(self) -> None:
        return None

    def analyze(self, media: object) -> FaceAnalysis:
        del media
        return FaceAnalysis(is_live=True, liveness_score=0.97, quality_score=0.88)

    def represent(self, media: object) -> EmbeddingAnalysis:
        del media
        embedding = tuple(1.0 if index == 0 else 0.0 for index in range(128))
        return EmbeddingAnalysis(embedding=embedding, quality_score=0.88)


async def _publish_runtime_app(client: httpx.AsyncClient) -> str:
    registered = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert registered.status_code == 201
    manifest = runtime_manifest()
    project = manifest["project"]
    app_data = manifest["appData"]
    imported = await client.post(
        "/api/v1/projects/import",
        headers=csrf_headers(client),
        json={
            "project": project,
            "appData": {
                "databases": [app_data["database"]],
                "collections": app_data["collections"],
                "records": [],
            },
        },
    )
    assert imported.status_code == 201, imported.text
    exported = await client.post(
        "/api/v1/exports/react",
        headers=csrf_headers(client),
        json=manifest,
    )
    assert exported.status_code == 200, exported.text
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        source = archive.read("generated-app/src/generated/runtime.ts").decode()
    payload = source.split(" = ", 1)[1].split(" as const", 1)[0]
    return str(json.loads(payload)["appId"])


async def _publish_vision_app(client: httpx.AsyncClient) -> str:
    registered = await client.post(
        "/api/v1/auth/register",
        json={**REGISTER_PAYLOAD, "email": "vision-runtime@example.com"},
    )
    assert registered.status_code == 201
    manifest = vision_manifest()
    imported = await client.post(
        "/api/v1/projects/import",
        headers=csrf_headers(client),
        json={
            "project": manifest["project"],
            "appData": {"databases": [], "collections": [], "records": []},
        },
    )
    assert imported.status_code == 201, imported.text
    exported = await client.post(
        "/api/v1/exports/react",
        headers=csrf_headers(client),
        json=manifest,
    )
    assert exported.status_code == 200, exported.text
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        source = archive.read("generated-app/src/generated/runtime.ts").decode()
    payload = source.split(" = ", 1)[1].split(" as const", 1)[0]
    return str(json.loads(payload)["appId"])


@pytest.mark.api
async def test_runtime_executes_only_declared_actions_and_reconciles_records(
    client: httpx.AsyncClient,
) -> None:
    app_id = await _publish_runtime_app(client)

    inserted = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_insert_note/execute",
        json={"executionId": "execution_1", "inputs": {"field_title": "Generated note"}},
    )
    assert inserted.status_code == 200, inserted.text
    record = inserted.json()["output"]["record"]
    assert record["id"].startswith("record_")
    assert record["values"] == {"field_title": "Generated note"}

    listed = await client.get(f"/runtime/v1/apps/{app_id}/collections/collection_runtime/records")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["records"]] == [record["id"]]

    undeclared_action = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_not_declared/execute",
        json={"executionId": "execution_2", "inputs": {}},
    )
    assert undeclared_action.status_code == 404
    assert undeclared_action.json()["error"]["code"] == "runtime_action_not_found"

    undeclared_collection = await client.get(
        f"/runtime/v1/apps/{app_id}/collections/collection_not_declared/records"
    )
    assert undeclared_collection.status_code == 404
    assert undeclared_collection.json()["error"]["code"] == "runtime_collection_not_found"


@pytest.mark.api
async def test_runtime_rejects_inputs_not_declared_by_immutable_action(
    client: httpx.AsyncClient,
) -> None:
    app_id = await _publish_runtime_app(client)

    response = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_insert_note/execute",
        json={
            "executionId": "execution_3",
            "inputs": {"field_title": "Allowed", "field_admin": "Not allowed"},
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_runtime_input"


@pytest.mark.api
async def test_runtime_filters_fields_added_after_the_immutable_version(
    client: httpx.AsyncClient,
) -> None:
    app_id = await _publish_runtime_app(client)
    schema = await client.put(
        "/api/v1/projects/project_runtime/collections/collection_runtime",
        headers=csrf_headers(client),
        json={
            "name": "Notes",
            "fields": [
                {
                    "id": "field_title",
                    "key": "title",
                    "label": "Title",
                    "type": "text",
                    "required": True,
                },
                {
                    "id": "field_private",
                    "key": "private",
                    "label": "Private",
                    "type": "text",
                    "required": False,
                },
            ],
            "identifier": {
                "key": "noteId",
                "type": "string",
                "generation": "backend",
            },
        },
    )
    assert schema.status_code == 200, schema.text
    created = await client.post(
        "/api/v1/projects/project_runtime/collections/collection_runtime/records",
        headers=csrf_headers(client),
        json={"values": {"field_title": "Visible", "field_private": "Hidden"}},
    )
    assert created.status_code == 201, created.text

    response = await client.get(f"/runtime/v1/apps/{app_id}/collections/collection_runtime/records")

    assert response.status_code == 200
    assert response.json()["records"][0]["values"] == {"field_title": "Visible"}


@pytest.mark.api
async def test_runtime_cors_separates_public_and_credentialed_routes(
    client: httpx.AsyncClient,
) -> None:
    response = await client.options(
        "/runtime/v1/apps/app_unknown/actions/action_unknown/execute",
        headers={
            "Origin": "https://generated.example",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in response.headers
    assert response.headers["access-control-allow-headers"] == "Content-Type, X-Request-ID"

    actual = await client.get(
        "/runtime/v1/apps/app_unknown/collections/collection_unknown/records",
        headers={"Origin": "http://localhost:5173"},
    )
    assert actual.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in actual.headers

    credentialed = await client.options(
        "/runtime/v1/apps/app_unknown/vision/challenges",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-CSRF-Token",
        },
    )
    assert credentialed.status_code == 204
    assert credentialed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert credentialed.headers["access-control-allow-credentials"] == "true"
    assert "X-CSRF-Token" in credentialed.headers["access-control-allow-headers"]
    assert "DELETE" in credentialed.headers["access-control-allow-methods"]


@pytest.mark.api
async def test_runtime_liveness_uses_one_time_multipart_challenge(
    client: httpx.AsyncClient,
) -> None:
    app_id = await _publish_vision_app(client)
    challenge = await client.post(
        f"/runtime/v1/apps/{app_id}/vision/challenges",
        json={"actionId": "action_liveness"},
    )
    assert challenge.status_code == 200, challenge.text
    form = {
        "executionId": "vision_execution_1",
        "challengeId": challenge.json()["challengeId"],
        "inputs": json.dumps({"mediaReference": "media:camera_face"}),
    }
    response = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_liveness/execute-media",
        data=form,
        files={"media": ("capture.jpg", b"camera-bytes", "image/jpeg")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["output"] == {
        "isLive": True,
        "confidence": 0.99,
        "reason": "development_simulation",
    }

    replay = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_liveness/execute-media",
        data=form,
        files={"media": ("capture.jpg", b"camera-bytes", "image/jpeg")},
    )
    assert replay.status_code == 422
    assert replay.json()["error"]["code"] == "vision_challenge_invalid"


@pytest.mark.api
async def test_runtime_biometric_enrollment_and_face_unlock_use_device_binding(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.vision_provider = DeepFaceVisionProvider(
        cipher=VisionTemplateCipher(b"k" * 32),
        liveness_threshold=0.8,
        inference_concurrency=1,
        engine=ApiVisionEngine(),
    )
    app_id = await _publish_vision_app(client)
    challenge = await client.post(
        f"/runtime/v1/apps/{app_id}/vision/challenges",
        json={"actionId": "action_enroll", "inputs": {}},
    )
    assert challenge.status_code == 200, challenge.text
    enrolled = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_enroll/execute-media",
        data={
            "executionId": "enroll_execution",
            "challengeId": challenge.json()["challengeId"],
            "inputs": json.dumps({"mediaReference": "media:camera_face", "consent": True}),
        },
        files={"media": ("capture.jpg", b"enrolled-face", "image/jpeg")},
    )
    assert enrolled.status_code == 200, enrolled.text
    assert enrolled.json()["output"]["enrolled"] is True
    assert enrolled.json()["output"]["qualityScore"] == 0.88
    assert "deepface:v1:SFace:" not in enrolled.text
    assert client.cookies.get("novy_biometric_device")
    assert client.cookies.get("novy_runtime_session") is None
    device_cookie = next(
        cookie
        for cookie in enrolled.headers.get_list("set-cookie")
        if cookie.startswith("novy_biometric_device=")
    )
    assert "HttpOnly" in device_cookie
    assert "Max-Age=15552000" in device_cookie
    assert "Path=/runtime/v1" in device_cookie
    assert "SameSite=lax" in device_cookie
    assert "Secure" not in device_cookie
    async with app.state.session_factory() as session:
        active_credential = (await session.execute(select(BiometricCredentialModel))).scalar_one()
        assert active_credential.provider_reference.startswith("deepface:v1:SFace:")
        assert len(active_credential.provider_reference) > 500

    verify_challenge = await client.post(
        f"/runtime/v1/apps/{app_id}/vision/challenges",
        json={"actionId": "action_verify", "inputs": {}},
    )
    assert verify_challenge.status_code == 200, verify_challenge.text
    verified = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_verify/execute-media",
        data={
            "executionId": "verify_execution",
            "challengeId": verify_challenge.json()["challengeId"],
            "inputs": json.dumps({"mediaReference": "media:camera_face"}),
        },
        files={"media": ("capture.jpg", b"enrolled-face", "image/jpeg")},
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["output"]["verified"] is True
    assert client.cookies.get("novy_runtime_session")
    session = await client.get(f"/runtime/v1/apps/{app_id}/auth/session")
    assert session.status_code == 200
    assert session.json()["user"]["isAnonymous"] is True

    biometric_csrf = client.cookies.get("novy_runtime_csrf")
    assert biometric_csrf
    revoked = await client.delete(
        f"/runtime/v1/apps/{app_id}/vision/credential",
        headers={"X-CSRF-Token": biometric_csrf},
    )
    assert revoked.status_code == 204
    assert client.cookies.get("novy_biometric_device") is None
    async with app.state.session_factory() as session:
        credential = (await session.execute(select(BiometricCredentialModel))).scalar_one()
        assert credential.status == "revoked"
        assert credential.provider_reference == "revoked"
    logged_out = await client.post(
        f"/runtime/v1/apps/{app_id}/auth/logout",
        headers={"X-CSRF-Token": biometric_csrf},
    )
    assert logged_out.status_code == 204

    revoked_challenge = await client.post(
        f"/runtime/v1/apps/{app_id}/vision/challenges",
        json={"actionId": "action_verify", "inputs": {}},
    )
    revoked_verification = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_verify/execute-media",
        data={
            "executionId": "revoked_verify_execution",
            "challengeId": revoked_challenge.json()["challengeId"],
            "inputs": json.dumps({"mediaReference": "media:camera_face"}),
        },
        files={"media": ("capture.jpg", b"enrolled-face", "image/jpeg")},
    )
    assert revoked_verification.status_code == 200, revoked_verification.text
    assert revoked_verification.json()["output"]["verified"] is False
