from __future__ import annotations

import base64

import pytest
from app.infrastructure.config import Settings
from pydantic import SecretStr, ValidationError


@pytest.mark.unit
def test_assistant_design_pipeline_rollout_is_environment_aware_and_reversible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    development = Settings(_env_file=None)
    assert development.assistant_design_pipeline_v2 is True
    assert development.assistant_design_pipeline_enabled is True
    assert development.assistant_design_pipeline_rollout == "development"

    monkeypatch.setenv("NOVY_ASSISTANT_DESIGN_PIPELINE_V2", "false")
    assert Settings(_env_file=None).assistant_design_pipeline_enabled is False

    monkeypatch.delenv("NOVY_ASSISTANT_DESIGN_PIPELINE_V2")
    production_disabled = Settings(
        _env_file=None,
        environment="production",
        auth_mode="supabase",
        cookie_secure=True,
        supabase_url="https://project.supabase.co",
        supabase_api_key=SecretStr("api-key"),
        email_mode="disabled",
    )
    assert production_disabled.assistant_design_pipeline_enabled is False

    production_enabled = Settings(
        _env_file=None,
        environment="production",
        auth_mode="supabase",
        cookie_secure=True,
        supabase_url="https://project.supabase.co",
        supabase_api_key=SecretStr("api-key"),
        email_mode="disabled",
        assistant_mode="local",
        assistant_design_pipeline_rollout="production",
        opencode_password=SecretStr("explicit-secret"),
    )
    assert production_enabled.assistant_design_pipeline_enabled is True

    rolled_back = production_enabled.model_copy(
        update={"assistant_design_pipeline_v2": False}
    )
    assert rolled_back.assistant_design_pipeline_enabled is False


@pytest.mark.unit
def test_assistant_design_stage_limits_are_bounded() -> None:
    settings = Settings(_env_file=None)
    assert settings.assistant_design_stage_timeout_seconds == 120
    assert settings.assistant_design_stage_max_repair_attempts == 1

    with pytest.raises(ValidationError):
        Settings(_env_file=None, assistant_design_stage_timeout_seconds=121)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, assistant_design_stage_max_repair_attempts=2)


def test_timeout_budgets_cover_slow_reasoning_models() -> None:
    settings = Settings(_env_file=None)
    assert settings.assistant_design_stage_timeout_seconds == 120
    assert settings.assistant_high_fidelity_stage_timeout_seconds == 120
    assert settings.assistant_generation_timeout_seconds == 300
    assert settings.assistant_high_fidelity_total_timeout_seconds == 300
    assert settings.assistant_timeout_seconds == 300

    with pytest.raises(ValidationError, match="total timeout"):
        Settings(
            _env_file=None,
            assistant_high_fidelity_total_timeout_seconds=60,
            assistant_high_fidelity_stage_timeout_seconds=120,
        )


def test_production_assistant_rollout_requires_explicit_provider_configuration() -> None:
    with pytest.raises(ValidationError, match="explicitly configured assistant"):
        Settings(
            _env_file=None,
            environment="production",
            auth_mode="supabase",
            cookie_secure=True,
            supabase_url="https://project.supabase.co",
            supabase_api_key=SecretStr("api-key"),
            email_mode="disabled",
            assistant_design_pipeline_rollout="production",
        )


@pytest.mark.unit
def test_production_rejects_dummy_auth_mode() -> None:
    with pytest.raises(ValidationError, match="Supabase authentication mode"):
        Settings(
            _env_file=None,
            environment="production",
            auth_mode="dummy",
            cookie_secure=True,
            supabase_url="https://project.supabase.co",
            supabase_api_key=SecretStr("api-key"),
        )


@pytest.mark.unit
def test_supabase_api_key_accepts_publishable_and_legacy_environment_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NOVY_SUPABASE_PUBLISHABLE_KEY", "publishable-key")
    settings = Settings(_env_file=None)
    assert settings.supabase_api_key.get_secret_value() == "publishable-key"

    monkeypatch.delenv("NOVY_SUPABASE_PUBLISHABLE_KEY")
    monkeypatch.setenv("NOVY_SUPABASE_ANON_KEY", "legacy-anon-key")
    settings = Settings(_env_file=None)
    assert settings.supabase_api_key.get_secret_value() == "legacy-anon-key"


@pytest.mark.unit
def test_resend_mode_requires_an_api_key() -> None:
    with pytest.raises(ValidationError, match="Resend email delivery requires an API key"):
        Settings(_env_file=None, environment="test", email_mode="resend")


@pytest.mark.unit
def test_production_rejects_development_email_delivery() -> None:
    with pytest.raises(ValidationError, match="development email delivery"):
        Settings(
            _env_file=None,
            environment="production",
            auth_mode="supabase",
            email_mode="development",
            cookie_secure=True,
            supabase_url="https://project.supabase.co",
            supabase_api_key=SecretStr("api-key"),
        )


@pytest.mark.unit
def test_deepface_vision_requires_runtime_secret_and_encryption_key() -> None:
    with pytest.raises(ValidationError, match="runtime auth secret"):
        Settings(_env_file=None, environment="test", vision_mode="deepface")

    with pytest.raises(ValidationError, match="32-byte template encryption key"):
        Settings(
            _env_file=None,
            environment="test",
            vision_mode="deepface",
            runtime_auth_secret=SecretStr("r" * 32),
            vision_template_encryption_key=SecretStr("invalid"),
        )


@pytest.mark.unit
def test_deepface_vision_accepts_explicit_experimental_configuration() -> None:
    encoded_key = base64.urlsafe_b64encode(b"k" * 32).rstrip(b"=").decode("ascii")
    settings = Settings(
        _env_file=None,
        environment="test",
        vision_mode="deepface",
        runtime_auth_secret=SecretStr("r" * 32),
        vision_template_encryption_key=SecretStr(encoded_key),
    )

    assert settings.vision_deepface_model == "SFace"
    assert settings.vision_deepface_detector == "opencv"
    assert settings.vision_allow_model_downloads is False


@pytest.mark.unit
def test_production_rejects_experimental_deepface_vision() -> None:
    encoded_key = base64.urlsafe_b64encode(b"k" * 32).rstrip(b"=").decode("ascii")
    with pytest.raises(ValidationError, match="experimental Computer Vision"):
        Settings(
            _env_file=None,
            environment="production",
            auth_mode="supabase",
            email_mode="disabled",
            cookie_secure=True,
            supabase_url="https://project.supabase.co",
            supabase_api_key=SecretStr("api-key"),
            vision_mode="deepface",
            runtime_auth_secret=SecretStr("r" * 32),
            vision_template_encryption_key=SecretStr(encoded_key),
        )


@pytest.mark.unit
def test_live_deployment_requires_public_backend_origin() -> None:
    with pytest.raises(ValidationError, match="public backend URL"):
        Settings(
            _env_file=None,
            environment="test",
            deployment_mode="live",
            vercel_token="token",
        )


@pytest.mark.unit
def test_extra_runtime_request_headers_must_be_a_json_object() -> None:
    with pytest.raises(ValidationError, match="JSON object"):
        Settings(_env_file=None, environment="test", runtime_extra_request_headers="not-json")
    with pytest.raises(ValidationError, match="JSON object"):
        Settings(_env_file=None, environment="test", runtime_extra_request_headers="[]")
    with pytest.raises(ValidationError, match="header names"):
        Settings(
            _env_file=None,
            environment="test",
            runtime_extra_request_headers='{"bad header":"value"}',
        )


@pytest.mark.unit
def test_extra_runtime_request_headers_are_exposed_for_cors() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        runtime_extra_request_headers='{"ngrok-browser-warning":"bypass"}',
    )

    assert settings.runtime_extra_headers == {"ngrok-browser-warning": "bypass"}
    assert settings.runtime_extra_cors_headers == ["ngrok-browser-warning"]


@pytest.mark.unit
def test_local_assistant_uses_loopback_ollama_models() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        assistant_mode="local",
        assistant_provider="ollama",
    )
    assert settings.assistant_configured is True
    assert settings.ollama_base_url == "http://127.0.0.1:11434"
    assert settings.ollama_model == "qwen3:4b-instruct"


@pytest.mark.unit
@pytest.mark.parametrize(
    "base_url",
    ["https://127.0.0.1:11434", "http://192.168.1.2:11434", "http://ollama:11434"],
)
def test_local_assistant_rejects_non_loopback_ollama_urls(base_url: str) -> None:
    with pytest.raises(ValidationError, match="loopback HTTP origin"):
        Settings(_env_file=None, environment="test", ollama_base_url=base_url)


@pytest.mark.unit
def test_local_assistant_rejects_cloud_models() -> None:
    with pytest.raises(ValidationError, match="Cloud Ollama models"):
        Settings(_env_file=None, environment="test", ollama_model="qwen3:4b-cloud")
