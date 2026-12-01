"""Protected generated-application identity and Computer Vision use cases."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from email_validator import EmailNotValidError, validate_email

from app.application.contracts.generated_app import (
    ActionNode,
    CvEnrollPayload,
    CvLivenessPayload,
    CvVerifyPayload,
    GeneratedAppManifest,
)
from app.application.ports.email_delivery import EmailDelivery, EmailMessage
from app.application.ports.id_generator import IdGenerator
from app.application.ports.vision_provider import VisionMedia, VisionProvider
from app.domain.entities.app_version import AppVersion
from app.domain.entities.vision import (
    BiometricConsent,
    BiometricCredential,
    RuntimeSession,
    RuntimeUser,
    VisionChallenge,
)
from app.domain.errors import (
    InvalidRuntimeCodeError,
    InvalidRuntimeInputError,
    RuntimeActionNotFoundError,
    RuntimeAppNotFoundError,
    RuntimeAuthRequiredError,
    VisionChallengeError,
    VisionConsentRequiredError,
)
from app.domain.repositories.app_version_repository import AppVersionRepository
from app.domain.repositories.project_repository import ProjectRepository
from app.domain.repositories.vision_repository import VisionRepository

_CV_PAYLOADS = (CvLivenessPayload, CvEnrollPayload, CvVerifyPayload)
_ANONYMOUS_EMAIL_SUFFIX = "@device.novy.invalid"
_ALLOWED_MEDIA_TYPES = frozenset(
    {"image/jpeg", "image/png", "image/webp", "video/webm", "video/mp4"}
)


@dataclass(frozen=True, slots=True)
class RuntimeSessionGrant:
    token: str
    session: RuntimeSession
    user: RuntimeUser


@dataclass(frozen=True, slots=True)
class BiometricDeviceGrant:
    token: str
    user: RuntimeUser


@dataclass(frozen=True, slots=True)
class VisionExecutionResult:
    output: dict[str, Any]
    session_grant: RuntimeSessionGrant | None = None
    device_grant: BiometricDeviceGrant | None = None


class RuntimeVisionService:
    def __init__(
        self,
        *,
        versions: AppVersionRepository,
        projects: ProjectRepository,
        repository: VisionRepository,
        provider: VisionProvider,
        email: EmailDelivery,
        ids: IdGenerator,
        secret: str,
        login_code_ttl_seconds: int,
        session_max_age_seconds: int,
        device_binding_max_age_seconds: int,
        challenge_ttl_seconds: int,
        max_media_bytes: int,
        verification_threshold: float,
        consent_policy_version: str,
    ) -> None:
        self._versions = versions
        self._projects = projects
        self._repository = repository
        self._provider = provider
        self._email = email
        self._ids = ids
        self._secret = secret.encode()
        self._login_code_ttl = login_code_ttl_seconds
        self._session_max_age = session_max_age_seconds
        self._device_binding_max_age = device_binding_max_age_seconds
        self._challenge_ttl = challenge_ttl_seconds
        self._max_media_bytes = max_media_bytes
        self._threshold = verification_threshold
        self._consent_policy_version = consent_policy_version

    async def request_code(self, app_id: str, email: str) -> None:
        version, _ = await self._load(app_id)
        normalized = _email(email)
        now = datetime.now(UTC)
        user = await self._repository.get_or_create_user(
            RuntimeUser(
                id=self._ids.new_id("runtime_user"),
                project_id=version.project_id,
                email=normalized,
                status="active",
                created_at=now,
            )
        )
        code = f"{secrets.randbelow(1_000_000):06d}"
        await self._repository.create_login_code(
            code_id=self._ids.new_id("runtime_code"),
            user_id=user.id,
            code_hash=self._hash(f"code:{user.id}:{code}"),
            expires_at=now + timedelta(seconds=self._login_code_ttl),
            created_at=now,
        )
        await self._email.send(
            EmailMessage(
                to=normalized,
                subject="Your Novy app sign-in code",
                body=f"Your sign-in code is {code}. It expires shortly and can be used once.",
                idempotency_key=f"runtime-code:{app_id}:{user.id}:{int(now.timestamp())}",
            )
        )

    async def verify_code(self, app_id: str, email: str, code: str) -> RuntimeSessionGrant:
        version, _ = await self._load(app_id)
        normalized = _email(email)
        user = await self._repository.get_user_by_email(version.project_id, normalized)
        if user is None or not await self._repository.consume_login_code(
            user_id=user.id,
            code_hash=self._hash(f"code:{user.id}:{code}"),
            now=datetime.now(UTC),
        ):
            raise InvalidRuntimeCodeError()
        return await self._issue_session(user)

    async def current_user(self, app_id: str, token: str | None) -> RuntimeUser | None:
        if not token:
            return None
        version, _ = await self._load(app_id)
        session = await self._repository.get_session(
            self._hash(f"session:{token}"), datetime.now(UTC)
        )
        if session is None or session.project_id != version.project_id:
            return None
        return await self._repository.get_user(version.project_id, session.user_id)

    async def current_device_user(self, app_id: str, token: str | None) -> RuntimeUser | None:
        if not token:
            return None
        version, _ = await self._load(app_id)
        credential_id = self._read_device_binding(version.project_id, token)
        if credential_id is None:
            return None
        credential = await self._repository.get_credential_by_id(version.project_id, credential_id)
        if credential is None:
            return None
        return await self._repository.get_user(version.project_id, credential.user_id)

    async def logout(self, token: str | None) -> None:
        if token:
            await self._repository.revoke_session(self._hash(f"session:{token}"), datetime.now(UTC))

    async def revoke_credential(self, app_id: str, user: RuntimeUser) -> None:
        version, _ = await self._load(app_id)
        if user.project_id != version.project_id:
            raise RuntimeAuthRequiredError()
        credential = await self._repository.get_credential(version.project_id, user.id)
        if credential is None:
            return
        await self._provider.delete_credential(credential.provider_reference)
        await self._repository.revoke_credential(
            version.project_id,
            user.id,
            datetime.now(UTC),
        )

    async def create_challenge(
        self,
        app_id: str,
        action_id: str,
        user: RuntimeUser | None,
        inputs: dict[str, Any] | None = None,
    ) -> VisionChallenge:
        version, manifest = await self._load(app_id)
        action = _find_cv_action(manifest, action_id)
        challenge_user = user
        now = datetime.now(UTC)
        challenge = VisionChallenge(
            id=self._ids.new_id("vision_challenge"),
            app_version_id=version.id,
            project_id=version.project_id,
            action_id=action.id,
            operation=action.payload.type,
            user_id=challenge_user.id if challenge_user else None,
            expires_at=now + timedelta(seconds=self._challenge_ttl),
            consumed_at=None,
            created_at=now,
        )
        return await self._repository.create_challenge(challenge)

    async def execute(
        self,
        app_id: str,
        action_id: str,
        *,
        challenge_id: str,
        inputs: dict[str, Any],
        media: bytes,
        content_type: str,
        user: RuntimeUser | None,
    ) -> VisionExecutionResult:
        version, manifest = await self._load(app_id)
        action = _find_cv_action(manifest, action_id)
        self._validate_inputs(action, inputs)
        self._validate_media(media, content_type)
        now = datetime.now(UTC)
        challenge = await self._repository.consume_challenge(
            challenge_id=challenge_id,
            app_version_id=version.id,
            action_id=action.id,
            now=now,
        )
        if challenge is None:
            raise VisionChallengeError()
        if isinstance(action.payload, CvEnrollPayload) and challenge.user_id != (
            user.id if user else None
        ):
            raise VisionChallengeError()
        vision_media = VisionMedia(content=media, content_type=content_type)
        if isinstance(action.payload, CvLivenessPayload):
            result = await self._provider.check_liveness(vision_media)
            return VisionExecutionResult(
                {"isLive": result.is_live, "confidence": result.confidence, "reason": result.reason}
            )
        if isinstance(action.payload, CvEnrollPayload):
            if "consent" not in (action.inputMappings or {}) or not _truthy(inputs.get("consent")):
                raise VisionConsentRequiredError()
            liveness = await self._provider.check_liveness(vision_media)
            if not liveness.is_live:
                return VisionExecutionResult(
                    {
                        "enrolled": False,
                        "reason": "liveness_failed",
                        "confidence": liveness.confidence,
                    }
                )
            enrollment_user = user or await self._create_anonymous_user(version.project_id, now)
            enrolled = await self._provider.enroll(
                subject_id=enrollment_user.id, media=vision_media
            )
            enrolled_credential = await self._repository.save_credential(
                BiometricCredential(
                    id=self._ids.new_id("biometric_credential"),
                    project_id=version.project_id,
                    user_id=enrollment_user.id,
                    provider=self._provider.name,
                    provider_reference=enrolled.provider_reference,
                    status="active",
                    created_at=now,
                )
            )
            await self._repository.record_consent(
                BiometricConsent(
                    id=self._ids.new_id("biometric_consent"),
                    project_id=version.project_id,
                    user_id=enrollment_user.id,
                    policy_version=self._consent_policy_version,
                    granted_at=now,
                )
            )
            device_grant = BiometricDeviceGrant(
                token=self._device_binding_token(version.project_id, enrolled_credential.id, now),
                user=enrollment_user,
            )
            return VisionExecutionResult(
                {
                    "enrolled": True,
                    "credentialId": enrolled_credential.id,
                    "enrolledAt": enrolled_credential.created_at.isoformat(),
                    "qualityScore": enrolled.quality_score,
                },
                device_grant=device_grant,
            )
        if not isinstance(action.payload, CvVerifyPayload):
            raise RuntimeActionNotFoundError()
        subject = user
        if challenge.user_id and (subject is None or challenge.user_id != subject.id):
            raise VisionChallengeError()
        if subject is None:
            return VisionExecutionResult(
                {"verified": False, "confidence": 0.0, "reason": "not_verified"}
            )
        verify_credential = await self._repository.get_credential(version.project_id, subject.id)
        if verify_credential is None:
            return VisionExecutionResult(
                {"verified": False, "confidence": 0.0, "reason": "not_verified"}
            )
        liveness = await self._provider.check_liveness(vision_media)
        if not liveness.is_live:
            return VisionExecutionResult(
                {"verified": False, "confidence": liveness.confidence, "reason": "not_verified"}
            )
        verified = await self._provider.verify(
            provider_reference=verify_credential.provider_reference,
            media=vision_media,
            threshold=self._threshold,
        )
        if not verified.verified:
            return VisionExecutionResult(
                {"verified": False, "confidence": verified.confidence, "reason": "not_verified"}
            )
        grant = await self._issue_session(subject)
        return VisionExecutionResult(
            {
                "verified": True,
                "confidence": verified.confidence,
                "credentialId": verify_credential.id,
                "reason": verified.reason,
            },
            session_grant=grant,
        )

    async def _issue_session(self, user: RuntimeUser) -> RuntimeSessionGrant:
        now = datetime.now(UTC)
        token = secrets.token_urlsafe(48)
        session = await self._repository.create_session(
            RuntimeSession(
                id=self._ids.new_id("runtime_session"),
                project_id=user.project_id,
                user_id=user.id,
                token_hash=self._hash(f"session:{token}"),
                expires_at=now + timedelta(seconds=self._session_max_age),
                created_at=now,
            )
        )
        return RuntimeSessionGrant(token=token, session=session, user=user)

    async def _create_anonymous_user(self, project_id: str, now: datetime) -> RuntimeUser:
        user_id = self._ids.new_id("runtime_user")
        return await self._repository.get_or_create_user(
            RuntimeUser(
                id=user_id,
                project_id=project_id,
                email=f"{user_id}{_ANONYMOUS_EMAIL_SUFFIX}",
                status="active",
                created_at=now,
            )
        )

    def _device_binding_token(self, project_id: str, credential_id: str, now: datetime) -> str:
        payload = json.dumps(
            {
                "projectId": project_id,
                "credentialId": credential_id,
                "expiresAt": int(
                    (now + timedelta(seconds=self._device_binding_max_age)).timestamp()
                ),
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
        return f"{encoded}.{self._hash(f'device:{encoded}')}"

    def _read_device_binding(self, project_id: str, token: str) -> str | None:
        try:
            encoded, signature = token.split(".", maxsplit=1)
            expected = self._hash(f"device:{encoded}")
            if not hmac.compare_digest(signature, expected):
                return None
            padded = encoded + "=" * (-len(encoded) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded).decode())
            if not isinstance(payload, dict):
                return None
            if payload.get("projectId") != project_id:
                return None
            expires_at = payload.get("expiresAt")
            credential_id = payload.get("credentialId")
            if (
                not isinstance(expires_at, int)
                or expires_at <= int(datetime.now(UTC).timestamp())
                or not isinstance(credential_id, str)
                or not credential_id
            ):
                return None
            return credential_id
        except (ValueError, TypeError, json.JSONDecodeError):
            return None

    async def _load(self, app_id: str) -> tuple[AppVersion, GeneratedAppManifest]:
        version = await self._versions.get(app_id)
        if (
            version is None
            or await self._projects.get(version.project_id, version.owner_id) is None
        ):
            raise RuntimeAppNotFoundError()
        return version, GeneratedAppManifest.model_validate(version.manifest)

    def _hash(self, value: str) -> str:
        return hmac.new(self._secret, value.encode(), hashlib.sha256).hexdigest()

    def _validate_media(self, media: bytes, content_type: str) -> None:
        if content_type not in _ALLOWED_MEDIA_TYPES:
            raise InvalidRuntimeInputError("Use an approved image or video media type.")
        if not media or len(media) > self._max_media_bytes:
            raise InvalidRuntimeInputError("Camera media is empty or exceeds the configured limit.")

    @staticmethod
    def _validate_inputs(action: ActionNode, inputs: dict[str, Any]) -> None:
        declared = set(action.inputMappings or {})
        unknown = sorted(set(inputs) - declared)
        if unknown:
            raise InvalidRuntimeInputError(
                details={
                    "issues": [
                        {
                            "path": f"inputs.{key}",
                            "message": "Input is not declared by this action.",
                        }
                        for key in unknown
                    ]
                }
            )


def _find_cv_action(manifest: GeneratedAppManifest, action_id: str) -> ActionNode:
    for screen in manifest.project.screens:
        for graph in screen.logicGraphs:
            for node in graph.nodes:
                if (
                    isinstance(node, ActionNode)
                    and node.id == action_id
                    and isinstance(node.payload, _CV_PAYLOADS)
                ):
                    return node
    raise RuntimeActionNotFoundError()


def _email(value: str) -> str:
    try:
        return validate_email(value, check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        raise InvalidRuntimeInputError("Enter a valid email address.") from exc


def _truthy(value: Any) -> bool:
    return value is True or (isinstance(value, str) and value.lower() in {"true", "1", "yes"})


def is_anonymous_runtime_user(user: RuntimeUser) -> bool:
    return user.email.endswith(_ANONYMOUS_EMAIL_SUFFIX)
