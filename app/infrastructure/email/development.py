"""Side-effect-free email adapter for local development and tests."""

from __future__ import annotations

import hashlib

from app.application.ports.email_delivery import (
    EmailDeliveryResult,
    EmailMessage,
)


class DevelopmentEmailDelivery:
    def __init__(self) -> None:
        self.messages: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> EmailDeliveryResult:
        self.messages.append(message)
        digest = hashlib.sha256(message.idempotency_key.encode("utf-8")).hexdigest()[:24]
        return EmailDeliveryResult(delivery_id=f"email_dev_{digest}")
