"""Curated documentation sources and embedded retrieval chunks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AssistantKnowledgeSource:
    id: str
    title: str
    uri: str
    content_hash: str


@dataclass(frozen=True, slots=True)
class AssistantKnowledgeChunk:
    id: str
    source_id: str
    source_title: str
    source_uri: str
    ordinal: int
    heading: str | None
    page: int | None
    content: str
    content_hash: str
    embedding_model: str
    embedding: tuple[float, ...]
