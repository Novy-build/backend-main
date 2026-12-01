from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import jwt
import pytest
from app.domain.errors import AuthProviderUnavailableError
from app.infrastructure.auth.jwt import SupabaseJwtVerifier
from cryptography.hazmat.primitives.asymmetric import ec

PROJECT_URL = "https://project.supabase.co"
ISSUER = f"{PROJECT_URL}/auth/v1"
USER_ID = str(uuid4())
KEY_ID = "test-key-id"


@pytest.fixture(scope="module")
def signing_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


def jwks(signing_key: ec.EllipticCurvePrivateKey) -> dict[str, object]:
    public_jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(signing_key.public_key()))
    return {"keys": [{**public_jwk, "kid": KEY_ID, "alg": "ES256", "use": "sig"}]}


def make_token(
    signing_key: ec.EllipticCurvePrivateKey,
    *,
    issuer: str = ISSUER,
    audience: str = "authenticated",
    expires_in: timedelta = timedelta(hours=1),
    subject: str = USER_ID,
    email: str | None = "builder@example.com",
    metadata: dict[str, object] | None = None,
) -> str:
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "sub": subject,
        "aud": audience,
        "iss": issuer,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_in).timestamp()),
    }
    if email is not None:
        claims["email"] = email
    if metadata is not None:
        claims["user_metadata"] = metadata
    return jwt.encode(claims, signing_key, algorithm="ES256", headers={"kid": KEY_ID})


def make_verifier(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    audience: str = "authenticated",
    jwks_cache_ttl_seconds: float = 3600.0,
) -> SupabaseJwtVerifier:
    return SupabaseJwtVerifier(
        url=PROJECT_URL,
        api_key="publishable-key",
        audience=audience,
        jwks_cache_ttl_seconds=jwks_cache_ttl_seconds,
        transport=httpx.MockTransport(handler),
    )


def jwks_handler(
    signing_key: ec.EllipticCurvePrivateKey,
    *,
    calls: list[str] | None = None,
) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request.url.path)
        return httpx.Response(200, json=jwks(signing_key), request=request)

    return handler


async def test_a_valid_token_is_verified_without_calling_the_provider(
    signing_key: ec.EllipticCurvePrivateKey,
) -> None:
    verifier = make_verifier(jwks_handler(signing_key))
    token = make_token(signing_key, metadata={"display_name": "Builder Name"})

    identity = await verifier.verify(token)

    await verifier.aclose()
    assert identity is not None
    assert str(identity.id) == USER_ID
    assert identity.email == "builder@example.com"
    assert identity.display_name == "Builder Name"


async def test_the_signing_keys_are_fetched_once_and_reused(
    signing_key: ec.EllipticCurvePrivateKey,
) -> None:
    calls: list[str] = []
    verifier = make_verifier(jwks_handler(signing_key, calls=calls))
    token = make_token(signing_key)

    await verifier.verify(token)
    await verifier.verify(token)

    await verifier.aclose()
    assert calls == ["/auth/v1/.well-known/jwks.json"]


async def test_an_expired_token_is_rejected(signing_key: ec.EllipticCurvePrivateKey) -> None:
    verifier = make_verifier(jwks_handler(signing_key))
    token = make_token(signing_key, expires_in=timedelta(minutes=-5))

    identity = await verifier.verify(token)

    await verifier.aclose()
    assert identity is None


async def test_a_token_signed_with_another_key_is_rejected(
    signing_key: ec.EllipticCurvePrivateKey,
) -> None:
    other_key = ec.generate_private_key(ec.SECP256R1())
    verifier = make_verifier(jwks_handler(signing_key))
    token = make_token(other_key)

    identity = await verifier.verify(token)

    await verifier.aclose()
    assert identity is None


async def test_a_tampered_token_is_rejected(signing_key: ec.EllipticCurvePrivateKey) -> None:
    verifier = make_verifier(jwks_handler(signing_key))
    token = make_token(signing_key)
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[:-4]}AAAA"

    identity = await verifier.verify(tampered)

    await verifier.aclose()
    assert identity is None


async def test_a_token_from_another_project_is_rejected(
    signing_key: ec.EllipticCurvePrivateKey,
) -> None:
    verifier = make_verifier(jwks_handler(signing_key))
    token = make_token(signing_key, issuer="https://other.supabase.co/auth/v1")

    identity = await verifier.verify(token)

    await verifier.aclose()
    assert identity is None


async def test_a_token_for_another_audience_is_rejected(
    signing_key: ec.EllipticCurvePrivateKey,
) -> None:
    verifier = make_verifier(jwks_handler(signing_key))
    token = make_token(signing_key, audience="some-other-audience")

    identity = await verifier.verify(token)

    await verifier.aclose()
    assert identity is None


async def test_a_malformed_token_is_rejected(signing_key: ec.EllipticCurvePrivateKey) -> None:
    verifier = make_verifier(jwks_handler(signing_key))

    identity = await verifier.verify("not-a-token")

    await verifier.aclose()
    assert identity is None


async def test_a_token_without_an_email_is_rejected(
    signing_key: ec.EllipticCurvePrivateKey,
) -> None:
    verifier = make_verifier(jwks_handler(signing_key))
    token = make_token(signing_key, email=None)

    identity = await verifier.verify(token)

    await verifier.aclose()
    assert identity is None


async def test_an_unknown_key_id_triggers_a_refresh(
    signing_key: ec.EllipticCurvePrivateKey,
) -> None:
    calls: list[str] = []
    verifier = make_verifier(jwks_handler(signing_key, calls=calls))
    token = make_token(signing_key)
    rotated = jwt.encode(
        jwt.decode(token, options={"verify_signature": False}),
        signing_key,
        algorithm="ES256",
        headers={"kid": "rotated-key-id"},
    )

    identity = await verifier.verify(rotated)

    await verifier.aclose()
    # The rotated key is not published, so the token stays unverified.
    assert identity is None
    assert len(calls) == 2


async def test_an_unreachable_key_server_is_reported_as_unavailable(
    signing_key: ec.EllipticCurvePrivateKey,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    verifier = make_verifier(handler)

    with pytest.raises(AuthProviderUnavailableError):
        await verifier.verify(make_token(signing_key))

    await verifier.aclose()
