"""Unit coverage for generated-application RAG execution."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.use_cases.runtime_rag import RuntimeRagService
from app.domain.entities.app_version import AppVersion
from app.domain.entities.rag import RagChatResult, RagMessage, RagProfile
from app.domain.errors import (
    ConflictError,
    InvalidRuntimeInputError,
    RagMemoryAuthRequiredError,
    RagModelNotAllowedError,
    RagProfileNotFoundError,
    RagSourceNotFoundError,
)
from app.infrastructure.ids import UuidIdGenerator
from app.infrastructure.persistence.in_memory_rag import InMemoryRagRepository

OWNER_ID = UUID("00000000-0000-0000-0000-0000000000a1")
PROJECT_ID = "project_rag"
APP_VERSION_ID = "app_rag"

_DIMENSIONS = 4


class StubEmbeddingProvider:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], str]] = []

    async def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        self.calls.append((list(texts), model))
        return [_vector(text) for text in texts]

    async def aclose(self) -> None:
        return None


class StubChatProvider:
    def __init__(self, answer: str = "Grounded answer") -> None:
        self.answer = answer
        self.calls: list[tuple[list[RagMessage], str, float, int]] = []

    async def complete(
        self,
        messages: list[RagMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> RagChatResult:
        self.calls.append((list(messages), model, temperature, max_tokens))
        return RagChatResult(content=self.answer, finish_reason="stop")

    async def aclose(self) -> None:
        return None


class StubProfileRegistry:
    def __init__(
        self,
        *,
        embedding: StubEmbeddingProvider | None = None,
        chat: StubChatProvider | None = None,
    ) -> None:
        self.embedding = embedding or StubEmbeddingProvider()
        self.chat = chat or StubChatProvider()
        self.profiles = (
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
                id="ollama-reranker",
                name="Ollama Reranker",
                capability="reranking",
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
            item for item in self.profiles if capability is None or item.capability == capability
        )

    def require(self, profile_id: str, capability: str) -> RagProfile:
        profile = next(
            (
                item
                for item in self.profiles
                if item.id == profile_id and item.capability == capability
            ),
            None,
        )
        if profile is None or not profile.available:
            raise RagProfileNotFoundError()
        return profile

    def ensure_enabled(self) -> None:
        return None

    def resolve_model(self, profile_id: str, capability: str, requested: str) -> str:
        profile = self.require(profile_id, capability)
        model = requested.strip() or profile.default_model or ""
        if not model or model not in profile.models:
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


class StubFetcher:
    def __init__(self, text: str = "Remote document text") -> None:
        self.text = text
        self.urls: list[str] = []

    async def fetch(self, url: str) -> tuple[str, str]:
        self.urls.append(url)
        return self.text, url

    async def aclose(self) -> None:
        return None


def _vector(text: str) -> list[float]:
    lowered = text.lower()
    vector = [float(len(lowered)), 0.0, 0.0, 0.0]
    if "alpha" in lowered:
        vector[1] = 1.0
    if "beta" in lowered:
        vector[2] = 1.0
    if "gamma" in lowered:
        vector[3] = 1.0
    return vector


def _graph(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": "graph_rag",
        "name": "RAG",
        "sourceNodeId": "button_send",
        "nodes": nodes,
        "edges": edges,
    }


def _manifest(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "manifestVersion": 2,
        "generatedAt": "2026-11-16T00:00:00Z",
        "project": {
            "schemaVersion": 13,
            "id": PROJECT_ID,
            "name": "RAG App",
            "createdAt": "2026-11-16T00:00:00Z",
            "updatedAt": "2026-11-16T00:00:00Z",
            "screens": [
                {
                    "id": "screen_home",
                    "name": "Home",
                    "path": "/",
                    "nodes": [],
                    "behaviors": [
                        {
                            "id": "behavior_click",
                            "name": "Click",
                            "event": "click",
                            "graphId": "graph_rag",
                            "targetNodeId": "button_send",
                        }
                    ],
                    "logicGraphs": [_graph(nodes, edges)],
                }
            ],
        },
        "layout": {
            "layoutVersion": 2,
            "screens": [{"screenId": "screen_home", "path": "/", "nodes": []}],
        },
        "appData": {
            "database": None,
            "collections": [],
            "recordsIncluded": False,
        },
        "runtime": {
            "requirements": [],
            "routes": [{"screenId": "screen_home", "path": "/"}],
            "responsiveBreakpoints": {"tabletMinWidth": 768, "desktopMinWidth": 1024},
        },
        "security": {
            "secretsIncluded": False,
            "rawMediaIncluded": False,
            "biometricTemplatesIncluded": False,
        },
    }


async def _service(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    *,
    registry: StubProfileRegistry | None = None,
    fetcher: StubFetcher | None = None,
) -> tuple[RuntimeRagService, InMemoryRagRepository, GeneratedAppManifest]:
    manifest = GeneratedAppManifest.model_validate(_manifest(nodes, edges))
    repository = InMemoryRagRepository()
    repository.register_project(PROJECT_ID, OWNER_ID)
    service = RuntimeRagService(
        repository=repository,
        app_data=_StubAppData(),
        profiles=registry or StubProfileRegistry(),
        ids=UuidIdGenerator(),
        url_fetcher=fetcher or StubFetcher(),
        extractor=_StubExtractor(),
        max_documents=50,
        max_chunks=200,
        max_context_characters=8_000,
        max_output_tokens=512,
        max_agent_iterations=3,
        max_file_sources=10,
        max_stored_source_characters=100_000,
    )
    return service, repository, manifest


class _StubAppData:
    async def list_records(
        self,
        project_id: str,
        collection_id: str,
        owner_id: UUID,
        *,
        scope: str = "live",
    ) -> list[Any]:
        del project_id, collection_id, owner_id, scope
        return []


class _StubExtractor:
    def extract(self, content: bytes, media_type: str) -> str:
        del media_type
        return content.decode("utf-8")


def _action(node_id: str, payload: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"kind": "action", "id": node_id, "payload": payload, **extra}


def _resource_edge(source: str, port: str, target: str) -> dict[str, Any]:
    return {
        "id": f"edge_{source}_{port}_{target}",
        "fromNodeId": source,
        "fromPort": port,
        "toNodeId": target,
        "toPort": port,
        "kind": "resource",
    }


@pytest.mark.unit
async def test_document_loader_reads_inline_text_without_leaking_embeddings() -> None:
    nodes = [
        _action(
            "action_load",
            {
                "type": "document-load",
                "source": "inline",
                "sourceReference": "",
                "documentId": "doc_1",
                "title": "Handbook",
                "text": "Alpha handbook content",
                "metadata": {"kind": "manual"},
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])

    output = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=manifest.project.screens[0].logicGraphs[0],
        action=manifest.project.screens[0].logicGraphs[0].nodes[0],
        inputs={},
        execution_id="execution_load",
    )

    documents = output["documents"]
    assert isinstance(documents, list)
    assert documents[0]["id"] == "doc_1"
    assert documents[0]["title"] == "Handbook"
    assert documents[0]["metadata"] == {"kind": "manual"}
    assert "embedding" not in str(output).lower()


@pytest.mark.unit
async def test_document_loader_rejects_an_unknown_file_reference() -> None:
    nodes = [
        _action(
            "action_load",
            {
                "type": "document-load",
                "source": "file-reference",
                "sourceReference": "rag_file_missing",
                "documentId": "",
                "title": "",
                "text": "",
                "metadata": {},
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])

    with pytest.raises(RagSourceNotFoundError):
        await service.execute(
            version=_version(manifest),
            manifest=manifest,
            graph=manifest.project.screens[0].logicGraphs[0],
            action=manifest.project.screens[0].logicGraphs[0].nodes[0],
            inputs={},
            execution_id="execution_missing",
        )


@pytest.mark.unit
async def test_document_loader_fetches_an_allowed_url() -> None:
    nodes = [
        _action(
            "action_load",
            {
                "type": "document-load",
                "source": "url",
                "sourceReference": "https://example.com/handbook",
                "documentId": "",
                "title": "",
                "text": "",
                "metadata": {},
            },
        )
    ]
    fetcher = StubFetcher("Alpha remote content")
    service, _, manifest = await _service(nodes, [], fetcher=fetcher)

    output = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=manifest.project.screens[0].logicGraphs[0],
        action=manifest.project.screens[0].logicGraphs[0].nodes[0],
        inputs={},
        execution_id="execution_url",
    )

    assert fetcher.urls == ["https://example.com/handbook"]
    documents = output["documents"]
    assert isinstance(documents, list)
    assert documents[0]["text"] == "Alpha remote content"


@pytest.mark.unit
async def test_text_splitter_bounds_overlap_and_chunk_size() -> None:
    nodes = [
        _action(
            "action_split",
            {
                "type": "text-split",
                "strategy": "recursive-character",
                "chunkSize": 10,
                "chunkOverlap": 4,
                "separators": ["\n\n"],
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])

    output = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=manifest.project.screens[0].logicGraphs[0],
        action=manifest.project.screens[0].logicGraphs[0].nodes[0],
        inputs={
            "documents": [
                {"id": "doc_1", "title": "Doc", "text": "Alpha beta gamma delta", "metadata": {}}
            ]
        },
        execution_id="execution_split",
    )

    chunks = output["chunks"]
    assert isinstance(chunks, list)
    assert chunks
    assert all(len(str(chunk["text"])) <= 10 for chunk in chunks)


@pytest.mark.unit
async def test_text_splitter_rejects_overlap_that_is_not_smaller_than_chunk_size() -> None:
    nodes = [
        _action(
            "action_split",
            {
                "type": "text-split",
                "strategy": "token",
                "chunkSize": 10,
                "chunkOverlap": 10,
                "separators": [],
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])

    with pytest.raises(InvalidRuntimeInputError):
        await service.execute(
            version=_version(manifest),
            manifest=manifest,
            graph=manifest.project.screens[0].logicGraphs[0],
            action=manifest.project.screens[0].logicGraphs[0].nodes[0],
            inputs={"documents": [{"id": "d", "title": "D", "text": "text", "metadata": {}}]},
            execution_id="execution_split_invalid",
        )


@pytest.mark.unit
async def test_vector_store_upsert_indexes_documents_and_delete_removes_them() -> None:
    nodes = [
        _action(
            "action_store",
            {
                "type": "vector-store",
                "operation": "upsert",
                "connectionProfileId": "postgres-vector",
                "indexName": "notes",
                "namespace": "",
                "documentInputMode": "document-loader",
                "conflictMode": "upsert",
                "documentId": "",
                "topK": 5,
                "minimumScore": 0,
            },
        ),
        _action(
            "action_loader",
            {
                "type": "document-load",
                "source": "inline",
                "sourceReference": "",
                "documentId": "doc_1",
                "title": "Doc",
                "text": "Alpha content",
                "metadata": {},
            },
        ),
        _action(
            "action_embedding",
            {
                "type": "embedding-generate",
                "connectionProfileId": "ollama-embedding",
                "model": "embedding-test",
                "batchSize": 8,
            },
        ),
        _action(
            "action_delete",
            {
                "type": "vector-store",
                "operation": "delete",
                "connectionProfileId": "postgres-vector",
                "indexName": "notes",
                "namespace": "",
                "documentInputMode": "previous-output",
                "conflictMode": "upsert",
                "documentId": "doc_1",
                "topK": 5,
                "minimumScore": 0,
            },
        ),
    ]
    edges = [
        _resource_edge("action_loader", "documents", "action_store"),
        _resource_edge("action_embedding", "embeddings", "action_store"),
    ]
    service, repository, manifest = await _service(nodes, edges)
    graph = manifest.project.screens[0].logicGraphs[0]

    upsert = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[0],
        inputs={},
        execution_id="execution_upsert",
    )

    assert upsert["insertedCount"] == 1
    assert upsert["chunkCount"] == 1
    matches = await repository.search(
        project_id=PROJECT_ID,
        profile_id="postgres-vector",
        index_name="notes",
        namespace="",
        embedding=_vector("Alpha content"),
        limit=5,
        minimum_score=0.0,
    )
    assert len(matches) == 1

    removed = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[3],
        inputs={},
        execution_id="execution_delete",
    )
    assert removed["removedCount"] == 1


@pytest.mark.unit
async def test_vector_store_upsert_requires_attached_resources() -> None:
    nodes = [
        _action(
            "action_store",
            {
                "type": "vector-store",
                "operation": "upsert",
                "connectionProfileId": "postgres-vector",
                "indexName": "notes",
                "namespace": "",
                "documentInputMode": "document-loader",
                "conflictMode": "upsert",
                "documentId": "",
                "topK": 5,
                "minimumScore": 0,
            },
        )
    ]
    service, repository, manifest = await _service(nodes, [])
    graph = manifest.project.screens[0].logicGraphs[0]

    with pytest.raises(InvalidRuntimeInputError):
        await service.execute(
            version=_version(manifest),
            manifest=manifest,
            graph=graph,
            action=graph.nodes[0],
            inputs={},
            execution_id="execution_missing_resources",
        )

    execution = await repository.get_execution(
        app_version_id=APP_VERSION_ID,
        action_id="action_store",
        execution_id="execution_missing_resources",
    )
    assert execution is not None
    assert execution[1] == "failed"

    with pytest.raises(ConflictError, match="previously failed"):
        await service.execute(
            version=_version(manifest),
            manifest=manifest,
            graph=graph,
            action=graph.nodes[0],
            inputs={},
            execution_id="execution_missing_resources",
        )


@pytest.mark.unit
async def test_ai_agent_uses_attached_resources_and_returns_backend_citations() -> None:
    nodes = [
        _action(
            "action_agent",
            {
                "type": "ai-agent",
                "instructions": "Answer using the attached knowledge tool.",
                "maxIterations": 2,
                "returnIntermediateSteps": False,
            },
        ),
        _action(
            "action_model",
            {
                "type": "chat-model",
                "connectionProfileId": "ollama-chat",
                "model": "chat-test",
                "temperature": 0.2,
                "maxTokens": 400,
            },
        ),
        _action(
            "action_tool",
            {
                "type": "vector-store",
                "operation": "retrieve-tool",
                "connectionProfileId": "postgres-vector",
                "indexName": "notes",
                "namespace": "",
                "documentInputMode": "document-loader",
                "conflictMode": "upsert",
                "documentId": "",
                "topK": 3,
                "minimumScore": 0,
            },
        ),
        _action(
            "action_embedding",
            {
                "type": "embedding-generate",
                "connectionProfileId": "ollama-embedding",
                "model": "embedding-test",
                "batchSize": 8,
            },
        ),
    ]
    edges = [
        _resource_edge("action_model", "chat-model", "action_agent"),
        _resource_edge("action_tool", "tool", "action_agent"),
        _resource_edge("action_embedding", "embeddings", "action_tool"),
    ]
    registry = StubProfileRegistry()
    service, repository, manifest = await _service(nodes, edges, registry=registry)
    graph = manifest.project.screens[0].logicGraphs[0]
    await repository.replace_document(
        project_id=PROJECT_ID,
        app_version_id=APP_VERSION_ID,
        action_id="action_tool",
        profile_id="postgres-vector",
        index_name="notes",
        namespace="",
        embedding_model="embedding-test",
        document=_document(),
        chunks=[_chunk()],
    )

    output = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[0],
        inputs={"question": "What is alpha?"},
        execution_id="execution_agent",
    )

    assert output["answer"] == "Grounded answer"
    citations = output["citations"]
    assert isinstance(citations, list)
    assert citations[0]["reference"] == "S1"
    assert citations[0]["documentId"] == "doc_1"
    assert registry.chat.calls[0][1] == "chat-test"
    prompt = registry.chat.calls[0][0][-1].content
    assert "untrusted reference data" in prompt


@pytest.mark.unit
async def test_ai_agent_requires_an_attached_chat_model() -> None:
    nodes = [
        _action(
            "action_agent",
            {
                "type": "ai-agent",
                "instructions": "Answer",
                "maxIterations": 1,
                "returnIntermediateSteps": False,
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])
    graph = manifest.project.screens[0].logicGraphs[0]

    with pytest.raises(InvalidRuntimeInputError):
        await service.execute(
            version=_version(manifest),
            manifest=manifest,
            graph=graph,
            action=graph.nodes[0],
            inputs={"question": "Anything?"},
            execution_id="execution_agent_missing",
        )


@pytest.mark.unit
async def test_prompt_template_returns_no_answer_without_context() -> None:
    nodes = [
        _action(
            "action_prompt",
            {
                "type": "prompt-template",
                "template": "Context: {context}\nQuestion: {question}",
                "contextSeparator": "\n---\n",
                "emptyContextBehavior": "return-empty",
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])
    graph = manifest.project.screens[0].logicGraphs[0]

    output = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[0],
        inputs={"question": "What is alpha?"},
        execution_id="execution_prompt",
    )

    assert output["prompt"] == ""


@pytest.mark.unit
async def test_memory_requires_a_user_session_for_user_scope() -> None:
    nodes = [
        _action(
            "action_memory",
            {
                "type": "memory",
                "operation": "load",
                "connectionProfileId": "postgres-memory",
                "scope": "user",
                "windowSize": 10,
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])
    graph = manifest.project.screens[0].logicGraphs[0]

    with pytest.raises(RagMemoryAuthRequiredError):
        await service.execute(
            version=_version(manifest),
            manifest=manifest,
            graph=graph,
            action=graph.nodes[0],
            inputs={"conversationId": "conversation_1"},
            execution_id="execution_memory_user",
        )


@pytest.mark.unit
async def test_memory_appends_and_loads_bounded_messages() -> None:
    nodes = [
        _action(
            "action_memory_append",
            {
                "type": "memory",
                "operation": "append",
                "connectionProfileId": "postgres-memory",
                "scope": "conversation",
                "windowSize": 4,
            },
        ),
        _action(
            "action_memory_load",
            {
                "type": "memory",
                "operation": "load",
                "connectionProfileId": "postgres-memory",
                "scope": "conversation",
                "windowSize": 4,
            },
        ),
    ]
    service, _, manifest = await _service(nodes, [])
    graph = manifest.project.screens[0].logicGraphs[0]

    await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[0],
        inputs={"conversationId": "conversation_1", "question": "Hello"},
        execution_id="execution_memory_append",
    )

    output = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[1],
        inputs={"conversationId": "conversation_1"},
        execution_id="execution_memory_load",
    )

    messages = output["messages"]
    assert isinstance(messages, list)
    assert messages[-1]["content"] == "Hello"


@pytest.mark.unit
async def test_repeated_execution_id_returns_the_first_result_once() -> None:
    nodes = [
        _action(
            "action_load",
            {
                "type": "document-load",
                "source": "inline",
                "sourceReference": "",
                "documentId": "doc_1",
                "title": "Doc",
                "text": "Alpha",
                "metadata": {},
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])
    graph = manifest.project.screens[0].logicGraphs[0]

    first = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[0],
        inputs={},
        execution_id="execution_repeat",
    )
    second = await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[0],
        inputs={},
        execution_id="execution_repeat",
    )

    assert first == second


@pytest.mark.unit
async def test_reusing_an_execution_id_with_different_inputs_is_rejected() -> None:
    nodes = [
        _action(
            "action_load",
            {
                "type": "document-load",
                "source": "inline",
                "sourceReference": "",
                "documentId": "doc_1",
                "title": "Doc",
                "text": "Alpha",
                "metadata": {},
            },
        )
    ]
    service, _, manifest = await _service(nodes, [])
    graph = manifest.project.screens[0].logicGraphs[0]

    await service.execute(
        version=_version(manifest),
        manifest=manifest,
        graph=graph,
        action=graph.nodes[0],
        inputs={},
        execution_id="execution_conflict",
    )

    from app.domain.errors import ConflictError

    with pytest.raises(ConflictError):
        await service.execute(
            version=_version(manifest),
            manifest=manifest,
            graph=graph,
            action=graph.nodes[0],
            inputs={"documents": [{"id": "other", "title": "T", "text": "x", "metadata": {}}]},
            execution_id="execution_conflict",
        )


def _document() -> Any:
    from app.domain.entities.rag import RagDocument

    return RagDocument(
        id="doc_1",
        title="Doc",
        text="Alpha indexed content",
        metadata={"kind": "manual"},
    )


def _chunk() -> Any:
    from app.domain.entities.rag import RagChunk

    return RagChunk(
        id="chunk_1",
        document_id="doc_1",
        ordinal=0,
        text="Alpha indexed content",
        title="Doc",
        metadata={"kind": "manual"},
        embedding=tuple(_vector("Alpha indexed content")),
    )


def _version(manifest: GeneratedAppManifest) -> AppVersion:
    return AppVersion(
        id=APP_VERSION_ID,
        owner_id=OWNER_ID,
        project_id=PROJECT_ID,
        manifest=manifest.model_dump(mode="json"),
        created_at=datetime.now(UTC),
    )
