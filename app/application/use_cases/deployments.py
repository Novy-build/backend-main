"""Deployment orchestration for immutable generated-app versions."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.contracts.generated_app import Project as GeneratedProject
from app.application.generation.validation import ManifestLimits, validate_manifest
from app.application.ports.deployment_provider import DeploymentProvider, DeploymentSource
from app.application.ports.id_generator import IdGenerator
from app.application.ports.project_generator import GeneratedRuntimeConfig, ProjectGenerator
from app.application.use_cases.app_versions import AppVersionService
from app.domain.entities.deployment import (
    Deployment,
    DeploymentEnvironment,
    DeploymentProviderName,
    DeploymentStatus,
    DeploymentTarget,
    PublishedApplication,
)
from app.domain.entities.project import Project
from app.domain.errors import (
    AppError,
    DeploymentNotConfiguredError,
    DeploymentNotFoundError,
    DeploymentProviderUnavailableError,
    DeploymentTimeoutError,
    GenerationFailedError,
    GenerationTimeoutError,
    ProjectChangedError,
    ProjectNotFoundError,
)
from app.domain.repositories.deployment_repository import DeploymentRepository
from app.domain.repositories.project_repository import ProjectRepository

logger = logging.getLogger(__name__)


class DeploymentService:
    def __init__(
        self,
        *,
        projects: ProjectRepository,
        deployments: DeploymentRepository,
        app_versions: AppVersionService,
        generator: ProjectGenerator,
        providers: dict[DeploymentProviderName, DeploymentProvider],
        ids: IdGenerator,
        limits: ManifestLimits,
        generation_timeout_seconds: float,
        runtime_base_url: str,
        extra_runtime_headers: str = "",
        stale_timeout_seconds: float = 900.0,
        max_concurrent_refreshes: int = 5,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._projects = projects
        self._deployments = deployments
        self._app_versions = app_versions
        self._generator = generator
        self._providers = providers
        self._ids = ids
        self._limits = limits
        self._generation_timeout_seconds = generation_timeout_seconds
        self._runtime_base_url = runtime_base_url.rstrip("/")
        self._extra_runtime_headers = extra_runtime_headers
        self._stale_timeout_seconds = stale_timeout_seconds
        self._max_concurrent_refreshes = max(1, max_concurrent_refreshes)
        self._now = now or (lambda: datetime.now(UTC))
        self._submission_worker = DeploymentSubmissionWorker(
            deployments=deployments,
            providers=providers,
            now=self._now,
        )

    @property
    def provider_names(self) -> list[DeploymentProviderName]:
        return sorted(self._providers)

    async def list_deployments(self, owner_id: UUID, project_id: str) -> list[Deployment]:
        await self._require_project(owner_id, project_id)
        deployments = await self._deployments.list_for_project(owner_id, project_id)
        return await self._refresh_recent(deployments)

    async def list_published_applications(self, owner_id: UUID) -> list[PublishedApplication]:
        """Summarize the builder's published apps, refreshing recent provider state.

        One row is returned per project that has deployment history. History is
        append-only, so ``active`` is derived from the existence of any live
        deployment with a URL rather than a mutable flag. At most the configured
        number of newest live releases are checked with the provider per request.
        """
        deployments = await self._deployments.list_for_owner(owner_id)
        deployments = await self._refresh_recent(deployments)
        projects = {project.id: project for project in await self._projects.list_by_owner(owner_id)}
        history: dict[str, list[Deployment]] = {}
        for deployment in deployments:
            if deployment.project_id in projects:
                history.setdefault(deployment.project_id, []).append(deployment)

        applications = [
            self._summarize_published(project_id, items, projects[project_id].name)
            for project_id, items in history.items()
        ]
        applications.sort(key=lambda item: item.last_published_at, reverse=True)
        return applications

    @staticmethod
    def _summarize_published(
        project_id: str,
        items: list[Deployment],
        project_name: str,
    ) -> PublishedApplication:
        # list_for_owner returns newest-first history.
        latest = items[0]
        live = next(
            (item for item in items if item.status == "live" and item.url),
            None,
        )
        return PublishedApplication(
            project_id=project_id,
            project_name=project_name,
            active=live is not None,
            status=latest.status,
            url=live.url if live else None,
            environment=latest.environment,
            provider=latest.provider,
            last_published_at=latest.created_at,
            deployment_count=len(items),
        )

    async def prepare_publish(
        self,
        owner_id: UUID,
        project_id: str,
        manifest: GeneratedAppManifest,
        environment: DeploymentEnvironment,
        provider_name: DeploymentProviderName,
    ) -> tuple[Deployment, DeploymentSource]:
        project = await self._require_project(owner_id, project_id)
        if provider_name not in self._providers:
            raise DeploymentNotConfiguredError()
        if not self._runtime_base_url:
            raise DeploymentNotConfiguredError("The public backend URL is not configured.")
        validate_manifest(manifest, self._limits)
        if manifest.project.id != project_id:
            raise ProjectChangedError()
        try:
            stored_project = GeneratedProject.model_validate(project.document)
        except ValueError as exc:
            raise ProjectChangedError() from exc
        if not _same_saved_project(stored_project, manifest.project):
            raise ProjectChangedError()
        app_version, normalized = await self._app_versions.create(owner_id, manifest)
        report = validate_manifest(normalized, self._limits)
        try:
            archive = await asyncio.wait_for(
                asyncio.to_thread(
                    self._generator.generate,
                    normalized,
                    report,
                    GeneratedRuntimeConfig(app_id=app_version.id),
                ),
                timeout=self._generation_timeout_seconds,
            )
        except TimeoutError as exc:
            raise GenerationTimeoutError() from exc
        except GenerationFailedError:
            raise
        except Exception as exc:
            logger.exception("Deployment source generation failed")
            raise GenerationFailedError() from exc
        now = self._now()
        deployment = await self._deployments.create(
            Deployment(
                id=self._ids.new_id("deployment"),
                owner_id=owner_id,
                project_id=project_id,
                app_version_id=app_version.id,
                environment=environment,
                provider=provider_name,
                status="building",
                provider_deployment_id=None,
                provider_target_id=None,
                url=None,
                error_code=None,
                error_message=None,
                created_at=now,
                updated_at=now,
                completed_at=None,
            )
        )
        return deployment, DeploymentSource(
            project_id=project_id,
            project_name=project.name,
            archive=archive.content,
            runtime_base_url=self._runtime_base_url,
            extra_runtime_headers=self._extra_runtime_headers,
        )

    async def submit_prepared(self, deployment: Deployment, source: DeploymentSource) -> None:
        await self._submission_worker.submit(deployment, source)

    async def get_deployment(
        self, owner_id: UUID, project_id: str, deployment_id: str
    ) -> Deployment:
        await self._require_project(owner_id, project_id)
        deployment = await self._deployments.get(owner_id, project_id, deployment_id)
        if deployment is None:
            raise DeploymentNotFoundError()
        if deployment.status == "building" and self._is_stale(deployment):
            # The provider never reported a terminal state, or the submission
            # was lost when the backend restarted. Do not leave the release
            # pending forever.
            return await self._mark_failed(
                deployment,
                "deployment_timeout",
                "The deployment did not finish in time. Publish again to retry.",
            )
        if deployment.status in {"building", "live"}:
            return await self._refresh_terminal_status(deployment)
        return deployment

    async def _refresh_recent(self, deployments: list[Deployment]) -> list[Deployment]:
        """Refresh terminal status on the newest few live or building releases."""
        refreshable = [
            item
            for item in deployments
            if item.status in {"building", "live"} and item.provider_deployment_id
        ][: self._max_concurrent_refreshes]
        if not refreshable:
            return deployments
        refreshed: dict[str, Deployment] = {}
        for item in refreshable:
            refreshed[item.id] = await self._refresh_terminal_status(item)
        return [refreshed.get(item.id, item) for item in deployments]

    async def _refresh_terminal_status(self, deployment: Deployment) -> Deployment:
        """Apply a provider's terminal status; ignore transient provider errors."""
        if deployment.provider_deployment_id is None:
            return deployment
        provider = self._providers.get(deployment.provider)
        if provider is None:
            return deployment
        try:
            status = await provider.get_status(
                deployment_id=deployment.provider_deployment_id,
                target_id=deployment.provider_target_id,
                environment=deployment.environment,
            )
        except (DeploymentProviderUnavailableError, DeploymentTimeoutError):
            return deployment
        if status.status == "building":
            return deployment
        now = self._now()
        updated = replace(
            deployment,
            status=cast(DeploymentStatus, status.status),
            url=status.url or deployment.url,
            error_code=status.error_code,
            error_message=status.error_message,
            updated_at=now,
            completed_at=now,
        )
        return await self._deployments.update(updated)

    async def _require_project(self, owner_id: UUID, project_id: str) -> Project:
        project = await self._projects.get(project_id, owner_id)
        if project is None:
            raise ProjectNotFoundError()
        return project

    def _is_stale(self, deployment: Deployment) -> bool:
        if self._stale_timeout_seconds <= 0:
            return False
        reference = deployment.updated_at or deployment.created_at
        return (self._now() - reference).total_seconds() > self._stale_timeout_seconds

    async def _mark_failed(self, deployment: Deployment, code: str, message: str) -> Deployment:
        now = self._now()
        return await self._deployments.update(
            replace(
                deployment,
                status="failed",
                error_code=code[:100],
                error_message=message[:500],
                updated_at=now,
                completed_at=now,
            )
        )


def _same_saved_project(stored: GeneratedProject, submitted: GeneratedProject) -> bool:
    """Compare the authored content of two project snapshots.

    PostgreSQL and Python retain microseconds, while JavaScript ``Date`` values
    serialize only milliseconds. The frontend DTO round trip may also
    materialize contract defaults that are absent from the saved document (for
    example a chat widget's optional text-size tokens). Neither is evidence of
    an unsaved edit. Real content changes still differ in the canonical dumps.
    """
    return _canonical_project(stored) == _canonical_project(submitted)


def _canonical_project(project: GeneratedProject) -> dict[str, Any]:
    return _with_browser_timestamp_precision(project).model_dump(
        mode="json",
        exclude_defaults=True,
        exclude_none=True,
    )


def _with_browser_timestamp_precision(project: GeneratedProject) -> GeneratedProject:
    return project.model_copy(
        update={
            "createdAt": _truncate_to_milliseconds(project.createdAt),
            "updatedAt": _truncate_to_milliseconds(project.updatedAt),
        }
    )


def _truncate_to_milliseconds(value: datetime) -> datetime:
    return value.replace(microsecond=(value.microsecond // 1_000) * 1_000)


class DeploymentSubmissionWorker:
    """Runs provider submission independently from an HTTP request session."""

    def __init__(
        self,
        *,
        deployments: DeploymentRepository,
        providers: dict[DeploymentProviderName, DeploymentProvider],
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._deployments = deployments
        self._providers = providers
        self._now = now or (lambda: datetime.now(UTC))

    async def submit(self, deployment: Deployment, source: DeploymentSource) -> None:
        provider = self._providers.get(deployment.provider)
        if provider is None:
            await self._fail(deployment, "deployment_not_configured", "Provider not configured.")
            return
        try:
            target = await self._deployments.get_target(
                deployment.owner_id, deployment.project_id, deployment.provider
            )
            submission = await provider.submit(
                source=source,
                environment=deployment.environment,
                target_id=target.provider_target_id if target else None,
            )
            now = self._now()
            if target is None or target.provider_target_id != submission.target_id:
                await self._deployments.save_target(
                    DeploymentTarget(
                        owner_id=deployment.owner_id,
                        project_id=deployment.project_id,
                        provider=deployment.provider,
                        provider_target_id=submission.target_id,
                        created_at=target.created_at if target else now,
                        updated_at=now,
                    )
                )
            await self._deployments.update(
                replace(
                    deployment,
                    provider_deployment_id=submission.deployment_id,
                    provider_target_id=submission.target_id,
                    url=submission.url,
                    updated_at=now,
                )
            )
        except (DeploymentTimeoutError, DeploymentProviderUnavailableError) as exc:
            await self._fail(deployment, exc.code, exc.message)
        except AppError as exc:
            await self._fail(deployment, exc.code, exc.message)
        except Exception:
            logger.exception("Unexpected deployment submission failure")
            await self._fail(
                deployment,
                "deployment_provider_unavailable",
                "The deployment provider is temporarily unavailable.",
            )

    async def _fail(self, deployment: Deployment, code: str, message: str) -> None:
        now = self._now()
        await self._deployments.update(
            replace(
                deployment,
                status="failed",
                error_code=code[:100],
                error_message=message[:500],
                updated_at=now,
                completed_at=now,
            )
        )
