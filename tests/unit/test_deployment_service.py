from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from app.application.contracts.generated_app import GeneratedAppManifest
from app.application.contracts.generated_app import Project as GeneratedProject
from app.application.generation.validation import ManifestLimits
from app.application.ports.deployment_provider import (
    DeploymentProvider,
    DeploymentSource,
    ProviderDeploymentStatus,
    ProviderSubmission,
)
from app.application.ports.id_generator import IdGenerator
from app.application.ports.project_generator import (
    GeneratedArchive,
    GeneratedRuntimeConfig,
)
from app.application.use_cases.app_versions import AppVersionService
from app.application.use_cases.deployments import DeploymentService, _same_saved_project
from app.domain.entities.deployment import Deployment, DeploymentProviderName, DeploymentStatus
from app.domain.entities.project import Project
from app.domain.errors import DeploymentProviderUnavailableError, ProjectNotFoundError
from app.domain.repositories.project_repository import ProjectRepository
from app.infrastructure.persistence.in_memory_app_versions import InMemoryAppVersionRepository
from app.infrastructure.persistence.in_memory_deployments import InMemoryDeploymentRepository

from tests.manifest_fixtures import blank_manifest

OWNER = UUID("00000000-0000-0000-0000-000000000001")


class StubProjectRepository(ProjectRepository):
    def __init__(self, project: Project | None) -> None:
        self._project = project

    async def list_by_owner(self, owner_id: UUID) -> list[Project]:
        return [self._project] if self._project else []

    async def get(self, project_id: str, owner_id: UUID) -> Project | None:
        if self._project is None or self._project.id != project_id:
            return None
        return self._project

    async def exists(self, project_id: str) -> bool:
        return self._project is not None and self._project.id == project_id

    async def create(self, project: Project) -> Project:
        self._project = project
        return project

    async def update_document(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        document: dict[str, object],
        schema_version: int,
        expected_revision: int,
    ) -> Project:
        raise NotImplementedError

    async def rename(self, project_id: str, owner_id: UUID, name: str) -> Project:
        raise NotImplementedError

    async def delete(self, project_id: str, owner_id: UUID) -> bool:
        raise NotImplementedError


class StubGenerator:
    def generate(
        self,
        manifest: GeneratedAppManifest,
        report: object,
        runtime: GeneratedRuntimeConfig,
    ) -> GeneratedArchive:
        del manifest, report, runtime
        return GeneratedArchive(filename="app.zip", content=b"zip", file_count=1)


class StubIdGenerator(IdGenerator):
    def new_id(self, prefix: str) -> str:
        return f"{prefix}_1"


class StubProvider(DeploymentProvider):
    name: DeploymentProviderName = "development"

    async def submit(
        self,
        *,
        source: DeploymentSource,
        environment: str,
        target_id: str | None,
    ) -> ProviderSubmission:
        raise NotImplementedError

    async def get_status(
        self,
        *,
        deployment_id: str,
        target_id: str | None,
        environment: str,
    ) -> ProviderDeploymentStatus:
        return ProviderDeploymentStatus(status="building")

    async def aclose(self) -> None:
        return None


class StatusProvider(DeploymentProvider):
    name: DeploymentProviderName = "development"

    def __init__(
        self,
        result: ProviderDeploymentStatus | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = result or ProviderDeploymentStatus(status="live")
        self.error = error
        self.calls = 0

    async def submit(
        self,
        *,
        source: DeploymentSource,
        environment: str,
        target_id: str | None,
    ) -> ProviderSubmission:
        raise NotImplementedError

    async def get_status(
        self,
        *,
        deployment_id: str,
        target_id: str | None,
        environment: str,
    ) -> ProviderDeploymentStatus:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.result

    async def aclose(self) -> None:
        return None


def _project() -> Project:
    manifest = blank_manifest()
    return Project(
        id=manifest["project"]["id"],
        owner_id=OWNER,
        name="Blank App",
        schema_version=13,
        document=manifest["project"],
        revision=1,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


def _service(
    clock: list[datetime],
    *,
    project: Project | None = None,
    stale_timeout_seconds: float = 900.0,
) -> DeploymentService:
    return DeploymentService(
        projects=StubProjectRepository(project or _project()),
        deployments=InMemoryDeploymentRepository(),
        app_versions=AppVersionService(InMemoryAppVersionRepository()),
        generator=StubGenerator(),  # type: ignore[arg-type]
        providers={"development": StubProvider()},
        ids=StubIdGenerator(),
        limits=ManifestLimits(
            max_screens=50,
            max_routes=50,
            max_nodes=5_000,
            max_depth=30,
            max_graphs=500,
            max_logic_nodes=1_000,
            max_edges=2_000,
        ),
        generation_timeout_seconds=5,
        runtime_base_url="https://api.novy.test",
        stale_timeout_seconds=stale_timeout_seconds,
        now=lambda: clock[0],
    )


def _chat_snapshot(
    *,
    with_contract_defaults: bool = False,
    title: str = "Ask your document",
) -> GeneratedProject:
    style: dict[str, object] = {
        "headerTone": "surface",
        "bubbleRadius": "soft",
        "userBubbleTone": "primary",
        "assistantBubbleTone": "surface",
        "composerTone": "surface",
        "sendVariant": "solid",
        "border": "subtle",
        "spacing": "comfortable",
        "citationsTone": "muted",
    }
    if with_contract_defaults:
        style.update({
            "headerTextSize": "medium",
            "headerTextWeight": "bold",
            "headerTextAlign": "start",
            "bubbleTextSize": "medium",
            "bubbleTextWeight": "regular",
            "bubbleMaxWidth": "normal",
            "emptyTextSize": "small",
            "emptyTextAlign": "center",
            "inputTextSize": "medium",
            "inputTextWeight": "regular",
            "sendTextSize": "medium",
            "sendTextWeight": "semibold",
        })
    return GeneratedProject.model_validate({
        "schemaVersion": 14,
        "id": "project_chat",
        "name": "Chat with a document",
        "createdAt": "2026-11-10T10:00:00Z",
        "updatedAt": "2026-11-10T11:00:00Z",
        "screens": [{
            "id": "screen_chat",
            "name": "Document Chat",
            "path": "/chat",
            "nodes": [{
                "id": "chat",
                "type": "chat",
                "x": 24,
                "y": 40,
                "w": 342,
                "h": 700,
                "props": {
                    "title": title,
                    "placeholder": "Ask a question…",
                    "sendLabel": "Send",
                    "emptyText": "Ask your first question.",
                    "showCitations": True,
                    "style": style,
                },
            }],
            "behaviors": [],
            "logicGraphs": [],
        }],
    })


@pytest.mark.unit
def test_saved_project_comparison_ignores_materialized_contract_defaults() -> None:
    assert _same_saved_project(_chat_snapshot(), _chat_snapshot(with_contract_defaults=True))


@pytest.mark.unit
def test_saved_project_comparison_rejects_authored_changes() -> None:
    assert not _same_saved_project(_chat_snapshot(), _chat_snapshot(title="Changed title"))


@pytest.mark.unit
async def test_publish_accepts_frontend_millisecond_timestamp_round_trip() -> None:
    clock = [datetime.now(UTC)]
    project = _project()
    document = deepcopy(project.document)
    document["createdAt"] = "2026-11-10T10:00:00.123456Z"
    document["updatedAt"] = "2026-11-10T11:00:00.987654Z"
    service = _service(clock, project=replace(project, document=document))
    payload = blank_manifest()
    payload["project"]["createdAt"] = "2026-11-10T10:00:00.123Z"
    payload["project"]["updatedAt"] = "2026-11-10T11:00:00.987Z"

    deployment, _source = await service.prepare_publish(
        OWNER,
        "project_blank",
        GeneratedAppManifest.model_validate(payload),
        "preview",
        "development",
    )

    assert deployment.status == "building"


@pytest.mark.unit
async def test_missing_project_is_not_found() -> None:
    service = DeploymentService(
        projects=StubProjectRepository(None),
        deployments=InMemoryDeploymentRepository(),
        app_versions=AppVersionService(InMemoryAppVersionRepository()),
        generator=StubGenerator(),  # type: ignore[arg-type]
        providers={},
        ids=StubIdGenerator(),
        limits=ManifestLimits(
            max_screens=50,
            max_routes=50,
            max_nodes=5_000,
            max_depth=30,
            max_graphs=500,
            max_logic_nodes=1_000,
            max_edges=2_000,
        ),
        generation_timeout_seconds=5,
        runtime_base_url="https://api.novy.test",
    )

    with pytest.raises(ProjectNotFoundError):
        await service.list_deployments(OWNER, "project_blank")


@pytest.mark.unit
async def test_stale_building_deployment_is_closed_as_timed_out() -> None:
    clock = [datetime.now(UTC)]
    service = _service(clock, stale_timeout_seconds=900)
    manifest = GeneratedAppManifest.model_validate(blank_manifest())

    deployment, _source = await service.prepare_publish(
        OWNER, "project_blank", manifest, "preview", "development"
    )
    assert deployment.status == "building"

    clock[0] = clock[0] + timedelta(seconds=1_000)
    refreshed = await service.get_deployment(OWNER, "project_blank", deployment.id)

    assert refreshed.status == "failed"
    assert refreshed.error_code == "deployment_timeout"
    assert refreshed.completed_at is not None


@pytest.mark.unit
async def test_recent_building_deployment_keeps_its_status() -> None:
    clock = [datetime.now(UTC)]
    service = _service(clock, stale_timeout_seconds=900)
    manifest = GeneratedAppManifest.model_validate(blank_manifest())

    deployment, _source = await service.prepare_publish(
        OWNER, "project_blank", manifest, "preview", "development"
    )
    clock[0] = clock[0] + timedelta(seconds=30)
    refreshed = await service.get_deployment(OWNER, "project_blank", deployment.id)

    assert refreshed.status == "building"
    assert refreshed.error_code is None


class MultiProjectRepository(ProjectRepository):
    def __init__(self, projects: list[Project]) -> None:
        self._projects = projects

    async def list_by_owner(self, owner_id: UUID) -> list[Project]:
        del owner_id
        return self._projects

    async def get(self, project_id: str, owner_id: UUID) -> Project | None:
        del owner_id
        return next((item for item in self._projects if item.id == project_id), None)

    async def exists(self, project_id: str) -> bool:
        return any(item.id == project_id for item in self._projects)

    async def create(self, project: Project) -> Project:
        raise NotImplementedError

    async def update_document(
        self,
        project_id: str,
        owner_id: UUID,
        *,
        document: dict[str, object],
        schema_version: int,
        expected_revision: int,
    ) -> Project:
        raise NotImplementedError

    async def rename(self, project_id: str, owner_id: UUID, name: str) -> Project:
        raise NotImplementedError

    async def delete(self, project_id: str, owner_id: UUID) -> bool:
        raise NotImplementedError


def _published_service(
    projects: list[Project],
    deployments: InMemoryDeploymentRepository,
) -> DeploymentService:
    return DeploymentService(
        projects=MultiProjectRepository(projects),
        deployments=deployments,
        app_versions=AppVersionService(InMemoryAppVersionRepository()),
        generator=StubGenerator(),
        providers={},
        ids=StubIdGenerator(),
        limits=ManifestLimits(
            max_screens=50,
            max_routes=50,
            max_nodes=5_000,
            max_depth=30,
            max_graphs=500,
            max_logic_nodes=1_000,
            max_edges=2_000,
        ),
        generation_timeout_seconds=5,
        runtime_base_url="https://api.novy.test",
    )


def _status_service(
    deployments: InMemoryDeploymentRepository,
    provider: DeploymentProvider,
    *,
    max_concurrent_refreshes: int = 5,
) -> DeploymentService:
    return DeploymentService(
        projects=MultiProjectRepository([_project()]),
        deployments=deployments,
        app_versions=AppVersionService(InMemoryAppVersionRepository()),
        generator=StubGenerator(),
        providers={"development": provider},
        ids=StubIdGenerator(),
        limits=ManifestLimits(
            max_screens=50,
            max_routes=50,
            max_nodes=5_000,
            max_depth=30,
            max_graphs=500,
            max_logic_nodes=1_000,
            max_edges=2_000,
        ),
        generation_timeout_seconds=5,
        runtime_base_url="https://api.novy.test",
        max_concurrent_refreshes=max_concurrent_refreshes,
        now=lambda: datetime.now(UTC),
    )


def _published_deployment(
    *,
    project_id: str,
    status: DeploymentStatus,
    created_at: datetime,
    url: str | None = None,
    owner_id: UUID = OWNER,
) -> Deployment:
    return Deployment(
        id=f"dep_{owner_id}_{project_id}_{created_at.isoformat()}",
        owner_id=owner_id,
        project_id=project_id,
        app_version_id="version_1",
        environment="production",
        provider="development",
        status=status,
        provider_deployment_id=None,
        provider_target_id=None,
        url=url,
        error_code=None,
        error_message=None,
        created_at=created_at,
        updated_at=created_at,
        completed_at=created_at,
    )


@pytest.mark.unit
async def test_published_applications_derive_active_from_live_history() -> None:
    base = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    projects = [
        _project(),
        replace(_project(), id="project_second", name="Second App"),
    ]
    deployments = InMemoryDeploymentRepository()
    await deployments.create(
        _published_deployment(
            project_id="project_blank",
            status="live",
            url="https://first.novy.app",
            created_at=base,
        )
    )
    await deployments.create(
        _published_deployment(
            project_id="project_blank",
            status="failed",
            created_at=base + timedelta(minutes=1),
        )
    )
    await deployments.create(
        _published_deployment(
            project_id="project_second",
            status="failed",
            created_at=base + timedelta(minutes=2),
        )
    )

    applications = await _published_service(projects, deployments).list_published_applications(
        OWNER
    )

    assert [item.project_id for item in applications] == ["project_second", "project_blank"]
    first, second = applications
    assert first.project_name == "Second App"
    assert first.active is False
    assert first.status == "failed"
    assert first.url is None
    assert first.deployment_count == 1
    assert second.project_name == "Blank App"
    assert second.active is True
    assert second.status == "failed"
    assert second.url == "https://first.novy.app"
    assert second.deployment_count == 2


@pytest.mark.unit
async def test_published_applications_are_owner_scoped_and_ignore_deleted_projects() -> None:
    base = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    other_owner = UUID("00000000-0000-0000-0000-000000000002")
    deployments = InMemoryDeploymentRepository()
    await deployments.create(
        _published_deployment(
            project_id="project_blank",
            status="live",
            url="https://mine.novy.app",
            created_at=base,
        )
    )
    await deployments.create(
        _published_deployment(
            project_id="project_blank",
            status="live",
            url="https://theirs.novy.app",
            created_at=base,
            owner_id=other_owner,
        )
    )
    await deployments.create(
        _published_deployment(
            project_id="project_deleted",
            status="live",
            url="https://gone.novy.app",
            created_at=base,
        )
    )

    applications = await _published_service([_project()], deployments).list_published_applications(
        OWNER
    )

    assert len(applications) == 1
    assert applications[0].project_id == "project_blank"
    assert applications[0].url == "https://mine.novy.app"
    assert applications[0].deployment_count == 1


@pytest.mark.unit
async def test_published_applications_are_empty_without_history() -> None:
    applications = await _published_service(
        [_project()], InMemoryDeploymentRepository()
    ).list_published_applications(OWNER)

    assert applications == []


@pytest.mark.unit
async def test_published_list_marks_a_deleted_provider_project_as_failed() -> None:
    base = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    deployments = InMemoryDeploymentRepository()
    await deployments.create(
        replace(
            _published_deployment(
                project_id="project_blank",
                status="live",
                url="https://old.novy.app",
                created_at=base,
            ),
            provider_deployment_id="dpl_gone",
            provider_target_id="prj_gone",
        )
    )
    provider = StatusProvider(
        ProviderDeploymentStatus(
            status="failed",
            error_code="provider_project_missing",
            error_message="The Vercel deployment or project no longer exists.",
        )
    )

    applications = await _status_service(deployments, provider).list_published_applications(OWNER)

    assert provider.calls == 1
    assert applications[0].active is False
    assert applications[0].status == "failed"
    assert applications[0].url is None
    deployment_id = f"dep_{OWNER}_project_blank_{base.isoformat()}"
    stored = await deployments.get(OWNER, "project_blank", deployment_id)
    assert stored is not None
    assert stored.error_code == "provider_project_missing"


@pytest.mark.unit
async def test_transient_provider_error_keeps_a_live_deployment() -> None:
    base = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    deployments = InMemoryDeploymentRepository()
    await deployments.create(
        replace(
            _published_deployment(
                project_id="project_blank",
                status="live",
                url="https://still-live.novy.app",
                created_at=base,
            ),
            provider_deployment_id="dpl_1",
        )
    )
    provider = StatusProvider(error=DeploymentProviderUnavailableError())

    applications = await _status_service(deployments, provider).list_published_applications(OWNER)

    assert applications[0].active is True
    assert applications[0].status == "live"
    assert applications[0].url == "https://still-live.novy.app"


@pytest.mark.unit
async def test_live_refresh_is_bounded_to_the_newest_releases() -> None:
    base = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    deployments = InMemoryDeploymentRepository()
    for index in range(7):
        await deployments.create(
            replace(
                _published_deployment(
                    project_id="project_blank",
                    status="live",
                    url=f"https://app-{index}.novy.app",
                    created_at=base + timedelta(minutes=index),
                ),
                provider_deployment_id=f"dpl_{index}",
            )
        )
    provider = StatusProvider()

    result = await _status_service(
        deployments, provider, max_concurrent_refreshes=2
    ).list_deployments(OWNER, "project_blank")

    assert provider.calls == 2
    assert len(result) == 7
    assert all(item.status == "live" for item in result)
