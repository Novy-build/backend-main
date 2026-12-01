"""Port for deterministic generated-project source creation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import ManifestValidationReport


@dataclass(frozen=True, slots=True)
class GeneratedArchive:
    """A completed, safe-to-download source archive."""

    filename: str
    content: bytes
    file_count: int


@dataclass(frozen=True, slots=True)
class GeneratedRuntimeConfig:
    app_id: str


class ProjectGenerator(Protocol):
    def generate(
        self,
        manifest: GeneratedAppManifest,
        report: ManifestValidationReport,
        runtime: GeneratedRuntimeConfig,
    ) -> GeneratedArchive:
        """Render a validated manifest into a deterministic ZIP archive."""
