"""API coverage for generated-application RAG configuration and execution."""

from __future__ import annotations

import io
import json
import zipfile

import httpx
import pytest
from app.domain.entities.rag import RagChatResult, RagMessage, RagProfile
from app.infrastructure.persistence.models import RagChunkModel, RagDocumentModel
from fastapi import FastAPI
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select

from tests.conftest import csrf_headers
from tests.manifest_fixtures import rag_manifest, runtime_upload_manifest

REGISTER_PAYLOAD = {
    "displayName": "RAG Builder",
    "email": "rag-runtime@example.com",
    "password": "Password1",
}

_DIMENSIONS = 4


class StubEmbeddingProvider:
    async def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        del model
        return [_vector(text) for text in texts]

    async def aclose(self) -> None:
        return None


class StubChatProvider:
    async def complete(
        self,
        messages: list[RagMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> RagChatResult:
        del messages, model, temperature, max_tokens
        return RagChatResult(content="Grounded answer", finish_reason="stop")

    async def aclose(self) -> None:
        return None


class StubProfileRegistry:
    def __init__(self) -> None:
        self.embedding = StubEmbeddingProvider()
        self.chat = StubChatProvider()

    def _profiles(self) -> tuple[RagProfile, ...]:
        return (
            RagProfile(
                id="ollama-embedding",
                name="Ollama Embeddings",
                capability="embedding",
                provider="ollama",
                models=("embedding-test",),
                default_model="embedding-test",
                location="local",
                cost_warning=False,
                usage_note="Local.",
                available=True,
                embedding_dimensions=_DIMENSIONS,
            ),
            RagProfile(
                id="ollama-chat",
                name="Ollama Chat",
                capability="chat",
                provider="ollama",
                models=("chat-test",),
                default_model="chat-test",
                location="local",
                cost_warning=False,
                usage_note="Local.",
                available=True,
            ),
            RagProfile(
                id="postgres-vector",
                name="Novy Vector Store",
                capability="vector",
                provider="postgresql",
                models=(),
                default_model=None,
                location="backend",
                cost_warning=False,
                usage_note="Backend.",
                available=True,
                embedding_dimensions=_DIMENSIONS,
            ),
            RagProfile(
                id="postgres-memory",
                name="Novy Memory",
                capability="memory",
                provider="postgresql",
                models=(),
                default_model=None,
                location="backend",
                cost_warning=False,
                usage_note="Backend.",
                available=True,
            ),
        )

    def list_profiles(self, capability: str | None = None) -> tuple[RagProfile, ...]:
        return tuple(
            item for item in self._profiles() if capability is None or item.capability == capability
        )

    def require(self, profile_id: str, capability: str) -> RagProfile:
        profile = next(
            (
                item
                for item in self._profiles()
                if item.id == profile_id and item.capability == capability
            ),
            None,
        )
        if profile is None or not profile.available:
            from app.domain.errors import RagProfileNotFoundError

            raise RagProfileNotFoundError()
        return profile

    def ensure_enabled(self) -> None:
        return None

    def resolve_model(self, profile_id: str, capability: str, requested: str) -> str:
        profile = self.require(profile_id, capability)
        model = requested.strip() or profile.default_model or ""
        if not model or model not in profile.models:
            from app.domain.errors import RagModelNotAllowedError

            raise RagModelNotAllowedError()
        return model

    def embedding_provider(self, profile_id: str) -> StubEmbeddingProvider:
        self.require(profile_id, "embedding")
        return self.embedding

    def reranking_provider(self, profile_id: str) -> StubEmbeddingProvider:
        self.require(profile_id, "reranking")
        return self.embedding

    def chat_provider(self, profile_id: str) -> StubChatProvider:
        self.require(profile_id, "chat")
        return self.chat


def _vector(text: str) -> list[float]:
    lowered = text.lower()
    vector = [float(len(lowered)), 0.0, 0.0, 0.0]
    if "alpha" in lowered:
        vector[1] = 1.0
    return vector


def _pdf_bytes(text: str) -> bytes:
    """Build a minimal one-page PDF whose page contains extractable text."""
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 /MediaBox [0 0 612 792] >>",
        b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    buffer = io.BytesIO()
    buffer.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(buffer.tell())
        buffer.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref_offset = buffer.tell()
    buffer.write(b"xref\n0 %d\n" % (len(objects) + 1))
    buffer.write(b"0000000000 65535 f \n")
    for offset in offsets:
        buffer.write(b"%010d 00000 n \n" % offset)
    buffer.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF"
        % (len(objects) + 1, xref_offset)
    )
    buffer.seek(0)
    return buffer.getvalue()


def _encrypt_pdf_bytes(content: bytes, user_password: str) -> bytes:
    """Encrypt a PDF copy, allowing permission-only encryption with an empty password."""
    reader = PdfReader(io.BytesIO(content), strict=True)
    writer = PdfWriter()
    writer.add_page(reader.pages[0])
    writer.encrypt(
        user_password=user_password, owner_password=user_password or None, use_128bit=False
    )
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


async def _publish_rag_app(
    client: httpx.AsyncClient,
    manifest: dict[str, object] | None = None,
    *,
    runtime_preview: bool = False,
) -> str:
    registered = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert registered.status_code == 201
    manifest = manifest or rag_manifest()
    project = manifest["project"]
    imported = await client.post(
        "/api/v1/projects/import",
        headers=csrf_headers(client),
        json={
            "project": project,
            "appData": {"databases": [], "collections": [], "records": []},
        },
    )
    assert imported.status_code == 201, imported.text
    if runtime_preview:
        prepared = await client.post(
            "/api/v1/exports/runtime-preview",
            headers=csrf_headers(client),
            json=manifest,
        )
        assert prepared.status_code == 200, prepared.text
        return str(prepared.json()["appId"])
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
async def test_profile_discovery_requires_a_builder_session(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/api/v1/runtime-profiles")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_required"


@pytest.mark.api
async def test_profile_discovery_reports_locality_and_cost(
    client: httpx.AsyncClient,
) -> None:
    registered = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert registered.status_code == 201

    response = await client.get("/api/v1/runtime-profiles")

    assert response.status_code == 200, response.text
    profiles = {item["id"]: item for item in response.json()["profiles"]}
    assert profiles["ollama-chat"]["location"] == "local"
    assert profiles["ollama-chat"]["costWarning"] is False
    assert profiles["openrouter-chat"]["location"] == "remote"
    assert profiles["openrouter-chat"]["costWarning"] is True
    assert profiles["postgres-vector"]["location"] == "backend"
    assert "apiKey" not in response.text.lower()


@pytest.mark.api
async def test_profile_discovery_filters_by_capability(
    client: httpx.AsyncClient,
) -> None:
    registered = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert registered.status_code == 201

    response = await client.get("/api/v1/runtime-profiles?capability=embedding")

    assert response.status_code == 200
    capabilities = {item["capability"] for item in response.json()["profiles"]}
    assert capabilities == {"embedding"}


@pytest.mark.api
async def test_file_sources_are_owner_scoped_and_listed(
    client: httpx.AsyncClient,
) -> None:
    registered = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert registered.status_code == 201
    template = {
        "id": "template_blank",
        "name": "Blank",
        "description": "Empty",
        "screens": [],
    }
    project = await client.post(
        "/api/v1/projects",
        headers=csrf_headers(client),
        json={"name": "RAG Project", "template": template},
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    uploaded = await client.post(
        f"/api/v1/projects/{project_id}/rag/files",
        headers=csrf_headers(client),
        files={"file": ("notes.txt", b"Alpha handbook content", "text/plain")},
    )

    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert body["filename"] == "notes.txt"
    assert body["projectId"] == project_id
    assert "extractedText" not in body

    listed = await client.get(f"/api/v1/projects/{project_id}/rag/files")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["files"]] == [body["id"]]

    deleted = await client.delete(
        f"/api/v1/projects/{project_id}/rag/files/{body['id']}",
        headers=csrf_headers(client),
    )
    assert deleted.status_code == 204

    empty = await client.get(f"/api/v1/projects/{project_id}/rag/files")
    assert empty.json()["files"] == []


@pytest.mark.api
async def test_file_source_upload_rejects_unsupported_media(
    client: httpx.AsyncClient,
) -> None:
    registered = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert registered.status_code == 201
    template = {
        "id": "template_blank",
        "name": "Blank",
        "description": "Empty",
        "screens": [],
    }
    project = await client.post(
        "/api/v1/projects",
        headers=csrf_headers(client),
        json={"name": "RAG Project", "template": template},
    )
    project_id = project.json()["id"]

    response = await client.post(
        f"/api/v1/projects/{project_id}/rag/files",
        headers=csrf_headers(client),
        files={"file": ("payload.bin", b"\x00\x01\x02", "application/octet-stream")},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "rag_source_unsupported"


@pytest.mark.api
async def test_runtime_rag_actions_fail_closed_when_rag_is_disabled(
    client: httpx.AsyncClient,
) -> None:
    app_id = await _publish_rag_app(client)

    response = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_load/execute",
        json={"executionId": "execution_1", "inputs": {}},
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "rag_not_configured"


@pytest.mark.api
async def test_runtime_rag_execution_indexes_documents_and_answers_questions(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.rag_profile_registry = StubProfileRegistry()
    app_id = await _publish_rag_app(client)

    indexed = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_store/execute",
        json={"executionId": "execution_store", "inputs": {}},
    )
    assert indexed.status_code == 200, indexed.text
    assert indexed.json()["output"]["insertedCount"] == 1

    async with app.state.session_factory() as session:
        documents = (await session.execute(select(RagDocumentModel))).scalars().all()
        chunks = (await session.execute(select(RagChunkModel))).scalars().all()
    assert len(documents) == 1
    assert len(chunks) == 1

    answered = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_agent/execute",
        json={
            "executionId": "execution_agent",
            "inputs": {"question": "What is alpha?"},
        },
    )
    assert answered.status_code == 200, answered.text
    output = answered.json()["output"]
    assert output["answer"] == "Grounded answer"
    assert output["citations"][0]["reference"] == "S1"
    assert output["citations"][0]["documentId"] == "doc_1"


@pytest.mark.api
async def test_runtime_rag_rejects_undeclared_inputs(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.rag_profile_registry = StubProfileRegistry()
    app_id = await _publish_rag_app(client)

    response = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_load/execute",
        json={
            "executionId": "execution_undeclared",
            "inputs": {"unexpected": "value"},
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_runtime_input"


@pytest.mark.api
async def test_public_runtime_document_upload_extracts_and_discards_binary(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.settings.rag_mode = "development"
    app.state.rag_profile_registry = StubProfileRegistry()
    app_id = await _publish_rag_app(
        client,
        runtime_upload_manifest(),
        runtime_preview=True,
    )

    response = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_document_upload/execute-upload",
        data={
            "executionId": "upload_execution_1",
            "inputs": json.dumps({"mediaReference": "media:runtime_file_input"}),
        },
        files={"file": ("handbook.txt", b"Alpha handbook content", "text/plain")},
    )

    assert response.status_code == 200, response.text
    output = response.json()["output"]
    assert output["sourceId"].startswith("rag_file_")
    assert output["filename"] == "handbook.txt"
    assert "Alpha handbook content" not in response.text

    indexed = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_store/execute",
        json={"executionId": "index_upload_1", "inputs": {"$previous": output}},
    )
    assert indexed.status_code == 200, indexed.text
    assert indexed.json()["output"]["insertedCount"] == 1
    assert indexed.json()["output"]["chunkCount"] == 1

    answered = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_agent/execute",
        json={"executionId": "ask_upload_1", "inputs": {"question": "What is alpha?"}},
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["output"]["answer"] == "Grounded answer"
    assert answered.json()["output"]["citations"][0]["documentId"]

    listed = await client.get("/api/v1/projects/project_rag/rag/files")
    assert listed.status_code == 200
    assert listed.json()["files"][0]["filename"] == "handbook.txt"
    assert "extractedText" not in listed.text


@pytest.mark.api
async def test_runtime_document_upload_is_idempotent(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.settings.rag_mode = "development"
    app_id = await _publish_rag_app(client, runtime_upload_manifest())
    request = {
        "data": {
            "executionId": "upload_repeat",
            "inputs": json.dumps({"mediaReference": "media:runtime_file_input"}),
        },
        "files": {"file": ("notes.txt", b"Same content", "text/plain")},
    }

    first = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_document_upload/execute-upload", **request
    )
    second = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_document_upload/execute-upload", **request
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["output"] == second.json()["output"]


@pytest.mark.api
async def test_public_runtime_document_upload_accepts_empty_password_encrypted_pdf(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.settings.rag_mode = "development"
    app.state.rag_profile_registry = StubProfileRegistry()
    app_id = await _publish_rag_app(
        client,
        runtime_upload_manifest(),
        runtime_preview=True,
    )

    response = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_document_upload/execute-upload",
        data={
            "executionId": "upload_encrypted_pdf",
            "inputs": json.dumps({"mediaReference": "media:runtime_file_input"}),
        },
        files={
            "file": (
                "handbook.pdf",
                _encrypt_pdf_bytes(_pdf_bytes("Alpha handbook"), ""),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 200, response.text
    output = response.json()["output"]
    assert output["sourceId"].startswith("rag_file_")
    assert output["filename"] == "handbook.pdf"
    assert output["mediaType"] == "application/pdf"


@pytest.mark.api
async def test_public_runtime_document_upload_rejects_password_protected_pdf(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.settings.rag_mode = "development"
    app.state.rag_profile_registry = StubProfileRegistry()
    app_id = await _publish_rag_app(
        client,
        runtime_upload_manifest(),
        runtime_preview=True,
    )

    response = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_document_upload/execute-upload",
        data={
            "executionId": "upload_protected_pdf",
            "inputs": json.dumps({"mediaReference": "media:runtime_file_input"}),
        },
        files={
            "file": (
                "handbook.pdf",
                _encrypt_pdf_bytes(_pdf_bytes("Alpha handbook"), "secret"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "rag_source_unsupported"


@pytest.mark.api
async def test_runtime_document_upload_rejects_unsupported_and_oversized_files(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.settings.rag_mode = "development"
    app.state.settings.rag_max_file_bytes = 8
    app_id = await _publish_rag_app(client, runtime_upload_manifest())
    form = {
        "executionId": "upload_invalid",
        "inputs": json.dumps({"mediaReference": "media:runtime_file_input"}),
    }

    unsupported = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_document_upload/execute-upload",
        data=form,
        files={"file": ("bad.bin", b"abc", "application/octet-stream")},
    )
    oversized = await client.post(
        f"/runtime/v1/apps/{app_id}/actions/action_document_upload/execute-upload",
        data={**form, "executionId": "upload_oversized"},
        files={"file": ("large.txt", b"0123456789", "text/plain")},
    )

    assert unsupported.status_code == 422
    assert unsupported.json()["error"]["code"] == "rag_source_unsupported"
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "rag_source_too_large"
