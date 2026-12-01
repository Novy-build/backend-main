"""Authentication use-case inputs and outputs."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.entities.user import User


@dataclass(frozen=True, slots=True)
class RegisterCommand:
    display_name: str
    email: str
    password: str


@dataclass(frozen=True, slots=True)
class LoginCommand:
    email: str
    password: str


@dataclass(frozen=True, slots=True)
class AuthSession:
    access_token: str
    refresh_token: str
    expires_in: int


@dataclass(frozen=True, slots=True)
class RegistrationResult:
    user: User
    session: AuthSession | None
    requires_email_confirmation: bool


@dataclass(frozen=True, slots=True)
class AuthResult:
    user: User
    session: AuthSession


@dataclass(frozen=True, slots=True)
class SessionResult:
    user: User
    session: AuthSession | None
