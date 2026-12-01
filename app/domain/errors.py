"""Domain and application errors with stable machine-readable codes.

The presentation layer maps these errors to HTTP responses. Domain code must not
import FastAPI or HTTP status constants.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for expected, safe-to-expose application failures."""

    code: str = "application_error"
    default_message: str = "The request could not be completed."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Any | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details = details
        super().__init__(self.message)


class ValidationError(AppError):
    code = "validation_error"
    default_message = "The request payload is invalid."


class InvalidCredentialsError(AppError):
    code = "invalid_credentials"
    default_message = "Invalid email or password."


class EmailAlreadyRegisteredError(AppError):
    code = "email_already_registered"
    default_message = "An account with this email already exists."


class EmailNotConfirmedError(AppError):
    code = "email_not_confirmed"
    default_message = "Confirm your email address before signing in."


class SessionRequiredError(AppError):
    code = "session_required"
    default_message = "Authentication is required."


class InvalidSessionError(AppError):
    code = "invalid_session"
    default_message = "Your session has expired. Sign in again."


class InvalidAccessTokenError(AppError):
    code = "invalid_session"
    default_message = "Your session has expired. Sign in again."


class InvalidRefreshTokenError(AppError):
    code = "invalid_session"
    default_message = "Your session has expired. Sign in again."


class AuthNotConfiguredError(AppError):
    code = "auth_not_configured"
    default_message = "Authentication is not configured on this server."


class AuthProviderUnavailableError(AppError):
    code = "auth_provider_unavailable"
    default_message = "Authentication is temporarily unavailable. Try again later."


class AuthProviderRateLimitedError(AppError):
    code = "auth_provider_rate_limited"
    default_message = "Too many authentication attempts. Try again later."


class NotFoundError(AppError):
    code = "not_found"
    default_message = "The requested resource was not found."


class ForbiddenError(AppError):
    code = "forbidden"
    default_message = "You do not have access to this resource."


class ConflictError(AppError):
    code = "conflict"
    default_message = "The resource changed since it was loaded."


class ProjectNotFoundError(NotFoundError):
    code = "project_not_found"
    default_message = "The project was not found."


class ProjectAlreadyExistsError(ConflictError):
    code = "project_already_exists"
    default_message = "A project with this identifier already exists."


class StaleProjectRevisionError(ConflictError):
    code = "stale_revision"
    default_message = "The project was updated elsewhere. Reload it and try again."


class PreconditionRequiredError(AppError):
    code = "precondition_required"
    default_message = "The request must include the project revision."


class InvalidProjectError(ValidationError):
    code = "invalid_project"
    default_message = "The project document is invalid."


class UnsupportedProjectSchemaError(ValidationError):
    code = "unsupported_schema_version"
    default_message = "This project schema version is not supported."


class AppDataNotFoundError(NotFoundError):
    code = "app_data_not_found"
    default_message = "The requested project data was not found."


class InvalidAppDataError(ValidationError):
    code = "invalid_app_data"
    default_message = "The project data is invalid."


class RateLimitedError(AppError):
    code = "rate_limited"
    default_message = "Too many requests. Try again later."

    def __init__(self, *, retry_after_seconds: int) -> None:
        super().__init__(details={"retryAfterSeconds": retry_after_seconds})
        self.retry_after_seconds = retry_after_seconds


class RequestTooLargeError(AppError):
    code = "request_too_large"
    default_message = "The request payload is too large."


class UnsupportedMediaTypeError(AppError):
    code = "unsupported_media_type"
    default_message = "The request content type is not supported."


class InvalidManifestError(AppError):
    code = "invalid_manifest"
    default_message = "The project manifest is not valid for export."


class GenerationTimeoutError(AppError):
    code = "generation_timeout"
    default_message = "React project generation timed out. Try again."


class GenerationFailedError(AppError):
    code = "generation_failed"
    default_message = "The React project could not be generated."


class AssistantNotConfiguredError(AppError):
    code = "assistant_not_configured"
    default_message = "The AI assistant is not configured."


class AssistantProviderUnavailableError(AppError):
    code = "assistant_provider_unavailable"
    default_message = "The AI assistant provider is temporarily unavailable."


class AssistantProviderTimeoutError(AppError):
    code = "assistant_provider_timeout"
    default_message = "The selected AI assistant model took too long to finish."


class AssistantProviderQuotaExceededError(AppError):
    code = "assistant_provider_quota_exceeded"
    default_message = "The selected assistant model has reached its usage quota."


class AssistantOperationCancelledError(AppError):
    code = "assistant_operation_cancelled"
    default_message = "The assistant request was cancelled."


class AssistantStageBudgetExceededError(AppError):
    code = "assistant_stage_budget_exceeded"
    default_message = "The assistant reached its configured stage or call limit."


class AssistantVisualReviewFailedError(AppError):
    code = "assistant_visual_review_failed"
    default_message = (
        "The visual review could not be completed. The draft was not changed."
    )


class InvalidAssistantResponseError(AppError):
    code = "invalid_assistant_response"
    default_message = "The AI assistant returned an invalid app proposal."


class AssistantFeasibilityBlockedError(ValidationError):
    code = "assistant_feasibility_blocked"
    default_message = "The requested design has blocking gaps in the active Novy capabilities."


class InvalidAssistantProposalError(ValidationError):
    code = "invalid_assistant_proposal"
    default_message = "The assistant proposal is invalid or has been changed."


class AssistantAcceptanceFailedError(AppError):
    code = "assistant_acceptance_failed"
    default_message = "The assistant proposal could not be applied. Your project was not changed."


class AssistantKnowledgeUnavailableError(AppError):
    code = "assistant_knowledge_unavailable"
    default_message = "The assistant documentation index is not available."


class RuntimeAppNotFoundError(NotFoundError):
    code = "runtime_app_not_found"
    default_message = "The generated application was not found."


class RuntimeActionNotFoundError(NotFoundError):
    code = "runtime_action_not_found"
    default_message = "The runtime action was not found."


class RuntimeCollectionNotFoundError(NotFoundError):
    code = "runtime_collection_not_found"
    default_message = "The runtime collection was not found."


class InvalidRuntimeInputError(ValidationError):
    code = "invalid_runtime_input"
    default_message = "The runtime action input is invalid."


class UnsupportedCapabilityError(ValidationError):
    code = "unsupported_capability"
    default_message = "This generated-application capability is not supported."


class RagNotConfiguredError(AppError):
    code = "rag_not_configured"
    default_message = "Generated-application RAG is not configured."


class RagProfileNotFoundError(ValidationError):
    code = "rag_profile_not_found"
    default_message = "The selected RAG connection profile is unavailable."


class RagModelNotAllowedError(ValidationError):
    code = "rag_model_not_allowed"
    default_message = "The selected model is not allowed by this RAG profile."


class RagSourceNotFoundError(NotFoundError):
    code = "rag_source_not_found"
    default_message = "The RAG document source was not found."


class RagSourceFetchBlockedError(ValidationError):
    code = "rag_source_fetch_blocked"
    default_message = "The remote document source is not allowed."


class RagSourceTooLargeError(ValidationError):
    code = "rag_source_too_large"
    default_message = "The RAG document source is too large."


class RagSourceUnsupportedError(ValidationError):
    code = "rag_source_unsupported"
    default_message = "The RAG document source format is not supported."


class RagEmbeddingInvalidError(AppError):
    code = "rag_embedding_invalid"
    default_message = "The embedding provider returned an invalid result."


class RagProviderUnavailableError(AppError):
    code = "rag_provider_unavailable"
    default_message = "The selected RAG provider is temporarily unavailable."


class RagProviderResponseInvalidError(AppError):
    code = "rag_provider_response_invalid"
    default_message = "The selected RAG provider returned an invalid response."


class RuntimePreviewDataTooLargeError(ValidationError):
    code = "runtime_preview_data_too_large"
    default_message = (
        "The project has too many records to copy into the preview sandbox. "
        "Reduce the record count or reset preview data before running the app."
    )


class RuntimeAuthRequiredError(AppError):
    code = "runtime_auth_required"
    default_message = "Generated-application authentication is required for this action."


class RagMemoryAuthRequiredError(RuntimeAuthRequiredError):
    code = "rag_memory_auth_required"
    default_message = "Sign in to use user-scoped conversation memory."


class InvalidRuntimeCodeError(AppError):
    code = "invalid_runtime_code"
    default_message = "The sign-in code is invalid or has expired."


class VisionChallengeError(ValidationError):
    code = "vision_challenge_invalid"
    default_message = "The camera challenge is invalid, expired, or has already been used."


class VisionConsentRequiredError(ValidationError):
    code = "vision_consent_required"
    default_message = "Explicit biometric consent is required before enrollment."


class VisionProviderUnavailableError(AppError):
    code = "vision_provider_unavailable"
    default_message = "Biometric processing is temporarily unavailable."


class EmailDeliveryUnavailableError(AppError):
    code = "email_delivery_unavailable"
    default_message = "Email delivery is temporarily unavailable."


class DeploymentNotFoundError(NotFoundError):
    code = "deployment_not_found"
    default_message = "The deployment was not found."


class DeploymentNotConfiguredError(AppError):
    code = "deployment_not_configured"
    default_message = "The selected deployment provider is not configured."


class DeploymentProviderUnavailableError(AppError):
    code = "deployment_provider_unavailable"
    default_message = "The deployment provider is temporarily unavailable."


class DeploymentBuildFailedError(AppError):
    code = "deployment_build_failed"
    default_message = "The generated application could not be built for deployment."


class DeploymentTimeoutError(AppError):
    code = "deployment_timeout"
    default_message = "The deployment operation timed out."


class ProjectChangedError(ConflictError):
    code = "project_changed"
    default_message = "Save the latest project changes before publishing."
