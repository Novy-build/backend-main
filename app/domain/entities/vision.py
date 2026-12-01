"""Generated-application identity and biometric entities.

Raw camera media is intentionally absent from every persisted entity.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class RuntimeUser:
    id: str
    project_id: str
    email: str
    status: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RuntimeSession:
    id: str
    project_id: str
    user_id: str
    token_hash: str
    expires_at: datetime
    created_at: datetime


@dataclass(frozen=True, slots=True)
class VisionChallenge:
    id: str
    app_version_id: str
    project_id: str
    action_id: str
    operation: str
    user_id: str | None
    expires_at: datetime
    consumed_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class BiometricCredential:
    id: str
    project_id: str
    user_id: str
    provider: str
    provider_reference: str
    status: str
    created_at: datetime
    revoked_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class BiometricConsent:
    id: str
    project_id: str
    user_id: str
    policy_version: str
    granted_at: datetime
