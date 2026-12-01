"""Curated-document chunking, indexing, and hybrid retrieval."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from hashlib import sha256

from app.application.ports.assistant_model import AssistantEmbeddingModel
from app.domain.entities.assistant_knowledge import (
    AssistantKnowledgeChunk,
    AssistantKnowledgeSource,
)
from app.domain.repositories.assistant_knowledge_repository import AssistantKnowledgeRepository

_TOKEN_PATTERN = re.compile(r"[a-z0-9_./:-]+")


@dataclass(frozen=True, slots=True)
class KnowledgeSection:
    heading: str | None
    page: int | None
    content: str


@dataclass(frozen=True, slots=True)
class KnowledgeDocument:
    title: str
    uri: str
    content_hash: str
    sections: tuple[KnowledgeSection, ...]


@dataclass(frozen=True, slots=True)
class RetrievedKnowledge:
    reference: str
    chunk: AssistantKnowledgeChunk
    score: float


async def index_knowledge_documents(
    documents: list[KnowledgeDocument],
    *,
    embeddings: AssistantEmbeddingModel,
    repository: AssistantKnowledgeRepository,
    embedding_model: str,
    batch_size: int = 16,
) -> tuple[int, int]:
    source_count = 0
    chunk_count = 0
    for document in documents:
        source_id = _stable_id("knowledge_source", document.uri)
        drafts = _chunk_document(document)
        vectors: list[list[float]] = []
        for start in range(0, len(drafts), batch_size):
            batch = drafts[start : start + batch_size]
            vectors.extend(
                await embeddings.embed(
                    [_embedding_text(heading, content) for heading, _, content in batch]
                )
            )
        chunks = [
            AssistantKnowledgeChunk(
                id=_stable_id("knowledge_chunk", source_id, str(ordinal), _content_hash(content)),
                source_id=source_id,
                source_title=document.title,
                source_uri=document.uri,
                ordinal=ordinal,
                heading=heading,
                page=page,
                content=content,
                content_hash=_content_hash(content),
                embedding_model=embedding_model,
                embedding=tuple(vector),
            )
            for ordinal, ((heading, page, content), vector) in enumerate(
                zip(drafts, vectors, strict=True)
            )
        ]
        await repository.replace_source(
            AssistantKnowledgeSource(
                id=source_id,
                title=document.title,
                uri=document.uri,
                content_hash=document.content_hash,
            ),
            chunks,
        )
        source_count += 1
        chunk_count += len(chunks)
    return source_count, chunk_count


def retrieve_knowledge(
    query: str,
    query_embedding: list[float],
    chunks: list[AssistantKnowledgeChunk],
    *,
    embedding_model: str,
    limit: int,
) -> list[RetrievedKnowledge]:
    candidates = [
        chunk
        for chunk in chunks
        if chunk.embedding_model == embedding_model and len(chunk.embedding) == len(query_embedding)
    ]
    if not candidates:
        return []
    semantic = {
        chunk.id: _cosine_similarity(query_embedding, list(chunk.embedding)) for chunk in candidates
    }
    lexical = {chunk.id: _lexical_score(query, chunk) for chunk in candidates}
    if max(semantic.values(), default=0.0) < 0.18 and max(lexical.values(), default=0.0) <= 0:
        return []

    semantic_rank = {
        chunk.id: rank
        for rank, chunk in enumerate(
            sorted(candidates, key=lambda item: semantic[item.id], reverse=True),
            start=1,
        )
    }
    lexical_rank = {
        chunk.id: rank
        for rank, chunk in enumerate(
            sorted(candidates, key=lambda item: lexical[item.id], reverse=True),
            start=1,
        )
        if lexical[chunk.id] > 0
    }
    scored = sorted(
        candidates,
        key=lambda chunk: (
            1 / (60 + semantic_rank[chunk.id])
            + (1 / (60 + lexical_rank[chunk.id]) if chunk.id in lexical_rank else 0),
            semantic[chunk.id],
        ),
        reverse=True,
    )[:limit]
    return [
        RetrievedKnowledge(
            reference=f"S{index}",
            chunk=chunk,
            score=semantic[chunk.id] + lexical[chunk.id],
        )
        for index, chunk in enumerate(scored, start=1)
    ]


def _chunk_document(
    document: KnowledgeDocument,
    *,
    target_characters: int = 2_000,
    max_characters: int = 2_400,
) -> list[tuple[str | None, int | None, str]]:
    chunks: list[tuple[str | None, int | None, str]] = []
    for section in document.sections:
        blocks = _text_blocks(section.content, max_characters=max_characters)
        current: list[str] = []
        current_size = 0
        for block in blocks:
            extra = len(block) + (2 if current else 0)
            if current and (
                current_size + extra > max_characters or current_size >= target_characters
            ):
                chunks.append((section.heading, section.page, "\n\n".join(current).strip()))
                current = []
                current_size = 0
            current.append(block)
            current_size += extra
        if current:
            chunks.append((section.heading, section.page, "\n\n".join(current).strip()))
    return [chunk for chunk in chunks if chunk[2]]


def _text_blocks(text: str, *, max_characters: int) -> list[str]:
    paragraphs: list[str] = []
    current_lines: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            current_lines.append(line)
            if not in_fence:
                paragraphs.append("\n".join(current_lines).strip())
                current_lines = []
            continue
        if not line.strip() and not in_fence:
            if current_lines:
                paragraphs.append("\n".join(current_lines).strip())
                current_lines = []
            continue
        current_lines.append(line)
    if current_lines:
        paragraphs.append("\n".join(current_lines).strip())
    blocks: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= max_characters:
            blocks.append(paragraph)
            continue
        lines = paragraph.splitlines() or [paragraph]
        current = ""
        for line in lines:
            candidate = f"{current}\n{line}".strip() if current else line
            if current and len(candidate) > max_characters:
                blocks.append(current)
                current = line
            else:
                current = candidate
        if current:
            for start in range(0, len(current), max_characters):
                blocks.append(current[start : start + max_characters])
    return blocks


def _lexical_score(query: str, chunk: AssistantKnowledgeChunk) -> float:
    query_tokens = set(_TOKEN_PATTERN.findall(query.lower()))
    if not query_tokens:
        return 0.0
    content = f"{chunk.heading or ''}\n{chunk.content}".lower()
    content_tokens = _TOKEN_PATTERN.findall(content)
    token_counts = {token: content_tokens.count(token) for token in query_tokens}
    exact = sum(min(count, 3) for count in token_counts.values())
    phrase_bonus = 3 if query.strip().lower() in content else 0
    return float(exact + phrase_bonus)


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)


def _embedding_text(heading: str | None, content: str) -> str:
    return f"{heading}\n{content}" if heading else content


def _content_hash(content: str) -> str:
    return sha256(content.encode("utf-8")).hexdigest()


def _stable_id(prefix: str, *parts: str) -> str:
    digest = sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:32]
    return f"{prefix}_{digest}"
