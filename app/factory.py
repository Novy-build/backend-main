"""Application factory and dependency composition."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app import __version__
from app.application.ports.assistant_acceptance import AssistantAcceptanceRepository
from app.application.ports.assistant_model import AssistantEmbeddingModel, AssistantModel
from app.application.ports.auth_provider import AccessTokenVerifier, AuthProvider
from app.application.ports.deployment_provider import DeploymentProvider
from app.application.ports.email_delivery import EmailDelivery
from app.application.ports.id_generator import IdGenerator
from app.application.ports.project_generator import ProjectGenerator
from app.application.ports.project_provisioner import ProjectProvisioner
from app.application.ports.rag import RagDocumentFetcher, RagProfileRegistry
from app.application.ports.vision_provider import VisionProvider
from app.application.use_cases.auth import AuthService
from app.domain.entities.deployment import DeploymentProviderName
from app.domain.repositories.app_data_repository import AppDataRepository
from app.domain.repositories.app_version_repository import AppVersionRepository
from app.domain.repositories.assistant_knowledge_repository import AssistantKnowledgeRepository
from app.domain.repositories.deployment_repository import DeploymentRepository
from app.domain.repositories.profile_repository import ProfileRepository
from app.domain.repositories.project_repository import ProjectRepository
from app.domain.repositories.rag_repository import RagRepository
from app.domain.repositories.vision_repository import VisionRepository
from app.infrastructure.assistant.ollama import OllamaAssistantModel
from app.infrastructure.assistant.opencode import OpenCodeAssistantModel, OpenCodeModelConfig
from app.infrastructure.assistant.openrouter import OpenRouterAssistantModel
from app.infrastructure.assistant.operations import AssistantOperationsRegistry
from app.infrastructure.assistant.unavailable import UnavailableAssistantModel
from app.infrastructure.auth.dummy import DummyAuthProvider
from app.infrastructure.auth.jwt import SupabaseJwtVerifier
from app.infrastructure.auth.supabase import SupabaseAuthProvider
from app.infrastructure.auth.unavailable import UnavailableAuthProvider
from app.infrastructure.build.node_static import NodeStaticSiteBuilder
from app.infrastructure.config import Settings, get_settings
from app.infrastructure.database import create_engine, create_session_factory, warm_pool
from app.infrastructure.deployment.development import DevelopmentDeploymentProvider
from app.infrastructure.deployment.netlify import NetlifyDeploymentProvider
from app.infrastructure.deployment.vercel import VercelDeploymentProvider
from app.infrastructure.email.development import DevelopmentEmailDelivery
from app.infrastructure.email.resend import ResendEmailDelivery
from app.infrastructure.email.unavailable import UnavailableEmailDelivery
from app.infrastructure.generation.react_vite import ReactViteProjectGenerator
from app.infrastructure.ids import UuidIdGenerator
from app.infrastructure.logging import configure_logging
from app.infrastructure.persistence.deployment_repository import SqlAlchemyDeploymentRepository
from app.infrastructure.persistence.in_memory_app_versions import InMemoryAppVersionRepository
from app.infrastructure.persistence.in_memory_assistant_acceptance import (
    InMemoryAssistantAcceptanceRepository,
)
from app.infrastructure.persistence.in_memory_assistant_knowledge import (
    InMemoryAssistantKnowledgeRepository,
)
from app.infrastructure.persistence.in_memory_deployments import InMemoryDeploymentRepository
from app.infrastructure.persistence.in_memory_profile_repository import InMemoryProfileRepository
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryAppDataRepository,
    InMemoryProjectProvisioner,
    InMemoryProjectRepository,
    InMemoryProjectStore,
)
from app.infrastructure.persistence.in_memory_vision import InMemoryVisionRepository
from app.infrastructure.persistence.profile_repository import SqlAlchemyProfileRepository
from app.infrastructure.rag.documents import DocumentExtractor, SafeUrlDocumentFetcher
from app.infrastructure.rag.profiles import ConfiguredRagProfileRegistry
from app.infrastructure.rate_limit import SlidingWindowRateLimiter
from app.infrastructure.runtime_origins import RuntimeOriginRegistry
from app.infrastructure.vision.development import DevelopmentVisionProvider
from app.infrastructure.vision.unavailable import UnavailableVisionProvider
from app.presentation.errors import install_exception_handlers
from app.presentation.middleware.body_limit import BodyLimitMiddleware
from app.presentation.middleware.csrf import CsrfMiddleware
from app.presentation.middleware.request_context import RequestContextMiddleware
from app.presentation.middleware.runtime_cors import RuntimeCorsMiddleware
from app.presentation.routes import (
    app_data,
    assistant,
    auth,
    deployments,
    exports,
    health,
    projects,
    rag,
    runtime,
)

logger = logging.getLogger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    auth_provider: AuthProvider | None = None,
    profile_repository: ProfileRepository | None = None,
    project_generator: ProjectGenerator | None = None,
    project_repository: ProjectRepository | None = None,
    app_data_repository: AppDataRepository | None = None,
    app_version_repository: AppVersionRepository | None = None,
    deployment_repository: DeploymentRepository | None = None,
    deployment_providers: dict[DeploymentProviderName, DeploymentProvider] | None = None,
    email_delivery: EmailDelivery | None = None,
    project_provisioner: ProjectProvisioner | None = None,
    id_generator: IdGenerator | None = None,
    engine: AsyncEngine | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    token_verifier: AccessTokenVerifier | None = None,
    assistant_model: AssistantModel | None = None,
    assistant_models: dict[str, AssistantModel] | None = None,
    assistant_embedding_model: AssistantEmbeddingModel | None = None,
    assistant_acceptance: AssistantAcceptanceRepository | None = None,
    assistant_knowledge_repository: AssistantKnowledgeRepository | None = None,
    vision_repository: VisionRepository | None = None,
    vision_provider: VisionProvider | None = None,
    rag_repository: RagRepository | None = None,
    rag_profile_registry: RagProfileRegistry | None = None,
    rag_document_fetcher: RagDocumentFetcher | None = None,
    assistant_operations: AssistantOperationsRegistry | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    database_configured = engine is not None or session_factory is not None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned_engine = False
        if app.state.engine is None:
            app.state.engine = create_engine(resolved_settings)
            owned_engine = True
        if app.state.session_factory is None:
            app.state.session_factory = create_session_factory(app.state.engine)
        if resolved_settings.database_warm_pool_connections > 0:
            try:
                await warm_pool(
                    app.state.engine,
                    connections=resolved_settings.database_warm_pool_connections,
                )
            except Exception:
                logger.warning("Could not warm the database pool.", exc_info=True)
        if app.state.auth_provider is None:
            if resolved_settings.auth_mode == "dummy":
                logger.warning(
                    "Development dummy auth is enabled; passwords are ignored and accounts "
                    "are ephemeral."
                )
                app.state.auth_provider = DummyAuthProvider()
                app.state.profile_repository = InMemoryProfileRepository()
            elif resolved_settings.supabase_configured:
                app.state.auth_provider = SupabaseAuthProvider(
                    url=resolved_settings.supabase_url,
                    api_key=resolved_settings.supabase_api_key.get_secret_value(),
                    timeout_seconds=resolved_settings.supabase_timeout_seconds,
                )
            else:
                logger.warning("Supabase auth is not configured; auth endpoints are unavailable.")
                app.state.auth_provider = UnavailableAuthProvider()

        if (
            app.state.token_verifier is None
            and resolved_settings.auth_mode == "supabase"
            and resolved_settings.supabase_configured
        ):
            if resolved_settings.supabase_jwt_verification_enabled:
                app.state.token_verifier = SupabaseJwtVerifier(
                    url=resolved_settings.supabase_url,
                    api_key=resolved_settings.supabase_api_key.get_secret_value(),
                    timeout_seconds=resolved_settings.supabase_timeout_seconds,
                    jwks_cache_ttl_seconds=resolved_settings.jwks_cache_ttl_seconds,
                    audience=resolved_settings.supabase_jwt_audience,
                )
            else:
                logger.warning(
                    "Offline access-token verification is disabled; every authenticated "
                    "request will call the identity provider."
                )

        if app.state.profile_repository is None:
            app.state.profile_repository = SqlAlchemyProfileRepository(app.state.session_factory)

        if app.state.auth_service is None:
            # One service for the whole application: the profile and session
            # caches it keeps are only useful if they outlive a single request.
            app.state.auth_service = AuthService(
                auth_provider=app.state.auth_provider,
                profiles=app.state.profile_repository,
                profile_cache_ttl_seconds=resolved_settings.profile_cache_ttl_seconds,
                token_verifier=app.state.token_verifier,
                session_cache_ttl_seconds=resolved_settings.session_cache_ttl_seconds,
            )

        if (
            resolved_settings.auth_mode == "dummy"
            and not database_configured
            and app.state.project_repository is None
        ):
            logger.warning(
                "Development dummy auth is enabled; projects are stored in memory and are "
                "lost when the server restarts."
            )
            store = InMemoryProjectStore()
            projects_repository = InMemoryProjectRepository(store)
            memory_app_data = InMemoryAppDataRepository(store)
            app.state.project_repository = projects_repository
            app.state.app_data_repository = memory_app_data
            if app.state.assistant_acceptance is None:
                app.state.assistant_acceptance = InMemoryAssistantAcceptanceRepository(store)
            if app.state.assistant_knowledge_repository is None:
                app.state.assistant_knowledge_repository = InMemoryAssistantKnowledgeRepository()
            app.state.project_provisioner = InMemoryProjectProvisioner(
                store,
                projects_repository,
                memory_app_data,
            )
            if app.state.app_version_repository is None:
                app.state.app_version_repository = InMemoryAppVersionRepository()
            if app.state.deployment_repository is None:
                app.state.deployment_repository = InMemoryDeploymentRepository()
            if app.state.vision_repository is None:
                app.state.vision_repository = InMemoryVisionRepository()

        if app.state.email_delivery is None:
            if resolved_settings.email_mode == "resend":
                app.state.email_delivery = ResendEmailDelivery(
                    api_key=resolved_settings.resend_api_key.get_secret_value(),
                    from_address=resolved_settings.email_from_address,
                    timeout_seconds=resolved_settings.email_timeout_seconds,
                )
            elif resolved_settings.email_mode == "development":
                app.state.email_delivery = DevelopmentEmailDelivery()
            else:
                app.state.email_delivery = UnavailableEmailDelivery()

        if app.state.vision_provider is None:
            if resolved_settings.vision_mode == "development":
                app.state.vision_provider = DevelopmentVisionProvider()
            elif resolved_settings.vision_mode == "deepface":
                from app.infrastructure.vision.deepface import (
                    DeepFaceVisionProvider,
                    InstalledDeepFaceEngine,
                    VisionTemplateCipher,
                    decode_template_key,
                )

                app.state.vision_provider = DeepFaceVisionProvider(
                    cipher=VisionTemplateCipher(
                        decode_template_key(
                            resolved_settings.vision_template_encryption_key.get_secret_value()
                        )
                    ),
                    liveness_threshold=resolved_settings.vision_liveness_threshold,
                    inference_concurrency=resolved_settings.vision_inference_concurrency,
                    engine=InstalledDeepFaceEngine(
                        model_home=Path(resolved_settings.vision_model_home),
                        detector=resolved_settings.vision_deepface_detector,
                        max_media_bytes=resolved_settings.vision_max_media_bytes,
                        max_image_pixels=resolved_settings.vision_max_image_pixels,
                        min_face_ratio=resolved_settings.vision_min_face_ratio,
                        min_detector_confidence=(resolved_settings.vision_min_detector_confidence),
                    ),
                )
            else:
                app.state.vision_provider = UnavailableVisionProvider()

        if app.state.rag_profile_registry is None:
            app.state.rag_profile_registry = ConfiguredRagProfileRegistry(resolved_settings)
        if app.state.rag_document_fetcher is None:
            app.state.rag_document_fetcher = SafeUrlDocumentFetcher(
                extractor=DocumentExtractor(
                    max_bytes=resolved_settings.rag_max_source_bytes,
                    max_characters=resolved_settings.rag_max_source_bytes,
                ),
                timeout_seconds=resolved_settings.rag_timeout_seconds,
                max_bytes=resolved_settings.rag_max_source_bytes,
                allow_http=resolved_settings.environment != "production",
            )

        if app.state.assistant_models is None:
            app.state.assistant_models = {}
            if app.state.assistant_model is not None:
                app.state.assistant_models[resolved_settings.assistant_provider] = (
                    app.state.assistant_model
                )
            elif resolved_settings.assistant_mode == "local":
                enabled = resolved_settings.assistant_enabled_provider_list
                ollama_model = OllamaAssistantModel(
                    base_url=resolved_settings.ollama_base_url,
                    model=resolved_settings.ollama_model,
                    embedding_model=resolved_settings.ollama_embedding_model,
                    timeout_seconds=resolved_settings.assistant_timeout_seconds,
                    context_length=resolved_settings.ollama_context_length,
                    max_output_tokens=resolved_settings.assistant_max_output_tokens,
                    embedding_dimensions=resolved_settings.ollama_embedding_dimensions,
                    keep_alive=resolved_settings.ollama_keep_alive,
                    image_input=resolved_settings.ollama_image_input,
                )
                if "ollama" in enabled:
                    app.state.assistant_models["ollama"] = ollama_model
                app.state.assistant_embedding_model = ollama_model
                if "opencode" in enabled:
                    app.state.assistant_models["opencode"] = OpenCodeAssistantModel(
                        base_url=resolved_settings.opencode_base_url,
                        username=resolved_settings.opencode_username,
                        password=resolved_settings.opencode_password.get_secret_value(),
                        models=(
                            OpenCodeModelConfig(
                                id="nemotron-super",
                                name="Nemotron 3.5 Super VL",
                                provider_id=resolved_settings.opencode_provider_id,
                                model_id=resolved_settings.opencode_model,
                                require_zero_cost=(resolved_settings.opencode_require_zero_cost),
                                cost_warning=False,
                                usage_note="Free OpenCode quota; remote processing.",
                                variant="low",
                            ),
                            OpenCodeModelConfig(
                                id="gpt-6.1-terra",
                                name="GPT-6.1 Terra",
                                provider_id=(resolved_settings.opencode_openai_provider_id),
                                model_id=resolved_settings.opencode_openai_model,
                                require_zero_cost=False,
                                cost_warning=True,
                                usage_note=(
                                    "Uses the OpenAI account connected to OpenCode and counts "
                                    "against its plan or API billing."
                                ),
                                variant="high",
                            ),
                            OpenCodeModelConfig(
                                id="gpt-6.1-terra-fast",
                                name="GPT-6.1 Terra Fast",
                                provider_id=(resolved_settings.opencode_openai_provider_id),
                                model_id=resolved_settings.opencode_openai_fast_model,
                                require_zero_cost=False,
                                cost_warning=True,
                                usage_note=(
                                    "Faster OpenAI-account model for structured app generation; "
                                    "counts against its plan or API billing."
                                ),
                                variant="low",
                            ),
                        ),
                        default_model_id="gpt-6.1-terra",
                        agent_id=resolved_settings.opencode_agent_id,
                        directory=resolved_settings.opencode_directory,
                        timeout_seconds=resolved_settings.assistant_timeout_seconds,
                    )
                if (
                    "openrouter" in enabled
                    and resolved_settings.openrouter_api_key.get_secret_value().strip()
                    and resolved_settings.openrouter_model.strip()
                ):
                    app.state.assistant_models["openrouter"] = OpenRouterAssistantModel(
                        api_key=resolved_settings.openrouter_api_key.get_secret_value(),
                        model=resolved_settings.openrouter_model,
                        timeout_seconds=resolved_settings.assistant_timeout_seconds,
                        max_output_tokens=resolved_settings.assistant_max_output_tokens,
                        image_input=resolved_settings.openrouter_image_input,
                    )
                else:
                    app.state.assistant_models["openrouter"] = UnavailableAssistantModel(
                        provider="openrouter",
                        model=resolved_settings.openrouter_model,
                        image_input=resolved_settings.openrouter_image_input,
                        location="remote",
                        cost_warning=True,
                    )
                app.state.assistant_models.setdefault(
                    "opencode",
                    UnavailableAssistantModel(
                        provider="opencode",
                        model=(
                            f"{resolved_settings.opencode_provider_id}/"
                            f"{resolved_settings.opencode_model}"
                        ),
                        image_input=True,
                        location="remote",
                    ),
                )
                app.state.assistant_models.setdefault(
                    "ollama",
                    UnavailableAssistantModel(
                        provider="ollama",
                        model=resolved_settings.ollama_model,
                        image_input=resolved_settings.ollama_image_input,
                        location="local",
                    ),
                )
                app.state.assistant_model = app.state.assistant_models.get(
                    resolved_settings.assistant_provider
                )
            else:
                for provider_id, location, cost_warning in (
                    ("opencode", "remote", False),
                    ("ollama", "local", False),
                    ("openrouter", "remote", True),
                ):
                    app.state.assistant_models[provider_id] = UnavailableAssistantModel(
                        provider=provider_id,
                        location=location,
                        cost_warning=cost_warning,
                    )
                app.state.assistant_model = app.state.assistant_models[
                    resolved_settings.assistant_provider
                ]
        elif app.state.assistant_model is None:
            app.state.assistant_model = app.state.assistant_models.get(
                resolved_settings.assistant_provider,
                UnavailableAssistantModel(provider=resolved_settings.assistant_provider),
            )

        if app.state.deployment_providers is None:
            app.state.deployment_providers = _deployment_providers(resolved_settings)

        app.state.auth_configured = not isinstance(app.state.auth_provider, UnavailableAuthProvider)
        try:
            yield
        finally:
            provider: Any = app.state.auth_provider
            close = getattr(provider, "aclose", None)
            if close is not None:
                await close()
            verifier: Any = app.state.token_verifier
            close_verifier = getattr(verifier, "aclose", None)
            if close_verifier is not None:
                await close_verifier()
            if owned_engine and app.state.engine is not None:
                await app.state.engine.dispose()
            email_provider: Any = app.state.email_delivery
            close_email = getattr(email_provider, "aclose", None)
            if close_email is not None:
                await close_email()
            closed: set[int] = set()
            for assistant_provider in app.state.assistant_models.values():
                if id(assistant_provider) in closed:
                    continue
                closed.add(id(assistant_provider))
                close_assistant = getattr(assistant_provider, "aclose", None)
                if close_assistant is not None:
                    await close_assistant()
            embedding_provider: Any = app.state.assistant_embedding_model
            if embedding_provider is not None and id(embedding_provider) not in closed:
                close_embedding = getattr(embedding_provider, "aclose", None)
                if close_embedding is not None:
                    await close_embedding()
            for deployment_provider in app.state.deployment_providers.values():
                await deployment_provider.aclose()
            await app.state.vision_provider.aclose()
            close_rag = getattr(app.state.rag_profile_registry, "aclose", None)
            if close_rag is not None:
                await close_rag()
            await app.state.rag_document_fetcher.aclose()

    app = FastAPI(
        title="Novy Backend API",
        version=__version__,
        description=(
            "Builder authentication, project persistence, React generation, and "
            "generated-app runtime APIs for Novy."
        ),
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.auth_provider = auth_provider
    app.state.token_verifier = token_verifier
    app.state.auth_service = None
    app.state.profile_repository = profile_repository
    app.state.project_repository = project_repository
    app.state.app_data_repository = app_data_repository
    app.state.app_version_repository = app_version_repository
    app.state.deployment_repository = deployment_repository
    app.state.vision_repository = vision_repository
    app.state.vision_provider = vision_provider
    app.state.rag_repository = rag_repository
    app.state.rag_profile_registry = rag_profile_registry
    app.state.rag_document_fetcher = rag_document_fetcher
    app.state.deployment_providers = deployment_providers
    app.state.email_delivery = email_delivery
    app.state.assistant_model = assistant_model
    app.state.assistant_models = assistant_models
    app.state.assistant_embedding_model = assistant_embedding_model
    app.state.assistant_acceptance = assistant_acceptance
    app.state.assistant_knowledge_repository = assistant_knowledge_repository
    app.state.assistant_operations = assistant_operations or AssistantOperationsRegistry(
        max_samples=resolved_settings.assistant_metrics_max_samples,
        failure_rate_alert=resolved_settings.assistant_failure_rate_alert,
        p95_latency_alert_ms=resolved_settings.assistant_p95_latency_alert_ms,
    )
    app.state.project_provisioner = project_provisioner
    app.state.assistant_acceptance = assistant_acceptance
    app.state.id_generator = id_generator or UuidIdGenerator()
    app.state.project_generator = project_generator or ReactViteProjectGenerator(
        max_archive_bytes=resolved_settings.export_archive_max_bytes,
        max_source_bytes=resolved_settings.export_source_max_bytes,
        max_files=resolved_settings.export_max_files,
    )
    app.state.auth_configured = auth_provider is not None and not isinstance(
        auth_provider, UnavailableAuthProvider
    )
    app.state.rate_limiter = SlidingWindowRateLimiter()
    if resolved_settings.assistant_design_pipeline_enabled:
        logger.warning(
            "Assistant design pipeline V2 is enabled",
            extra={
                "environment": resolved_settings.environment,
                "rollout": resolved_settings.assistant_design_pipeline_rollout,
            },
        )

    # Last added is outermost: request context -> CORS -> body limit -> CSRF.
    app.add_middleware(
        CsrfMiddleware,
        access_cookie_name=resolved_settings.session_cookie_name,
        refresh_cookie_name=resolved_settings.refresh_cookie_name,
        csrf_cookie_name=resolved_settings.csrf_cookie_name,
        api_prefix=resolved_settings.api_prefix,
    )
    app.add_middleware(
        BodyLimitMiddleware,
        max_bytes=resolved_settings.max_request_body_bytes,
        path_limits={
            f"{resolved_settings.api_prefix}/exports/react": (
                resolved_settings.export_manifest_max_bytes
            )
        },
        prefix_limits={
            f"{resolved_settings.api_prefix}/projects": resolved_settings.project_body_max_bytes,
            resolved_settings.runtime_prefix: max(
                resolved_settings.max_request_body_bytes,
                resolved_settings.vision_max_media_bytes + 131_072,
                resolved_settings.rag_max_file_bytes + 131_072,
            ),
        },
        suffix_limits={
            "/assistant/proposals": resolved_settings.assistant_request_max_bytes,
            "/assistant/help": resolved_settings.assistant_request_max_bytes,
        },
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID", "If-Match"],
        expose_headers=["X-Request-ID", "ETag", "Retry-After"],
        max_age=600,
    )
    origin_registry = RuntimeOriginRegistry(
        _deployment_origin_loader(app, session_factory),
        ttl_seconds=resolved_settings.runtime_origin_cache_ttl_seconds,
    )
    app.state.runtime_origin_registry = origin_registry
    app.add_middleware(
        RuntimeCorsMiddleware,
        prefix=resolved_settings.runtime_prefix,
        extra_allowed_headers=resolved_settings.runtime_extra_cors_headers,
        credentialed_origins=resolved_settings.effective_runtime_credentialed_origins,
        dynamic_credentialed_origins=origin_registry.origins,
    )
    app.add_middleware(
        RequestContextMiddleware,
        header_name=resolved_settings.request_id_header,
    )

    install_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router, prefix=resolved_settings.api_prefix)
    app.include_router(exports.router, prefix=resolved_settings.api_prefix)
    app.include_router(projects.router, prefix=resolved_settings.api_prefix)
    app.include_router(rag.router, prefix=resolved_settings.api_prefix)
    app.include_router(assistant.router, prefix=resolved_settings.api_prefix)
    app.include_router(app_data.router, prefix=resolved_settings.api_prefix)
    app.include_router(runtime.router, prefix=resolved_settings.runtime_prefix)
    app.include_router(deployments.router, prefix=resolved_settings.api_prefix)
    return app


def _deployment_origin_loader(
    app: FastAPI,
    session_factory: async_sessionmaker[AsyncSession] | None,
) -> Any:
    async def load() -> list[str]:
        repository: Any = app.state.deployment_repository
        if repository is not None:
            return list(await repository.list_live_urls())
        if session_factory is None:
            return []
        async with session_factory() as session:
            return list(await SqlAlchemyDeploymentRepository(session).list_live_urls())

    return load


def _deployment_providers(
    settings: Settings,
) -> dict[DeploymentProviderName, DeploymentProvider]:
    if settings.deployment_mode == "disabled":
        return {}
    if settings.deployment_mode == "development":
        return {"development": DevelopmentDeploymentProvider()}
    providers: dict[DeploymentProviderName, DeploymentProvider] = {}
    if settings.vercel_configured:
        providers["vercel"] = VercelDeploymentProvider(
            token=settings.vercel_token.get_secret_value(),
            team_id=settings.vercel_team_id,
            timeout_seconds=settings.deployment_provider_timeout_seconds,
        )
    if settings.netlify_configured:
        builder = NodeStaticSiteBuilder(
            npm_executable=settings.deployment_npm_executable,
            timeout_seconds=settings.deployment_build_timeout_seconds,
            max_files=settings.deployment_build_max_files,
            max_bytes=settings.deployment_build_max_bytes,
        )
        providers["netlify"] = NetlifyDeploymentProvider(
            token=settings.netlify_token.get_secret_value(),
            timeout_seconds=settings.deployment_provider_timeout_seconds,
            builder=builder,
        )
    return providers
