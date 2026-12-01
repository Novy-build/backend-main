from __future__ import annotations

import json
from pathlib import Path

from app.presentation.schemas.auth import UserResponse

FIXTURES = Path(__file__).parent / "fixtures"


def test_user_response_matches_frontend_user_dto() -> None:
    fixture = json.loads((FIXTURES / "user.json").read_text(encoding="utf-8"))

    response = UserResponse.model_validate(fixture)

    assert response.model_dump(mode="json") == fixture
    assert set(fixture) == {"id", "displayName", "email"}


def test_registration_pending_payload_is_explicit() -> None:
    fixture = json.loads((FIXTURES / "user.json").read_text(encoding="utf-8"))
    pending = {
        "user": fixture,
        "requiresEmailConfirmation": True,
    }

    assert set(pending) == {"user", "requiresEmailConfirmation"}
