"""Typed application configuration."""

from __future__ import annotations

import base64
import json
import re
from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="NOVY_",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Novy Backend"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    runtime_prefix: str = "/runtime/v1"
    auth_mode: Literal["dummy", "supabase"] = "dummy"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/novy"
    # Operational-only destination used by the database-region migration
    # utility. The application never connects to this URL during normal use.
    migration_target_database_url: SecretStr = SecretStr("")
    database_pool_pre_ping: bool = False
    database_pool_size: int = Field(default=5, gt=0, le=50)
    database_max_overflow: int = Field(default=10, ge=0, le=50)
    database_pool_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    database_pool_recycle_seconds: int = Field(default=300, gt=0, le=3_600)
    database_warm_pool_connections: int = Field(default=2, ge=0, le=20)

    supabase_url: str = ""
    supabase_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices(
            "NOVY_SUPABASE_PUBLISHABLE_KEY",
            "NOVY_SUPABASE_ANON_KEY",
            "supabase_api_key",
            "supabase_anon_key",
        ),
    )
    supabase_timeout_seconds: float = 10.0

    # Offline access-token verification. Verifying the token against the
    # project JWKS removes a network round trip from every authenticated
    # request. Unverifiable tokens fall back to the provider.
    supabase_jwt_verification_enabled: bool = True
    supabase_jwt_audience: str = "authenticated"
    jwks_cache_ttl_seconds: float = Field(default=3600.0, ge=0, le=86_400)

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    runtime_credentialed_origins: list[str] = Field(default_factory=list)

    cookie_secure: bool | None = None
    cookie_domain: str | None = None
    session_cookie_name: str = "novy_access_token"
    refresh_cookie_name: str = "novy_refresh_token"
    csrf_cookie_name: str = "novy_csrf"
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    refresh_cookie_max_age_seconds: int = 60 * 60 * 24 * 30

    rate_limit_enabled: bool = True
    auth_register_rate_limit: str = "5/minute"
    auth_login_rate_limit: str = "10/minute"
    auth_refresh_rate_limit: str = "30/minute"
    auth_session_rate_limit: str = "120/minute"
    export_react_rate_limit: str = "5/minute"
    project_write_rate_limit: str = "120/minute"
    app_data_write_rate_limit: str = "240/minute"
    runtime_read_rate_limit: str = "240/minute"
    runtime_action_rate_limit: str = "60/minute"
    runtime_auth_rate_limit: str = "10/minute"
    runtime_vision_rate_limit: str = "20/minute"
    runtime_rag_ingest_rate_limit: str = "10/minute"
    runtime_rag_query_rate_limit: str = "30/minute"
    runtime_rag_upload_rate_limit: str = "10/minute"

    # Generated-application users are a separate realm from builder accounts.
    runtime_session_cookie_name: str = "novy_runtime_session"
    runtime_csrf_cookie_name: str = "novy_runtime_csrf"
    runtime_biometric_device_cookie_name: str = "novy_biometric_device"
    runtime_session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    runtime_cross_site_cookies: bool = False
    runtime_origin_cache_ttl_seconds: float = Field(default=30.0, ge=0, le=600)
    runtime_session_max_age_seconds: int = Field(default=3_600, gt=0, le=86_400)
    runtime_biometric_device_max_age_seconds: int = Field(
        default=60 * 60 * 24 * 180, gt=0, le=60 * 60 * 24 * 365
    )
    runtime_login_code_ttl_seconds: int = Field(default=600, gt=0, le=3_600)
    runtime_auth_secret: SecretStr = SecretStr("")

    vision_mode: Literal["disabled", "development", "deepface"] = "disabled"
    vision_challenge_ttl_seconds: int = Field(default=120, gt=0, le=600)
    vision_max_media_bytes: int = Field(default=5_242_880, gt=0, le=25_165_824)
    vision_verification_threshold: float = Field(default=0.55, ge=0, le=1)
    vision_consent_policy_version: str = "2026-11-15"
    vision_deepface_model: Literal["SFace"] = "SFace"
    vision_deepface_detector: Literal["opencv"] = "opencv"
    vision_liveness_threshold: float = Field(default=0.8, ge=0, le=1)
    vision_inference_concurrency: int = Field(default=1, ge=1, le=4)
    vision_model_home: str = "models/vision"
    vision_template_encryption_key: SecretStr = SecretStr("")
    vision_allow_model_downloads: bool = False
    vision_max_image_pixels: int = Field(default=12_000_000, gt=0, le=40_000_000)
    vision_min_face_ratio: float = Field(default=0.05, gt=0, le=1)
    vision_min_detector_confidence: float = Field(default=0.5, ge=0, le=1)

    assistant_mode: Literal["disabled", "local"] = "disabled"
    # Phase 10 rollout guard. Development is enabled by default after all
    # pipeline phases; production remains fail-closed unless an operator sets
    # rollout=production explicitly. Setting the legacy boolean false is the
    # immediate rollback switch and never changes stored Project documents.
    assistant_design_pipeline_v2: bool = True
    assistant_design_pipeline_rollout: Literal[
        "disabled", "development", "production"
    ] = "development"
    assistant_provider: Literal["opencode", "ollama", "openrouter"] = "opencode"
    assistant_enabled_providers: str = "opencode,ollama,openrouter"
    opencode_base_url: str = "http://127.0.0.1:4096"
    opencode_username: str = "opencode"
    opencode_password: SecretStr = SecretStr("")
    opencode_provider_id: str = "opencode"
    opencode_model: str = "nemotron-3.5-super-vl-free"
    opencode_openai_provider_id: str = "openai"
    opencode_openai_model: str = "gpt-6.1-terra"
    opencode_openai_fast_model: str = "gpt-6.1-terra-fast"
    opencode_agent_id: str = "novy-assistant"
    opencode_directory: str = "."
    opencode_require_zero_cost: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b-instruct"
    ollama_embedding_model: str = "embeddinggemma-2:270m-q8_0-text"
    ollama_image_input: bool = False
    ollama_context_length: int = Field(default=8_192, ge=4_096, le=65_536)
    ollama_embedding_dimensions: int = Field(default=256, ge=64, le=4_096)
    ollama_keep_alive: str = "5m"
    assistant_timeout_seconds: float = Field(default=300.0, gt=0, le=300)
    assistant_generation_timeout_seconds: float = Field(default=300.0, gt=0, le=300)
    assistant_design_stage_timeout_seconds: float = Field(default=120.0, gt=0, le=120)
    # High fidelity uses slower reasoning variants and several dependent stages.
    assistant_high_fidelity_total_timeout_seconds: float = Field(default=300.0, gt=0, le=300)
    assistant_high_fidelity_stage_timeout_seconds: float = Field(default=120.0, gt=0, le=120)
    assistant_design_stage_max_repair_attempts: int = Field(default=1, ge=0, le=1)
    assistant_max_output_tokens: int = Field(default=4_096, ge=256, le=8_192)
    assistant_max_repair_attempts: int = Field(default=2, ge=0, le=3)
    assistant_generate_rate_limit: str = "10/hour"
    assistant_help_rate_limit: str = "30/hour"
    assistant_accept_rate_limit: str = "20/hour"
    assistant_visual_review_rate_limit: str = "10/hour"
    assistant_probe_rate_limit: str = "60/hour"
    assistant_prompt_max_characters: int = Field(default=4_000, ge=1, le=20_000)
    assistant_knowledge_paths: str = ""
    assistant_help_chunk_limit: int = Field(default=6, ge=1, le=12)
    assistant_image_max_bytes: int = Field(default=3_145_728, gt=0, le=10_485_760)
    assistant_reference_max_count: int = Field(default=6, ge=1, le=8)
    assistant_reference_max_total_bytes: int = Field(default=12_582_912, gt=0, le=25_165_824)
    assistant_reference_max_pixels: int = Field(default=16_000_000, gt=0, le=40_000_000)
    assistant_reference_max_total_pixels: int = Field(
        default=40_000_000, gt=0, le=100_000_000
    )
    # Includes Base64 expansion and bounded JSON metadata for the decoded total above.
    assistant_request_max_bytes: int = Field(default=17_825_792, gt=0, le=35_651_584)
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_model: str = ""
    openrouter_image_input: bool = True

    assistant_metrics_max_samples: int = Field(default=1_000, ge=100, le=100_000)
    assistant_failure_rate_alert: float = Field(default=0.25, gt=0, le=1)
    assistant_p95_latency_alert_ms: int = Field(default=300_000, gt=0, le=300_000)

    # Generated-application RAG. These settings are deliberately separate from
    # the builder assistant so runtime availability, billing, and quotas cannot
    # leak across the two security boundaries.
    rag_mode: Literal["disabled", "development", "live"] = "disabled"
    rag_ollama_base_url: str = "http://127.0.0.1:11434"
    rag_ollama_embedding_model: str = "embeddinggemma-2:270m-q8_0-text"
    rag_ollama_chat_models: str = "qwen3:4b-instruct"
    rag_openrouter_api_key: SecretStr = SecretStr("")
    rag_openrouter_chat_models: str = ""
    rag_embedding_dimensions: Literal[256] = 256
    rag_timeout_seconds: float = Field(default=120.0, gt=0, le=300)
    rag_max_source_bytes: int = Field(default=2_097_152, gt=0, le=10_485_760)
    rag_max_file_bytes: int = Field(default=5_242_880, gt=0, le=25_165_824)
    rag_max_file_sources_per_project: int = Field(default=100, gt=0, le=1_000)
    rag_max_stored_source_characters_per_project: int = Field(
        default=10_000_000, gt=0, le=100_000_000
    )
    rag_max_documents_per_action: int = Field(default=500, gt=0, le=5_000)
    rag_max_chunks_per_action: int = Field(default=2_000, gt=0, le=20_000)
    rag_max_context_characters: int = Field(default=24_000, gt=0, le=200_000)
    rag_max_output_tokens: int = Field(default=1_200, gt=0, le=8_192)
    rag_max_agent_iterations: int = Field(default=4, gt=0, le=10)

    email_mode: Literal["development", "resend", "disabled"] = "development"
    resend_api_key: SecretStr = SecretStr("")
    email_from_address: str = "Novy <onboarding@resend.dev>"
    email_timeout_seconds: float = Field(default=10.0, gt=0, le=60)

    deployment_mode: Literal["disabled", "development", "live"] = "disabled"
    public_backend_url: str = ""
    runtime_extra_request_headers: str = ""
    vercel_token: SecretStr = SecretStr("")
    vercel_team_id: str = ""
    netlify_token: SecretStr = SecretStr("")
    deployment_provider_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    deployment_build_timeout_seconds: float = Field(default=180.0, gt=0, le=900)
    deployment_npm_executable: str = "npm"
    deployment_rate_limit: str = "5/minute"
    deployment_status_rate_limit: str = "60/minute"
    deployment_stale_timeout_seconds: float = Field(default=900.0, gt=0, le=86_400)
    deployment_max_concurrent_refreshes: int = Field(default=5, gt=0, le=50)
    profile_cache_ttl_seconds: float = Field(default=60.0, ge=0, le=3_600)
    session_cache_ttl_seconds: float = Field(default=60.0, ge=0, le=3_600)
    deployment_build_max_files: int = Field(default=1_000, gt=0, le=25_000)
    deployment_build_max_bytes: int = Field(default=25_165_824, gt=0)

    max_request_body_bytes: int = 1_048_576
    project_body_max_bytes: int = Field(default=5_242_880, gt=0)
    export_manifest_max_bytes: int = Field(default=5_242_880, gt=0)
    export_generation_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    export_archive_max_bytes: int = Field(default=10_485_760, gt=0)
    export_source_max_bytes: int = Field(default=25_165_824, gt=0)
    export_max_files: int = Field(default=100, gt=0, le=1_000)
    export_max_screens: int = Field(default=50, gt=0, le=500)
    export_max_routes: int = Field(default=50, gt=0, le=500)
    export_max_nodes: int = Field(default=5_000, gt=0, le=50_000)
    export_max_depth: int = Field(default=30, gt=0, le=200)
    export_max_graphs: int = Field(default=500, gt=0, le=5_000)
    export_max_logic_nodes: int = Field(default=1_000, gt=0, le=10_000)
    export_max_edges: int = Field(default=2_000, gt=0, le=20_000)
    runtime_preview_max_seed_records: int = Field(default=5_000, gt=0, le=50_000)
    request_id_header: str = "X-Request-ID"
    trust_proxy_headers: bool = False

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        value = value.strip()
        if value.startswith("postgres://"):
            return "postgresql+asyncpg://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            return "postgresql+asyncpg://" + value[len("postgresql://") :]
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for origin in value:
            origin = origin.strip().rstrip("/")
            if not origin:
                continue
            parsed = urlparse(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError(f"Invalid CORS origin: {origin!r}")
            if origin == "*":
                raise ValueError("Credentialed CORS requires exact origins, not '*'.")
            if origin not in normalized:
                normalized.append(origin)
        if not normalized:
            raise ValueError("At least one exact CORS origin is required.")
        return normalized

    @field_validator("runtime_credentialed_origins")
    @classmethod
    def validate_runtime_credentialed_origins(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for origin in value:
            origin = origin.strip().rstrip("/")
            if not origin:
                continue
            parsed = urlparse(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc or origin == "*":
                raise ValueError(f"Invalid credentialed runtime origin: {origin!r}")
            if origin not in normalized:
                normalized.append(origin)
        return normalized

    @field_validator("cookie_domain", mode="before")
    @classmethod
    def normalize_cookie_domain(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("api_prefix", "runtime_prefix")
    @classmethod
    def normalize_prefix(cls, value: str) -> str:
        value = "/" + value.strip("/")
        return value

    @field_validator("public_backend_url")
    @classmethod
    def validate_public_backend_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if not value:
            return value
        parsed = urlparse(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path not in {"", "/"}
        ):
            raise ValueError("The public backend URL must be an HTTP(S) origin without a path.")
        return value

    @field_validator("ollama_base_url", "opencode_base_url", "rag_ollama_base_url")
    @classmethod
    def validate_loopback_model_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        parsed = urlparse(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Local model-service URLs must be loopback HTTP origins.")
        return value

    @field_validator("ollama_model", "ollama_embedding_model")
    @classmethod
    def normalize_ollama_model(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Ollama model names must not be empty.")
        if value.endswith(":cloud") or value.endswith("-cloud"):
            raise ValueError("Cloud Ollama models are not allowed for the local assistant.")
        return value

    @field_validator("runtime_extra_request_headers")
    @classmethod
    def validate_runtime_extra_request_headers(cls, value: str) -> str:
        value = value.strip()
        if not value:
            return value
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("Extra runtime request headers must be a JSON object.") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Extra runtime request headers must be a JSON object.")
        for name, header_value in parsed.items():
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9-]+", name):
                raise ValueError("Extra runtime request header names must be simple header names.")
            if not isinstance(header_value, str):
                raise ValueError("Extra runtime request header values must be strings.")
        return value

    @model_validator(mode="after")
    def validate_security_settings(self) -> Settings:
        if self.session_cookie_samesite == "none" and not self.effective_cookie_secure:
            raise ValueError("SameSite=None cookies require secure cookies.")
        if self.runtime_session_cookie_samesite == "none" and not (
            self.effective_cookie_secure or self.runtime_cross_site_cookies
        ):
            raise ValueError("Runtime SameSite=None cookies require secure cookies.")
        if self.runtime_cross_site_cookies and (
            self.public_backend_url and not self.public_backend_url.startswith("https://")
        ):
            raise ValueError("Cross-site runtime cookies require an HTTPS public backend URL.")
        if self.environment == "production" and not self.effective_cookie_secure:
            raise ValueError("Production requires secure session cookies.")
        if self.environment == "production" and self.auth_mode != "supabase":
            raise ValueError("Production requires Supabase authentication mode.")
        if self.environment == "production" and not self.supabase_configured:
            raise ValueError("Production requires Supabase auth configuration.")
        if self.environment == "production" and self.email_mode == "development":
            raise ValueError("Production cannot use development email delivery.")
        if self.environment == "production" and self.vision_mode in {"development", "deepface"}:
            raise ValueError("Production cannot use experimental Computer Vision providers.")
        if self.vision_mode != "disabled" and len(self.runtime_auth_secret.get_secret_value()) < 32:
            raise ValueError(
                "Computer Vision requires a runtime auth secret of at least 32 characters."
            )
        if self.vision_mode == "deepface":
            encoded_key = self.vision_template_encryption_key.get_secret_value().strip()
            try:
                decoded_key = base64.b64decode(
                    encoded_key + "=" * (-len(encoded_key) % 4),
                    altchars=b"-_",
                    validate=True,
                )
            except ValueError as exc:
                raise ValueError(
                    "DeepFace vision requires a valid base64url template encryption key."
                ) from exc
            if len(decoded_key) != 32:
                raise ValueError("DeepFace vision requires a 32-byte template encryption key.")
            if not self.vision_model_home.strip():
                raise ValueError("DeepFace vision requires a local model home directory.")
            if self.vision_allow_model_downloads:
                raise ValueError("Vision model downloads are never allowed at application runtime.")
        if self.email_mode == "resend" and not self.resend_api_key.get_secret_value().strip():
            raise ValueError("Resend email delivery requires an API key.")
        if self.deployment_mode == "live" and not self.public_backend_url:
            raise ValueError("Live deployment mode requires the public backend URL.")
        if self.deployment_mode == "live" and not (
            self.vercel_configured or self.netlify_configured
        ):
            raise ValueError("Live deployment mode requires a Vercel or Netlify token.")
        if (
            self.assistant_high_fidelity_total_timeout_seconds
            < self.assistant_high_fidelity_stage_timeout_seconds
        ):
            raise ValueError(
                "The high-fidelity total timeout must cover at least one stage timeout."
            )
        if self.assistant_mode == "local" and not self.assistant_configured:
            raise ValueError(
                "Local assistant mode requires a configured default generation provider."
            )
        if (
            self.environment == "production"
            and self.assistant_design_pipeline_rollout == "production"
            and (self.assistant_mode != "local" or not self.assistant_configured)
        ):
            raise ValueError(
                "Production assistant rollout requires an explicitly configured assistant."
            )
        if self.rag_mode == "live" and not (
            self.rag_ollama_chat_model_list or self.rag_openrouter_chat_model_list
        ):
            raise ValueError("Live RAG mode requires at least one configured chat model.")
        if (
            self.rag_mode == "live"
            and self.rag_openrouter_chat_model_list
            and not (self.rag_openrouter_api_key.get_secret_value().strip())
        ):
            raise ValueError("Live RAG mode requires an OpenRouter API key for its chat models.")
        return self

    @property
    def effective_cookie_secure(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.environment == "production"

    @property
    def effective_runtime_credentialed_origins(self) -> list[str]:
        return self.runtime_credentialed_origins or self.cors_origins

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_api_key.get_secret_value().strip())

    @property
    def vercel_configured(self) -> bool:
        return bool(self.vercel_token.get_secret_value().strip())

    @property
    def netlify_configured(self) -> bool:
        return bool(self.netlify_token.get_secret_value().strip())

    @property
    def assistant_configured(self) -> bool:
        if self.assistant_provider not in self.assistant_enabled_provider_list:
            return False
        if self.assistant_provider == "opencode":
            return bool(
                self.opencode_provider_id.strip()
                and self.opencode_model.strip()
                and self.opencode_password.get_secret_value().strip()
            )
        if self.assistant_provider == "ollama":
            return bool(self.ollama_model.strip() and self.ollama_embedding_model.strip())
        return bool(
            self.openrouter_api_key.get_secret_value().strip() and self.openrouter_model.strip()
        )

    @property
    def assistant_design_pipeline_enabled(self) -> bool:
        """Environment-aware, reversible V2 rollout decision."""
        if not self.assistant_design_pipeline_v2:
            return False
        if self.assistant_design_pipeline_rollout == "disabled":
            return False
        if self.environment == "production":
            return self.assistant_design_pipeline_rollout == "production"
        return self.assistant_design_pipeline_rollout in {"development", "production"}

    @property
    def assistant_enabled_provider_list(self) -> list[str]:
        allowed = {"opencode", "ollama", "openrouter"}
        return [
            provider
            for provider in dict.fromkeys(
                item.strip().lower() for item in self.assistant_enabled_providers.split(",")
            )
            if provider in allowed
        ]

    @property
    def assistant_knowledge_path_list(self) -> list[str]:
        return [path.strip() for path in self.assistant_knowledge_paths.split(";") if path.strip()]

    @property
    def rag_ollama_chat_model_list(self) -> list[str]:
        return [item.strip() for item in self.rag_ollama_chat_models.split(",") if item.strip()]

    @property
    def rag_openrouter_chat_model_list(self) -> list[str]:
        return [item.strip() for item in self.rag_openrouter_chat_models.split(",") if item.strip()]

    @property
    def runtime_extra_headers(self) -> dict[str, str]:
        """Extra request headers generated applications send to the runtime API.

        Hosted development tunnels can require a bypass header. The header
        names are also allowed by the credential-free runtime CORS policy.
        """
        if not self.runtime_extra_request_headers.strip():
            return {}
        parsed = json.loads(self.runtime_extra_request_headers)
        return {str(name): str(value) for name, value in parsed.items()}

    @property
    def runtime_extra_cors_headers(self) -> list[str]:
        return list(self.runtime_extra_headers)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
