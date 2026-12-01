"""Builder-facing generated-app RAG schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class RagProfileResponse(BaseModel):
    id: str
    name: str
    capability: Literal["embedding", "chat", "reranking", "vector", "memory"]
    provider: str
    models: list[str]
    defaultModel: str | None
    location: Literal["local", "remote", "backend"]
    costWarning: bool
    usageNote: str
    available: bool
    embeddingDimensions: int | None


class RagProfileListResponse(BaseModel):
    profiles: list[RagProfileResponse]


class RagFileSourceResponse(BaseModel):
    id: str
    projectId: str
    filename: str
    mediaType: str
    contentHash: str
    createdAt: datetime


class RagFileSourceListResponse(BaseModel):
    files: list[RagFileSourceResponse]
