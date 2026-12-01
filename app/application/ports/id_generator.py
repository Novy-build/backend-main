"""Identifier generation contract used by project use cases."""

from __future__ import annotations

from typing import Protocol


class IdGenerator(Protocol):
    def new_id(self, prefix: str) -> str: ...
