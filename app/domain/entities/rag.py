"""Generated-application RAG entities and value objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID

JsonScalar = str | int | float | bool | None
RuntimeJsonValue = JsonScalar | list["RuntimeJsonValue"] | dict[str, "RuntimeJsonValue"]
RagCapability = Literal["embedding", "chat", "reranking", "vector", "memory"]


@dataclass(frozen=True, slots=True)
class RagProfile:
    id: str
    name: str
    capability: RagCapability
    provider: str
    models: tuple[str, ...]
    default_model: str | None
    location: Literal["local", "remote", "backend"]
    cost_warning: bool
    usage_note: str
    available: bool
    embedding_dimensions: int | None = None


@dataclass(frozen=True, slots=True)
class RagDocument:
    id: str
    title: str
    text: str
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RagChunk:
    id: str
    document_id: str
    ordinal: int
    text: str
    title: str
    metadata: dict[str, str]
    embedding: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class RagMatch:
    chunk_id: str
    document_id: str
    title: str
    text: str
    metadata: dict[str, str]
    score: float


@dataclass(frozen=True, slots=True)
class RagCitation:
    reference: str
    document_id: str
    title: str
    snippet: str
    score: float


@dataclass(frozen=True, slots=True)
class RagFileSource:
    id: str
    owner_id: UUID
    project_id: str
    filename: str
    media_type: str
    content_hash: str
    extracted_text: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RagMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True, slots=True)
class RagChatResult:
    content: str
    finish_reason: str
    provider_request_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
