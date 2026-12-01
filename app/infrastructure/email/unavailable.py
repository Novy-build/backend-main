"""Email adapter used when delivery is intentionally disabled."""

from __future__ import annotations

from app.application.ports.email_delivery import EmailDeliveryResult, EmailMessage
from app.domain.errors import EmailDeliveryUnavailableError


class UnavailableEmailDelivery:
    async def send(self, message: EmailMessage) -> EmailDeliveryResult:
        del message
        raise EmailDeliveryUnavailableError()
