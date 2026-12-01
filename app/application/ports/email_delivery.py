"""Provider-neutral email delivery boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to: str
    subject: str
    body: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class EmailDeliveryResult:
    delivery_id: str


class EmailDelivery(Protocol):
    async def send(self, message: EmailMessage) -> EmailDeliveryResult: ...
