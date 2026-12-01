"""SQLAlchemy persistence for runtime identity and biometric metadata."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.vision import (
    BiometricConsent,
    BiometricCredential,
    RuntimeSession,
    RuntimeUser,
    VisionChallenge,
)
from app.infrastructure.persistence.models import (
    BiometricConsentModel,
    BiometricCredentialModel,
    RuntimeLoginCodeModel,
    RuntimeSessionModel,
    RuntimeUserModel,
    VisionChallengeModel,
)


class SqlAlchemyVisionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create_user(self, user: RuntimeUser) -> RuntimeUser:
        existing = await self.get_user_by_email(user.project_id, user.email)
        if existing is not None:
            return existing
        model = RuntimeUserModel(
            id=user.id,
            project_id=user.project_id,
            email=user.email,
            status=user.status,
            created_at=user.created_at,
        )
        self._session.add(model)
        await self._session.commit()
        return _user(model)

    async def get_user_by_email(self, project_id: str, email: str) -> RuntimeUser | None:
        model = (
            await self._session.execute(
                select(RuntimeUserModel).where(
                    RuntimeUserModel.project_id == project_id,
                    RuntimeUserModel.email == email,
                )
            )
        ).scalar_one_or_none()
        return _user(model) if model else None

    async def get_user(self, project_id: str, user_id: str) -> RuntimeUser | None:
        model = (
            await self._session.execute(
                select(RuntimeUserModel).where(
                    RuntimeUserModel.project_id == project_id,
                    RuntimeUserModel.id == user_id,
                )
            )
        ).scalar_one_or_none()
        return _user(model) if model else None

    async def create_login_code(
        self,
        *,
        code_id: str,
        user_id: str,
        code_hash: str,
        expires_at: datetime,
        created_at: datetime,
    ) -> None:
        self._session.add(
            RuntimeLoginCodeModel(
                id=code_id,
                user_id=user_id,
                code_hash=code_hash,
                expires_at=expires_at,
                created_at=created_at,
            )
        )
        await self._session.commit()

    async def consume_login_code(
        self,
        *,
        user_id: str,
        code_hash: str,
        now: datetime,
    ) -> bool:
        result = await self._session.execute(
            update(RuntimeLoginCodeModel)
            .where(
                RuntimeLoginCodeModel.user_id == user_id,
                RuntimeLoginCodeModel.code_hash == code_hash,
                RuntimeLoginCodeModel.expires_at > now,
                RuntimeLoginCodeModel.consumed_at.is_(None),
            )
            .values(consumed_at=now)
            .returning(RuntimeLoginCodeModel.id)
        )
        consumed_id = result.scalar_one_or_none()
        await self._session.commit()
        return consumed_id is not None

    async def create_session(self, session: RuntimeSession) -> RuntimeSession:
        model = RuntimeSessionModel(
            id=session.id,
            project_id=session.project_id,
            user_id=session.user_id,
            token_hash=session.token_hash,
            expires_at=session.expires_at,
            created_at=session.created_at,
        )
        self._session.add(model)
        await self._session.commit()
        return _session(model)

    async def get_session(self, token_hash: str, now: datetime) -> RuntimeSession | None:
        model = (
            await self._session.execute(
                select(RuntimeSessionModel).where(
                    RuntimeSessionModel.token_hash == token_hash,
                    RuntimeSessionModel.expires_at > now,
                    RuntimeSessionModel.revoked_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        return _session(model) if model else None

    async def revoke_session(self, token_hash: str, now: datetime) -> None:
        await self._session.execute(
            update(RuntimeSessionModel)
            .where(RuntimeSessionModel.token_hash == token_hash)
            .values(revoked_at=now)
        )
        await self._session.commit()

    async def create_challenge(self, challenge: VisionChallenge) -> VisionChallenge:
        model = VisionChallengeModel(
            id=challenge.id,
            app_version_id=challenge.app_version_id,
            project_id=challenge.project_id,
            action_id=challenge.action_id,
            operation=challenge.operation,
            user_id=challenge.user_id,
            expires_at=challenge.expires_at,
            consumed_at=challenge.consumed_at,
            created_at=challenge.created_at,
        )
        self._session.add(model)
        await self._session.commit()
        return _challenge(model)

    async def consume_challenge(
        self,
        *,
        challenge_id: str,
        app_version_id: str,
        action_id: str,
        now: datetime,
    ) -> VisionChallenge | None:
        result = await self._session.execute(
            update(VisionChallengeModel)
            .where(
                VisionChallengeModel.id == challenge_id,
                VisionChallengeModel.app_version_id == app_version_id,
                VisionChallengeModel.action_id == action_id,
                VisionChallengeModel.expires_at > now,
                VisionChallengeModel.consumed_at.is_(None),
            )
            .values(consumed_at=now)
            .returning(VisionChallengeModel)
        )
        model = result.scalar_one_or_none()
        await self._session.commit()
        return _challenge(model) if model else None

    async def get_credential(self, project_id: str, user_id: str) -> BiometricCredential | None:
        model = (
            await self._session.execute(
                select(BiometricCredentialModel).where(
                    BiometricCredentialModel.project_id == project_id,
                    BiometricCredentialModel.user_id == user_id,
                    BiometricCredentialModel.status == "active",
                )
            )
        ).scalar_one_or_none()
        return _credential(model) if model else None

    async def get_credential_by_id(
        self, project_id: str, credential_id: str
    ) -> BiometricCredential | None:
        model = (
            await self._session.execute(
                select(BiometricCredentialModel).where(
                    BiometricCredentialModel.project_id == project_id,
                    BiometricCredentialModel.id == credential_id,
                    BiometricCredentialModel.status == "active",
                )
            )
        ).scalar_one_or_none()
        return _credential(model) if model else None

    async def save_credential(self, credential: BiometricCredential) -> BiometricCredential:
        model = (
            await self._session.execute(
                select(BiometricCredentialModel).where(
                    BiometricCredentialModel.project_id == credential.project_id,
                    BiometricCredentialModel.user_id == credential.user_id,
                )
            )
        ).scalar_one_or_none()
        if model is None:
            model = BiometricCredentialModel(
                id=credential.id,
                project_id=credential.project_id,
                user_id=credential.user_id,
                provider=credential.provider,
                provider_reference=credential.provider_reference,
                status=credential.status,
                created_at=credential.created_at,
            )
            self._session.add(model)
        else:
            model.provider = credential.provider
            model.provider_reference = credential.provider_reference
            model.status = credential.status
            model.revoked_at = None
        await self._session.commit()
        return _credential(model)

    async def record_consent(self, consent: BiometricConsent) -> BiometricConsent:
        model = BiometricConsentModel(
            id=consent.id,
            project_id=consent.project_id,
            user_id=consent.user_id,
            policy_version=consent.policy_version,
            granted_at=consent.granted_at,
        )
        self._session.add(model)
        await self._session.commit()
        return _consent(model)

    async def revoke_credential(self, project_id: str, user_id: str, now: datetime) -> None:
        await self._session.execute(
            update(BiometricCredentialModel)
            .where(
                BiometricCredentialModel.project_id == project_id,
                BiometricCredentialModel.user_id == user_id,
            )
            .values(provider_reference="revoked", status="revoked", revoked_at=now)
        )
        await self._session.commit()


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _user(model: RuntimeUserModel) -> RuntimeUser:
    return RuntimeUser(
        model.id, model.project_id, model.email, model.status, _utc(model.created_at)
    )


def _session(model: RuntimeSessionModel) -> RuntimeSession:
    return RuntimeSession(
        model.id,
        model.project_id,
        model.user_id,
        model.token_hash,
        _utc(model.expires_at),
        _utc(model.created_at),
    )


def _challenge(model: VisionChallengeModel) -> VisionChallenge:
    return VisionChallenge(
        model.id,
        model.app_version_id,
        model.project_id,
        model.action_id,
        model.operation,
        model.user_id,
        _utc(model.expires_at),
        _utc(model.consumed_at) if model.consumed_at else None,
        _utc(model.created_at),
    )


def _credential(model: BiometricCredentialModel) -> BiometricCredential:
    return BiometricCredential(
        model.id,
        model.project_id,
        model.user_id,
        model.provider,
        model.provider_reference,
        model.status,
        _utc(model.created_at),
        _utc(model.revoked_at) if model.revoked_at else None,
    )


def _consent(model: BiometricConsentModel) -> BiometricConsent:
    return BiometricConsent(
        model.id, model.project_id, model.user_id, model.policy_version, _utc(model.granted_at)
    )
