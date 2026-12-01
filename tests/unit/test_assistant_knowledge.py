from __future__ import annotations

from pathlib import Path

import pytest
from app.application.assistant.knowledge import (
    KnowledgeDocument,
    KnowledgeSection,
    index_knowledge_documents,
    retrieve_knowledge,
)
from app.domain.entities.assistant_knowledge import AssistantKnowledgeChunk
from app.infrastructure.assistant.knowledge_ingestion import load_knowledge_documents
from app.infrastructure.persistence.in_memory_assistant_knowledge import (
    InMemoryAssistantKnowledgeRepository,
)


class StubEmbeddingModel:
    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, float("autosave" in text.lower())] for text in texts]


def test_markdown_ingestion_preserves_headings_and_fenced_code(tmp_path: Path) -> None:
    document = tmp_path / "guide.md"
    document.write_text(
        """# Novy Guide

Overview.

## Configuration

```env
NOVY_ASSISTANT_MODE=local
```

Use the local mode.
""",
        encoding="utf-8",
    )

    loaded = load_knowledge_documents([str(document)])

    assert len(loaded) == 1
    assert loaded[0].sections[0].heading == "Novy Guide"
    assert loaded[0].sections[1].heading == "Novy Guide > Configuration"
    assert "NOVY_ASSISTANT_MODE=local" in loaded[0].sections[1].content


def test_bundled_design_skill_corpus_is_complete_and_has_distinct_titles() -> None:
    source = Path(__file__).parents[2] / "docs" / "design-skills"

    loaded = load_knowledge_documents([str(source)])

    skill_documents = [document for document in loaded if document.uri.endswith("/SKILL.md")]
    assert len(skill_documents) == 21
    assert len({document.title for document in skill_documents}) == 21
    assert {document.title for document in skill_documents} >= {
        "accessibility",
        "ui design",
        "web typography",
    }


@pytest.mark.asyncio
async def test_indexing_is_deterministic_and_replaces_existing_source() -> None:
    repository = InMemoryAssistantKnowledgeRepository()
    document = KnowledgeDocument(
        title="Guide",
        uri="novy-web/docs/guide.md",
        content_hash="hash",
        sections=(
            KnowledgeSection(
                heading="Autosave",
                page=None,
                content="Autosave uses an expected revision and rejects stale writes.",
            ),
        ),
    )

    first = await index_knowledge_documents(
        [document],
        embeddings=StubEmbeddingModel(),
        repository=repository,
        embedding_model="embedding-test",
    )
    first_ids = set(repository.chunks)
    second = await index_knowledge_documents(
        [document],
        embeddings=StubEmbeddingModel(),
        repository=repository,
        embedding_model="embedding-test",
    )

    assert first == (1, 1)
    assert second == (1, 1)
    assert set(repository.chunks) == first_ids


def test_hybrid_retrieval_prioritizes_exact_configuration_terms() -> None:
    chunks = [
        _chunk(
            "semantic",
            content="General project editing guidance.",
            embedding=(1.0, 0.0),
        ),
        _chunk(
            "exact",
            content="Set NOVY_ASSISTANT_MODE=local when Ollama is running.",
            embedding=(0.7, 0.7),
        ),
    ]

    results = retrieve_knowledge(
        "NOVY_ASSISTANT_MODE",
        [1.0, 0.0],
        chunks,
        embedding_model="embedding-test",
        limit=2,
    )

    assert results[0].chunk.id == "exact"
    assert results[0].reference == "S1"


def test_retrieval_returns_empty_for_unrelated_low_similarity_query() -> None:
    results = retrieve_knowledge(
        "unrelated",
        [0.0, 1.0],
        [_chunk("one", content="Autosave revisions", embedding=(1.0, 0.0))],
        embedding_model="embedding-test",
        limit=2,
    )

    assert results == []


def _chunk(chunk_id: str, *, content: str, embedding: tuple[float, ...]) -> AssistantKnowledgeChunk:
    return AssistantKnowledgeChunk(
        id=chunk_id,
        source_id="source",
        source_title="Guide",
        source_uri="guide.md",
        ordinal=0,
        heading="Configuration",
        page=None,
        content=content,
        content_hash=f"hash-{chunk_id}",
        embedding_model="embedding-test",
        embedding=embedding,
    )
