"""FastAPI dependency composition.

Wiring lives here rather than inside use cases.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.generation.validation import ManifestLimits
from app.application.ports.assistant_acceptance import AssistantAcceptanceRepository
from app.application.ports.assistant_model import AssistantEmbeddingModel, AssistantModel
from app.application.ports.deployment_provider import (
    DeploymentProvider,
    DeploymentSource,
)
from app.application.ports.email_delivery import EmailDelivery
from app.application.ports.id_generator import IdGenerator
from app.application.ports.project_generator import ProjectGenerator
from app.application.ports.project_provisioner import ProjectProvisioner
from app.application.ports.rag import RagDocumentFetcher, RagProfileRegistry
from app.application.ports.vision_provider import VisionProvider
from app.application.use_cases.app_data import AppDataService
from app.application.use_cases.app_versions import AppVersionService
from app.application.use_cases.assistant import AssistantService
from app.application.use_cases.auth import AuthService
from app.application.use_cases.deployments import DeploymentService, DeploymentSubmissionWorker
from app.application.use_cases.export_react import ExportReactProjectUseCase
from app.application.use_cases.projects import ProjectService
from app.application.use_cases.rag_sources import RagSourceService
from app.application.use_cases.runtime import RuntimeService
from app.application.use_cases.runtime_previews import RuntimePreviewService
from app.application.use_cases.runtime_rag import RuntimeRagService
from app.application.use_cases.runtime_vision import RuntimeVisionService
from app.domain.entities.deployment import Deployment, DeploymentProviderName
from app.domain.entities.user import User
from app.domain.errors import RateLimitedError, SessionRequiredError
from app.domain.repositories.app_data_repository import AppDataRepository
from app.domain.repositories.app_version_repository import AppVersionRepository
from app.domain.repositories.assistant_knowledge_repository import AssistantKnowledgeRepository
from app.domain.repositories.deployment_repository import DeploymentRepository
from app.domain.repositories.profile_repository import ProfileRepository
from app.domain.repositories.project_repository import ProjectRepository
from app.domain.repositories.rag_repository import RagRepository
from app.domain.repositories.vision_repository import VisionRepository
from app.infrastructure.assistant.operations import AssistantOperationsRegistry
from app.infrastructure.config import Settings
from app.infrastructure.ids import UuidIdGenerator
from app.infrastructure.persistence.app_data_repository import SqlAlchemyAppDataRepository
from app.infrastructure.persistence.app_version_repository import SqlAlchemyAppVersionRepository
from app.infrastructure.persistence.assistant_acceptance import (
    SqlAlchemyAssistantAcceptanceRepository,
)
from app.infrastructure.persistence.assistant_knowledge_repository import (
    SqlAlchemyAssistantKnowledgeRepository,
)
from app.infrastructure.persistence.deployment_repository import SqlAlchemyDeploymentRepository
from app.infrastructure.persistence.profile_repository import SqlAlchemyProfileRepository
from app.infrastructure.persistence.project_provisioner import SqlAlchemyProjectProvisioner
from app.infrastructure.persistence.project_repository import SqlAlchemyProjectRepository
from app.infrastructure.persistence.rag_repository import SqlAlchemyRagRepository
from app.infrastructure.persistence.vision_repository import SqlAlchemyVisionRepository
from app.infrastructure.rag.documents import DocumentExtractor
from app.infrastructure.rag.quota import InMemoryRagQuotaGuard
from app.infrastructure.rate_limit import RateLimitSpec, SlidingWindowRateLimiter


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        yield session


async def get_read_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Session for read-only work, bound to an autocommit connection.

    A transactional read costs three round trips to the database (BEGIN, the
    statement, and ROLLBACK) while an autocommit statement costs one. Against
    a remote database that difference dominates the request, so reads use this
    session. Writes keep the transactional session so multi-record mutations
    stay atomic.
    """
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        await session.connection(execution_options={"isolation_level": "AUTOCOMMIT"})
        yield session


def get_profile_repository(request: Request) -> ProfileRepository:
    repository: ProfileRepository | None = request.app.state.profile_repository
    if repository is not None:
        return repository
    return SqlAlchemyProfileRepository(request.app.state.session_factory)


def get_auth_service(request: Request) -> AuthService:
    """The shared authentication service.

    One instance serves every request so the profile and session caches
    survive between requests instead of being rebuilt each time.
    """
    service: AuthService | None = request.app.state.auth_service
    if service is not None:
        return service
    return _build_auth_service(request)


def _build_auth_service(request: Request) -> AuthService:
    settings: Settings = request.app.state.settings
    return AuthService(
        auth_provider=request.app.state.auth_provider,
        profiles=get_profile_repository(request),
        profile_cache_ttl_seconds=settings.profile_cache_ttl_seconds,
        token_verifier=request.app.state.token_verifier,
        session_cache_ttl_seconds=settings.session_cache_ttl_seconds,
    )


async def get_current_builder(
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    access_token = request.cookies.get(settings.session_cookie_name)
    if not access_token:
        raise SessionRequiredError()
    result = await service.get_session(access_token=access_token, refresh_token=None)
    return result.user


def get_project_generator(request: Request) -> ProjectGenerator:
    return request.app.state.project_generator  # type: ignore[no-any-return]


def get_project_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectRepository:
    repository: ProjectRepository | None = request.app.state.project_repository
    if repository is not None:
        return repository
    return SqlAlchemyProjectRepository(session)


def get_app_data_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AppDataRepository:
    repository: AppDataRepository | None = request.app.state.app_data_repository
    if repository is not None:
        return repository
    return SqlAlchemyAppDataRepository(session)


def get_app_version_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AppVersionRepository:
    repository: AppVersionRepository | None = request.app.state.app_version_repository
    if repository is not None:
        return repository
    return SqlAlchemyAppVersionRepository(session)


def get_deployment_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DeploymentRepository:
    repository: DeploymentRepository | None = request.app.state.deployment_repository
    if repository is not None:
        return repository
    return SqlAlchemyDeploymentRepository(session)


def get_deployment_providers(
    request: Request,
) -> dict[DeploymentProviderName, DeploymentProvider]:
    return request.app.state.deployment_providers  # type: ignore[no-any-return]


def get_email_delivery(request: Request) -> EmailDelivery:
    return request.app.state.email_delivery  # type: ignore[no-any-return]


def get_vision_provider(request: Request) -> VisionProvider:
    return request.app.state.vision_provider  # type: ignore[no-any-return]


def get_rag_profile_registry(request: Request) -> RagProfileRegistry:
    return request.app.state.rag_profile_registry  # type: ignore[no-any-return]


def get_rag_document_fetcher(request: Request) -> RagDocumentFetcher:
    return request.app.state.rag_document_fetcher  # type: ignore[no-any-return]


def get_rag_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RagRepository:
    repository: RagRepository | None = request.app.state.rag_repository
    if repository is not None:
        return repository
    return SqlAlchemyRagRepository(session)


def get_vision_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> VisionRepository:
    repository: VisionRepository | None = request.app.state.vision_repository
    if repository is not None:
        return repository
    return SqlAlchemyVisionRepository(session)


def get_project_provisioner(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectProvisioner:
    provisioner: ProjectProvisioner | None = request.app.state.project_provisioner
    if provisioner is not None:
        return provisioner
    return SqlAlchemyProjectProvisioner(session)


def get_id_generator(request: Request) -> IdGenerator:
    generator: IdGenerator | None = request.app.state.id_generator
    if generator is not None:
        return generator
    return UuidIdGenerator()


def get_rag_source_service(
    repository: Annotated[RagRepository, Depends(get_rag_repository)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RagSourceService:
    return RagSourceService(
        repository=repository,
        ids=ids,
        extractor=DocumentExtractor(
            max_bytes=settings.rag_max_file_bytes,
            max_characters=settings.rag_max_source_bytes,
        ),
    )


def get_assistant_model(request: Request) -> AssistantModel:
    return request.app.state.assistant_model  # type: ignore[no-any-return]


def get_assistant_models(request: Request) -> dict[str, AssistantModel]:
    models: dict[str, AssistantModel] = dict(request.app.state.assistant_models or {})
    default_provider = request.app.state.settings.assistant_provider
    legacy_model: AssistantModel | None = request.app.state.assistant_model
    if legacy_model is not None:
        models[default_provider] = legacy_model
    return models


def get_assistant_embedding_model(request: Request) -> AssistantEmbeddingModel | None:
    return request.app.state.assistant_embedding_model  # type: ignore[no-any-return]


def get_assistant_operations(request: Request) -> AssistantOperationsRegistry:
    return request.app.state.assistant_operations  # type: ignore[no-any-return]


def get_assistant_knowledge_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AssistantKnowledgeRepository:
    repository: AssistantKnowledgeRepository | None = (
        request.app.state.assistant_knowledge_repository
    )
    if repository is not None:
        return repository
    return SqlAlchemyAssistantKnowledgeRepository(session)


def get_assistant_acceptance_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AssistantAcceptanceRepository:
    repository: AssistantAcceptanceRepository | None = request.app.state.assistant_acceptance
    if repository is not None:
        return repository
    return SqlAlchemyAssistantAcceptanceRepository(session)


# --- Read-only variants -------------------------------------------------
#
# Read routes use these so a query costs one database round trip instead of
# three. They share a single autocommit session per request. Write routes
# keep the transactional dependencies above.


def get_read_project_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_read_session)],
) -> ProjectRepository:
    repository: ProjectRepository | None = request.app.state.project_repository
    if repository is not None:
        return repository
    return SqlAlchemyProjectRepository(session)


def get_read_app_data_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_read_session)],
) -> AppDataRepository:
    repository: AppDataRepository | None = request.app.state.app_data_repository
    if repository is not None:
        return repository
    return SqlAlchemyAppDataRepository(session)


def get_read_app_version_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_read_session)],
) -> AppVersionRepository:
    repository: AppVersionRepository | None = request.app.state.app_version_repository
    if repository is not None:
        return repository
    return SqlAlchemyAppVersionRepository(session)


def get_read_deployment_repository(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_read_session)],
) -> DeploymentRepository:
    repository: DeploymentRepository | None = request.app.state.deployment_repository
    if repository is not None:
        return repository
    return SqlAlchemyDeploymentRepository(session)


def get_read_project_provisioner(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_read_session)],
) -> ProjectProvisioner:
    provisioner: ProjectProvisioner | None = request.app.state.project_provisioner
    if provisioner is not None:
        return provisioner
    return SqlAlchemyProjectProvisioner(session)


def get_project_service(
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    provisioner: Annotated[ProjectProvisioner, Depends(get_project_provisioner)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
) -> ProjectService:
    return ProjectService(projects=projects, provisioner=provisioner, ids=ids)


def get_app_data_service(
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    app_data: Annotated[AppDataRepository, Depends(get_app_data_repository)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
) -> AppDataService:
    return AppDataService(projects=projects, app_data=app_data, ids=ids)


class _UnusedAssistantAcceptance:
    """Generation routes never call acceptance; acceptance has its own service."""

    async def accept(self, **kwargs: object) -> None:
        raise AssertionError("Proposal acceptance is not available on the generation route.")


def get_read_assistant_service(
    model: Annotated[AssistantModel, Depends(get_assistant_model)],
    models: Annotated[dict[str, AssistantModel], Depends(get_assistant_models)],
    projects: Annotated[ProjectRepository, Depends(get_read_project_repository)],
    app_data: Annotated[AppDataRepository, Depends(get_read_app_data_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rag_profiles: Annotated[RagProfileRegistry, Depends(get_rag_profile_registry)],
) -> AssistantService:
    """Build the generation service without a transactional database session.

    Reads complete before model calls, and the autocommit session is closed by
    FastAPI before remote generation begins. Acceptance uses the transactional
    service below so document/schema/seed writes remain one atomic operation.
    """
    return AssistantService(
        model=model,
        projects=projects,
        app_data=app_data,
        acceptance=cast("AssistantAcceptanceRepository", _UnusedAssistantAcceptance()),
        max_repair_attempts=settings.assistant_max_repair_attempts,
        models=models,
        default_provider=settings.assistant_provider,
        generation_timeout_seconds=settings.assistant_generation_timeout_seconds,
        design_pipeline_v2=settings.assistant_design_pipeline_enabled,
        design_stage_timeout_seconds=settings.assistant_design_stage_timeout_seconds,
        high_fidelity_total_timeout_seconds=(
            settings.assistant_high_fidelity_total_timeout_seconds
        ),
        high_fidelity_stage_timeout_seconds=(
            settings.assistant_high_fidelity_stage_timeout_seconds
        ),
        design_stage_max_repair_attempts=(
            settings.assistant_design_stage_max_repair_attempts
        ),
        rag_profiles=rag_profiles,
    )


def get_assistant_service(
    model: Annotated[AssistantModel, Depends(get_assistant_model)],
    models: Annotated[dict[str, AssistantModel], Depends(get_assistant_models)],
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    app_data: Annotated[AppDataRepository, Depends(get_app_data_repository)],
    acceptance: Annotated[
        AssistantAcceptanceRepository, Depends(get_assistant_acceptance_repository)
    ],
    knowledge: Annotated[AssistantKnowledgeRepository, Depends(get_assistant_knowledge_repository)],
    embeddings: Annotated[AssistantEmbeddingModel | None, Depends(get_assistant_embedding_model)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rag_profiles: Annotated[RagProfileRegistry, Depends(get_rag_profile_registry)],
) -> AssistantService:
    return AssistantService(
        model=model,
        projects=projects,
        app_data=app_data,
        acceptance=acceptance,
        max_repair_attempts=settings.assistant_max_repair_attempts,
        knowledge=knowledge,
        embeddings=embeddings,
        embedding_model=settings.ollama_embedding_model,
        help_chunk_limit=settings.assistant_help_chunk_limit,
        models=models,
        default_provider=settings.assistant_provider,
        generation_timeout_seconds=settings.assistant_generation_timeout_seconds,
        design_pipeline_v2=settings.assistant_design_pipeline_enabled,
        design_stage_timeout_seconds=settings.assistant_design_stage_timeout_seconds,
        high_fidelity_total_timeout_seconds=(
            settings.assistant_high_fidelity_total_timeout_seconds
        ),
        high_fidelity_stage_timeout_seconds=(
            settings.assistant_high_fidelity_stage_timeout_seconds
        ),
        design_stage_max_repair_attempts=(
            settings.assistant_design_stage_max_repair_attempts
        ),
        rag_profiles=rag_profiles,
    )


def get_read_project_service(
    projects: Annotated[ProjectRepository, Depends(get_read_project_repository)],
    provisioner: Annotated[ProjectProvisioner, Depends(get_read_project_provisioner)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
) -> ProjectService:
    return ProjectService(projects=projects, provisioner=provisioner, ids=ids)


def get_read_app_data_service(
    projects: Annotated[ProjectRepository, Depends(get_read_project_repository)],
    app_data: Annotated[AppDataRepository, Depends(get_read_app_data_repository)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
) -> AppDataService:
    return AppDataService(projects=projects, app_data=app_data, ids=ids)


def get_export_react_use_case(
    generator: Annotated[ProjectGenerator, Depends(get_project_generator)],
    versions: Annotated[AppVersionRepository, Depends(get_app_version_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ExportReactProjectUseCase:
    return ExportReactProjectUseCase(
        generator=generator,
        app_versions=AppVersionService(versions),
        limits=ManifestLimits(
            max_screens=settings.export_max_screens,
            max_routes=settings.export_max_routes,
            max_nodes=settings.export_max_nodes,
            max_depth=settings.export_max_depth,
            max_graphs=settings.export_max_graphs,
            max_logic_nodes=settings.export_max_logic_nodes,
            max_edges=settings.export_max_edges,
        ),
        timeout_seconds=settings.export_generation_timeout_seconds,
    )


def get_runtime_preview_service(
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    versions: Annotated[AppVersionRepository, Depends(get_app_version_repository)],
    app_data: Annotated[AppDataRepository, Depends(get_app_data_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RuntimePreviewService:
    return RuntimePreviewService(
        projects=projects,
        app_versions=AppVersionService(versions),
        app_data=app_data,
        max_seed_records=settings.runtime_preview_max_seed_records,
        limits=ManifestLimits(
            max_screens=settings.export_max_screens,
            max_routes=settings.export_max_routes,
            max_nodes=settings.export_max_nodes,
            max_depth=settings.export_max_depth,
            max_graphs=settings.export_max_graphs,
            max_logic_nodes=settings.export_max_logic_nodes,
            max_edges=settings.export_max_edges,
        ),
    )


def get_read_deployment_service(
    projects: Annotated[ProjectRepository, Depends(get_read_project_repository)],
    deployments: Annotated[DeploymentRepository, Depends(get_read_deployment_repository)],
    versions: Annotated[AppVersionRepository, Depends(get_read_app_version_repository)],
    generator: Annotated[ProjectGenerator, Depends(get_project_generator)],
    providers: Annotated[
        dict[DeploymentProviderName, DeploymentProvider], Depends(get_deployment_providers)
    ],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> DeploymentService:
    return DeploymentService(
        projects=projects,
        deployments=deployments,
        app_versions=AppVersionService(versions),
        generator=generator,
        providers=providers,
        ids=ids,
        limits=ManifestLimits(
            max_screens=settings.export_max_screens,
            max_routes=settings.export_max_routes,
            max_nodes=settings.export_max_nodes,
            max_depth=settings.export_max_depth,
            max_graphs=settings.export_max_graphs,
            max_logic_nodes=settings.export_max_logic_nodes,
            max_edges=settings.export_max_edges,
        ),
        generation_timeout_seconds=settings.export_generation_timeout_seconds,
        runtime_base_url=settings.public_backend_url,
        extra_runtime_headers=settings.runtime_extra_request_headers,
        stale_timeout_seconds=settings.deployment_stale_timeout_seconds,
        max_concurrent_refreshes=settings.deployment_max_concurrent_refreshes,
    )


def get_runtime_service(
    request: Request,
    versions: Annotated[AppVersionRepository, Depends(get_app_version_repository)],
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    app_data: Annotated[AppDataRepository, Depends(get_app_data_repository)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
    email: Annotated[EmailDelivery, Depends(get_email_delivery)],
    rag_repository: Annotated[RagRepository, Depends(get_rag_repository)],
    rag_profiles: Annotated[RagProfileRegistry, Depends(get_rag_profile_registry)],
    rag_fetcher: Annotated[RagDocumentFetcher, Depends(get_rag_document_fetcher)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RuntimeService:
    rag = RuntimeRagService(
        repository=rag_repository,
        app_data=app_data,
        profiles=rag_profiles,
        ids=ids,
        url_fetcher=rag_fetcher,
        extractor=DocumentExtractor(
            max_bytes=settings.rag_max_file_bytes,
            max_characters=settings.rag_max_source_bytes,
        ),
        max_documents=settings.rag_max_documents_per_action,
        max_chunks=settings.rag_max_chunks_per_action,
        max_context_characters=settings.rag_max_context_characters,
        max_output_tokens=settings.rag_max_output_tokens,
        max_agent_iterations=settings.rag_max_agent_iterations,
        max_file_sources=settings.rag_max_file_sources_per_project,
        max_stored_source_characters=(settings.rag_max_stored_source_characters_per_project),
        quota=InMemoryRagQuotaGuard(limiter=request.app.state.rate_limiter, settings=settings),
    )
    return RuntimeService(
        versions=versions,
        projects=projects,
        app_data=app_data,
        ids=ids,
        email=email,
        rag=rag,
    )


def get_runtime_vision_service(
    versions: Annotated[AppVersionRepository, Depends(get_app_version_repository)],
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    repository: Annotated[VisionRepository, Depends(get_vision_repository)],
    provider: Annotated[VisionProvider, Depends(get_vision_provider)],
    email: Annotated[EmailDelivery, Depends(get_email_delivery)],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RuntimeVisionService:
    return RuntimeVisionService(
        versions=versions,
        projects=projects,
        repository=repository,
        provider=provider,
        email=email,
        ids=ids,
        secret=settings.runtime_auth_secret.get_secret_value(),
        login_code_ttl_seconds=settings.runtime_login_code_ttl_seconds,
        session_max_age_seconds=settings.runtime_session_max_age_seconds,
        device_binding_max_age_seconds=settings.runtime_biometric_device_max_age_seconds,
        challenge_ttl_seconds=settings.vision_challenge_ttl_seconds,
        max_media_bytes=settings.vision_max_media_bytes,
        verification_threshold=settings.vision_verification_threshold,
        consent_policy_version=settings.vision_consent_policy_version,
    )


def get_deployment_service(
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    deployments: Annotated[DeploymentRepository, Depends(get_deployment_repository)],
    versions: Annotated[AppVersionRepository, Depends(get_app_version_repository)],
    generator: Annotated[ProjectGenerator, Depends(get_project_generator)],
    providers: Annotated[
        dict[DeploymentProviderName, DeploymentProvider], Depends(get_deployment_providers)
    ],
    ids: Annotated[IdGenerator, Depends(get_id_generator)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> DeploymentService:
    return DeploymentService(
        projects=projects,
        deployments=deployments,
        app_versions=AppVersionService(versions),
        generator=generator,
        providers=providers,
        ids=ids,
        limits=ManifestLimits(
            max_screens=settings.export_max_screens,
            max_routes=settings.export_max_routes,
            max_nodes=settings.export_max_nodes,
            max_depth=settings.export_max_depth,
            max_graphs=settings.export_max_graphs,
            max_logic_nodes=settings.export_max_logic_nodes,
            max_edges=settings.export_max_edges,
        ),
        generation_timeout_seconds=settings.export_generation_timeout_seconds,
        runtime_base_url=settings.public_backend_url,
        extra_runtime_headers=settings.runtime_extra_request_headers,
        stale_timeout_seconds=settings.deployment_stale_timeout_seconds,
        max_concurrent_refreshes=settings.deployment_max_concurrent_refreshes,
    )


async def submit_prepared_deployment(
    request: Request,
    deployment: Deployment,
    source: DeploymentSource,
) -> None:
    repository: DeploymentRepository | None = request.app.state.deployment_repository
    if repository is not None:
        worker = DeploymentSubmissionWorker(
            deployments=repository,
            providers=request.app.state.deployment_providers,
        )
        await worker.submit(deployment, source)
        return
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        worker = DeploymentSubmissionWorker(
            deployments=SqlAlchemyDeploymentRepository(session),
            providers=request.app.state.deployment_providers,
        )
        await worker.submit(deployment, source)


def client_identifier(request: Request, settings: Settings) -> str:
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        candidate = forwarded.split(",")[0].strip()
        if candidate:
            return candidate
    return request.client.host if request.client else "unknown"


def rate_limit(
    scope: str,
    setting_name: str,
    *,
    path_parameter: str | None = None,
) -> Callable[[Request], Awaitable[None]]:
    async def dependency(request: Request) -> None:
        settings: Settings = request.app.state.settings
        if not settings.rate_limit_enabled:
            return
        spec = RateLimitSpec(getattr(settings, setting_name))
        limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
        resource = request.path_params.get(path_parameter, "") if path_parameter else ""
        key = f"{scope}:{resource}:{client_identifier(request, settings)}"
        retry_after = await limiter.hit(key=key, spec=spec)
        if retry_after is not None:
            raise RateLimitedError(retry_after_seconds=retry_after)

    return dependency
