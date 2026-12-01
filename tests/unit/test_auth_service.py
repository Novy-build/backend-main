from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app.application.dto.auth import LoginCommand, RegisterCommand
from app.application.ports.auth_provider import AuthIdentity
from app.application.use_cases.auth import AuthService
from app.domain.entities.profile import Profile, ProfileStatus
from app.domain.errors import (
    AuthProviderUnavailableError,
    ForbiddenError,
    InvalidSessionError,
)

from tests.fakes import FakeAuthProvider, InMemoryProfileRepository


class StubTokenVerifier:
    """Offline verifier that recognises a fixed set of tokens."""

    def __init__(self, identities: dict[str, AuthIdentity]) -> None:
        self._identities = identities
        self.verify_calls = 0

    async def verify(self, access_token: str) -> AuthIdentity | None:
        self.verify_calls += 1
        return self._identities.get(access_token)

    async def aclose(self) -> None:
        return None


def make_service(
    provider: FakeAuthProvider,
    profiles: InMemoryProfileRepository,
) -> AuthService:
    return AuthService(auth_provider=provider, profiles=profiles)


async def test_session_reuses_a_cached_profile_without_another_read() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        profile_cache_ttl_seconds=60,
    )
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    provider.access_tokens["token"] = identity

    first = await service.get_session(access_token="token", refresh_token=None)
    reads_after_first = profiles.read_count

    second = await service.get_session(access_token="token", refresh_token=None)

    assert first.user.email == "builder@example.com"
    assert second.user.email == "builder@example.com"
    assert profiles.read_count == reads_after_first


async def test_disabled_profile_is_rejected_immediately_without_the_cache() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        profile_cache_ttl_seconds=0,
    )
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    provider.access_tokens["token"] = identity
    profiles.profiles[identity.id] = Profile(
        user_id=identity.id,
        display_name="Builder Name",
        email="builder@example.com",
        status=ProfileStatus.DISABLED,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    with pytest.raises(ForbiddenError):
        await service.get_session(access_token="token", refresh_token=None)


async def test_profile_cache_bounds_how_long_a_disabled_account_is_accepted() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        profile_cache_ttl_seconds=60,
    )
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    provider.access_tokens["token"] = identity
    await service.get_session(access_token="token", refresh_token=None)
    profiles.profiles[identity.id] = Profile(
        user_id=identity.id,
        display_name="Builder Name",
        email="builder@example.com",
        status=ProfileStatus.DISABLED,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    # The cached profile is reused until it expires, so a newly disabled
    # account is still accepted for at most the configured time-to-live.
    result = await service.get_session(access_token="token", refresh_token=None)

    assert result.user.email == "builder@example.com"


async def test_unchanged_profile_is_not_written_again() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    service = make_service(provider, profiles)
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    provider.access_tokens["token"] = identity

    await service.get_session(access_token="token", refresh_token=None)
    writes_after_first = profiles.write_count

    await service.get_session(access_token="token", refresh_token=None)

    assert profiles.write_count == writes_after_first


async def test_register_syncs_profile_from_provider_identity() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    service = make_service(provider, profiles)

    result = await service.register(
        RegisterCommand(
            display_name="Builder Name",
            email="Builder@Example.com",
            password="Password1",
        )
    )

    assert result.user.display_name == "Builder Name"
    assert result.user.email == "builder@example.com"
    assert result.session is not None
    assert profiles.profiles[result.user.id].status is ProfileStatus.ACTIVE


async def test_login_preserves_existing_display_name_when_metadata_is_absent() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder Name",
    )
    existing = Profile(
        user_id=identity.id,
        display_name="Custom Builder",
        email=identity.email,
        status=ProfileStatus.ACTIVE,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    profiles.profiles[identity.id] = existing
    provider.accounts[identity.email].identity = type(identity)(
        id=identity.id,
        email=identity.email,
        display_name=None,
    )
    service = make_service(provider, profiles)

    result = await service.login(LoginCommand(email="builder@example.com", password="Password1"))

    assert result.user.display_name == "Custom Builder"


async def test_login_falls_back_to_email_local_part() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="",
    )
    provider.accounts[identity.email].identity = type(identity)(
        id=identity.id,
        email=identity.email,
        display_name=None,
    )
    service = make_service(provider, profiles)

    result = await service.login(LoginCommand(email="builder@example.com", password="Password1"))

    assert result.user.display_name == "builder"


async def test_disabled_profile_is_rejected_after_provider_login() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    profiles.profiles[identity.id] = Profile(
        user_id=identity.id,
        display_name="Builder",
        email=identity.email,
        status=ProfileStatus.DISABLED,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    service = make_service(provider, profiles)

    with pytest.raises(ForbiddenError):
        await service.login(LoginCommand(email="builder@example.com", password="Password1"))


async def test_session_refreshes_when_access_token_is_invalid() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    service = make_service(provider, profiles)
    registration = await service.register(
        RegisterCommand(
            display_name="Builder",
            email="builder@example.com",
            password="Password1",
        )
    )
    assert registration.session is not None
    provider.expire_all_access_tokens()

    result = await service.get_session(
        access_token=registration.session.access_token,
        refresh_token=registration.session.refresh_token,
    )

    assert result.session is not None
    assert provider.refresh_calls == 1


async def test_session_without_any_token_is_invalid() -> None:
    service = make_service(FakeAuthProvider(), InMemoryProfileRepository())

    with pytest.raises(InvalidSessionError):
        await service.get_session(access_token=None, refresh_token=None)


async def test_logout_succeeds_when_provider_is_unavailable() -> None:
    class UnavailableProvider(FakeAuthProvider):
        async def logout(self, *, access_token: str) -> None:
            raise AuthProviderUnavailableError()

    service = make_service(UnavailableProvider(), InMemoryProfileRepository())

    await service.logout(access_token="access-token")


async def test_logout_swallows_invalid_access_tokens() -> None:
    service = make_service(FakeAuthProvider(), InMemoryProfileRepository())

    await service.logout(access_token="unknown")


async def test_registration_without_session_reports_confirmation_required() -> None:
    provider = FakeAuthProvider(auto_confirm=False)
    service = make_service(provider, InMemoryProfileRepository())

    result = await service.register(
        RegisterCommand(
            display_name="Builder",
            email="builder@example.com",
            password="Password1",
        )
    )

    assert result.session is None
    assert result.requires_email_confirmation is True
    assert result.user.email == "builder@example.com"
    assert result.user.id == provider.accounts["builder@example.com"].identity.id


async def test_a_verified_token_does_not_call_the_provider() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = AuthIdentity(id=uuid4(), email="builder@example.com", display_name="Builder")
    verifier = StubTokenVerifier({"offline-token": identity})
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        token_verifier=verifier,
    )

    result = await service.get_session(access_token="offline-token", refresh_token=None)

    assert result.user.email == "builder@example.com"
    assert provider.get_user_calls == 0


async def test_an_unverifiable_token_falls_back_to_the_provider() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    provider.access_tokens["online-token"] = identity
    verifier = StubTokenVerifier({})
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        token_verifier=verifier,
    )

    result = await service.get_session(access_token="online-token", refresh_token=None)

    assert result.user.email == "builder@example.com"
    assert provider.get_user_calls == 1


async def test_the_provider_fallback_is_cached_between_requests() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    provider.access_tokens["online-token"] = identity
    verifier = StubTokenVerifier({})
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        token_verifier=verifier,
        session_cache_ttl_seconds=60,
    )

    await service.get_session(access_token="online-token", refresh_token=None)
    await service.get_session(access_token="online-token", refresh_token=None)

    assert provider.get_user_calls == 1


async def test_an_expired_fallback_cache_asks_the_provider_again() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    provider.access_tokens["online-token"] = identity
    verifier = StubTokenVerifier({})
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        token_verifier=verifier,
        session_cache_ttl_seconds=0,
    )

    await service.get_session(access_token="online-token", refresh_token=None)
    await service.get_session(access_token="online-token", refresh_token=None)

    assert provider.get_user_calls == 2


async def test_logout_clears_the_cached_session() -> None:
    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    provider.access_tokens["online-token"] = identity
    verifier = StubTokenVerifier({})
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        token_verifier=verifier,
        session_cache_ttl_seconds=60,
    )

    await service.get_session(access_token="online-token", refresh_token=None)
    await service.logout(access_token="online-token")
    provider.access_tokens["online-token"] = identity
    await service.get_session(access_token="online-token", refresh_token=None)

    assert provider.get_user_calls == 2


async def test_an_unavailable_verifier_falls_back_to_the_provider() -> None:
    class UnavailableVerifier:
        async def verify(self, access_token: str) -> AuthIdentity | None:
            raise AuthProviderUnavailableError()

        async def aclose(self) -> None:
            return None

    provider = FakeAuthProvider()
    profiles = InMemoryProfileRepository()
    identity = provider.add_account(
        email="builder@example.com",
        password="Password1",
        display_name="Builder",
    )
    provider.access_tokens["online-token"] = identity
    service = AuthService(
        auth_provider=provider,
        profiles=profiles,
        token_verifier=UnavailableVerifier(),
    )

    result = await service.get_session(access_token="online-token", refresh_token=None)

    assert result.user.email == "builder@example.com"
    assert provider.get_user_calls == 1
