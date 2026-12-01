"""Boundary for turning generated React source into static hosting files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Protocol


@dataclass(frozen=True, slots=True)
class BuiltStaticSite:
    files: dict[PurePosixPath, bytes]


class StaticSiteBuilder(Protocol):
    async def build(
        self,
        archive: bytes,
        *,
        runtime_base_url: str,
        extra_runtime_headers: str = "",
    ) -> BuiltStaticSite: ...
