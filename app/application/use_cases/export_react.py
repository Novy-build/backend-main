"""Static React project export use case.

Validation and generation are deliberately separate: validation produces a
report that drives warnings and unsupported-feature documentation, while the
generator renders the validated manifest into a source archive. Generation is
CPU-bound and runs in a worker thread behind a hard timeout so a malformed
project cannot hold an API worker indefinitely.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from uuid import UUID

from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.generation.validation import (
    ManifestLimits,
    ManifestValidationReport,
    validate_manifest,
)
from app.application.ports.project_generator import (
    GeneratedArchive,
    GeneratedRuntimeConfig,
    ProjectGenerator,
)
from app.application.use_cases.app_versions import AppVersionService
from app.domain.errors import GenerationFailedError, GenerationTimeoutError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ExportReactResult:
    archive: GeneratedArchive
    report: ManifestValidationReport


class ExportReactProjectUseCase:
    def __init__(
        self,
        *,
        generator: ProjectGenerator,
        app_versions: AppVersionService,
        limits: ManifestLimits,
        timeout_seconds: float,
    ) -> None:
        self._generator = generator
        self._app_versions = app_versions
        self._limits = limits
        self._timeout_seconds = timeout_seconds

    async def execute(self, owner_id: UUID, manifest: GeneratedAppManifest) -> ExportReactResult:
        report = validate_manifest(manifest, self._limits)
        app_version, normalized = await self._app_versions.create(owner_id, manifest)
        try:
            archive = await asyncio.wait_for(
                asyncio.to_thread(
                    self._generator.generate,
                    normalized,
                    report,
                    GeneratedRuntimeConfig(app_id=app_version.id),
                ),
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise GenerationTimeoutError() from exc
        except GenerationFailedError:
            raise
        except Exception as exc:
            # Never include manifest content or provider details in the
            # response or log message.
            logger.exception("React project generation failed")
            raise GenerationFailedError() from exc
        return ExportReactResult(archive=archive, report=report)
