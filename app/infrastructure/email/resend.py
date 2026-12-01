"""Resend REST email adapter using the project's shared HTTP dependency."""

from __future__ import annotations

import httpx

from app.application.ports.email_delivery import EmailDeliveryResult, EmailMessage
from app.domain.errors import EmailDeliveryUnavailableError


class ResendEmailDelivery:
    def __init__(
        self,
        *,
        api_key: str,
        from_address: str,
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._from_address = from_address
        self._client = client or httpx.AsyncClient(
            base_url="https://api.resend.com",
            timeout=timeout_seconds,
        )
        self._owns_client = client is None

    async def send(self, message: EmailMessage) -> EmailDeliveryResult:
        try:
            response = await self._client.post(
                "/emails",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Idempotency-Key": message.idempotency_key[:256],
                },
                json={
                    "from": self._from_address,
                    "to": [message.to],
                    "subject": message.subject,
                    "text": message.body,
                },
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise EmailDeliveryUnavailableError() from exc
        delivery_id = payload.get("id") if isinstance(payload, dict) else None
        if not isinstance(delivery_id, str) or not delivery_id:
            raise EmailDeliveryUnavailableError()
        return EmailDeliveryResult(delivery_id=delivery_id)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
