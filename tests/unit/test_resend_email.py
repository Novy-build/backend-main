from __future__ import annotations

import json

import httpx
import pytest
from app.application.ports.email_delivery import EmailMessage
from app.domain.errors import EmailDeliveryUnavailableError
from app.infrastructure.email.resend import ResendEmailDelivery


@pytest.mark.unit
async def test_resend_adapter_sends_plain_text_with_idempotency() -> None:
    captured: httpx.Request | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured
        captured = request
        return httpx.Response(200, json={"id": "email_provider_1"})

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://api.resend.com",
    )
    delivery = ResendEmailDelivery(
        api_key="re_test",
        from_address="Novy <noreply@example.com>",
        timeout_seconds=10,
        client=client,
    )

    result = await delivery.send(
        EmailMessage(
            to="student@example.com",
            subject="Your note",
            body="Saved successfully.",
            idempotency_key="app:action:execution",
        )
    )

    assert result.delivery_id == "email_provider_1"
    assert captured is not None
    assert captured.headers["authorization"] == "Bearer re_test"
    assert captured.headers["idempotency-key"] == "app:action:execution"
    assert json.loads(captured.content) == {
        "from": "Novy <noreply@example.com>",
        "to": ["student@example.com"],
        "subject": "Your note",
        "text": "Saved successfully.",
    }
    await client.aclose()


@pytest.mark.unit
async def test_resend_adapter_sanitizes_provider_failures() -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(401, json={"message": "secret provider detail"})
        ),
        base_url="https://api.resend.com",
    )
    delivery = ResendEmailDelivery(
        api_key="re_test",
        from_address="Novy <noreply@example.com>",
        timeout_seconds=10,
        client=client,
    )

    with pytest.raises(EmailDeliveryUnavailableError) as raised:
        await delivery.send(
            EmailMessage(
                to="student@example.com",
                subject="Subject",
                body="Body",
                idempotency_key="execution",
            )
        )

    assert "secret provider detail" not in raised.value.message
    await client.aclose()
