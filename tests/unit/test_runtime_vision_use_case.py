from __future__ import annotations

import re
from datetime import UTC, datetime
from uuid import UUID

import pytest
from app.application.ports.email_delivery import EmailDeliveryResult, EmailMessage
from app.application.use_cases.runtime_vision import RuntimeVisionService
from app.domain.entities.app_version import AppVersion
from app.domain.entities.project import Project
from app.infrastructure.ids import UuidIdGenerator
from app.infrastructure.persistence.in_memory_app_versions import InMemoryAppVersionRepository
from app.infrastructure.persistence.in_memory_projects import (
    InMemoryProjectRepository,
    InMemoryProjectStore,
)
from app.infrastructure.persistence.in_memory_vision import InMemoryVisionRepository
from app.infrastructure.vision.development import DevelopmentVisionProvider

from tests.manifest_fixtures import vision_manifest

OWNER_ID = UUID("00000000-0000-0000-0000-000000000041")


class CapturingEmailDelivery:
    def __init__(self) -> None:
        self.message: EmailMessage | None = None

    async def send(self, message: EmailMessage) -> EmailDeliveryResult:
        self.message = message
        return EmailDeliveryResult(delivery_id="email_test")


async def _service() -> tuple[RuntimeVisionService, CapturingEmailDelivery]:
    payload = vision_manifest()
    now = datetime.now(UTC)
    store = InMemoryProjectStore()
    projects = InMemoryProjectRepository(store)
    await projects.create(
        Project(
            id="project_vision",
            owner_id=OWNER_ID,
            name="Runtime Vision",
            schema_version=13,
            document=payload["project"],
            revision=1,
            created_at=now,
            updated_at=now,
        )
    )
    versions = InMemoryAppVersionRepository()
    await versions.create(
        AppVersion(
            id="app_vision",
            owner_id=OWNER_ID,
            project_id="project_vision",
            manifest=payload,
            created_at=now,
        )
    )
    email = CapturingEmailDelivery()
    return (
        RuntimeVisionService(
            versions=versions,
            projects=projects,
            repository=InMemoryVisionRepository(),
            provider=DevelopmentVisionProvider(),
            email=email,
            ids=UuidIdGenerator(),
            secret="test-runtime-secret-with-at-least-thirty-two-characters",
            login_code_ttl_seconds=600,
            session_max_age_seconds=3600,
            device_binding_max_age_seconds=60 * 60 * 24 * 180,
            challenge_ttl_seconds=120,
            max_media_bytes=1024,
            verification_threshold=0.9,
            consent_policy_version="test-v1",
        ),
        email,
    )


@pytest.mark.unit
async def test_anonymous_device_enrollment_and_face_unlock_issue_session() -> None:
    service, email = await _service()
    enroll_challenge = await service.create_challenge("app_vision", "action_enroll", None)
    enrolled = await service.execute(
        "app_vision",
        "action_enroll",
        challenge_id=enroll_challenge.id,
        inputs={"mediaReference": "media:camera_face", "consent": True},
        media=b"same-face-capture",
        content_type="image/jpeg",
        user=None,
    )
    assert email.message is None
    assert str(enrolled.output["credentialId"]).startswith("biometric_credential_")
    assert enrolled.output["qualityScore"] == 0.95
    assert enrolled.device_grant is not None
    assert enrolled.device_grant.user.email.endswith("@device.novy.invalid")

    device_user = await service.current_device_user("app_vision", enrolled.device_grant.token)
    assert device_user is not None
    assert (
        await service.current_device_user("app_vision", f"{enrolled.device_grant.token}tampered")
        is None
    )

    email_only_challenge = await service.create_challenge(
        "app_vision",
        "action_verify",
        None,
        {"userId": enrolled.device_grant.user.email},
    )
    assert email_only_challenge.user_id is None
    email_only_verification = await service.execute(
        "app_vision",
        "action_verify",
        challenge_id=email_only_challenge.id,
        inputs={"mediaReference": "media:camera_face"},
        media=b"same-face-capture",
        content_type="image/jpeg",
        user=None,
    )
    assert email_only_verification.output["verified"] is False

    verify_challenge = await service.create_challenge("app_vision", "action_verify", device_user)
    verified = await service.execute(
        "app_vision",
        "action_verify",
        challenge_id=verify_challenge.id,
        inputs={"mediaReference": "media:camera_face"},
        media=b"same-face-capture",
        content_type="image/jpeg",
        user=device_user,
    )
    assert verified.output["verified"] is True
    assert verified.session_grant is not None
    assert verified.session_grant.user.id == device_user.id


@pytest.mark.unit
async def test_passwordless_runtime_identity_remains_available() -> None:
    service, email = await _service()
    await service.request_code("app_vision", "person@example.com")
    assert email.message is not None
    code_match = re.search(r"\b(\d{6})\b", email.message.body)
    assert code_match is not None

    grant = await service.verify_code("app_vision", "person@example.com", code_match.group(1))

    assert grant.user.email == "person@example.com"
