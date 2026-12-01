"""Builder authentication routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.application.dto.auth import LoginCommand, RegisterCommand
from app.application.use_cases.auth import AuthService
from app.domain.errors import (
    InvalidRefreshTokenError,
    InvalidSessionError,
    SessionRequiredError,
)
from app.infrastructure.config import Settings
from app.presentation.cookies import (
    apply_session_cookies,
    clear_session_cookies,
    ensure_csrf_cookie,
)
from app.presentation.dependencies import get_app_settings, get_auth_service, rate_limit
from app.presentation.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    RegistrationPendingResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])

AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse | RegistrationPendingResponse,
    responses={
        202: {
            "model": RegistrationPendingResponse,
            "description": "Account created; email confirmation is required before signing in.",
        },
        409: {"description": "An account with this email already exists."},
        429: {"description": "Too many registration attempts."},
    },
    dependencies=[Depends(rate_limit("auth:register", "auth_register_rate_limit"))],
)
async def register(
    payload: RegisterRequest,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> UserResponse | RegistrationPendingResponse:
    result = await service.register(
        RegisterCommand(
            display_name=payload.displayName,
            email=str(payload.email),
            password=payload.password,
        )
    )
    _no_store(response)

    if result.session is None:
        response.status_code = status.HTTP_202_ACCEPTED
        return RegistrationPendingResponse(user=UserResponse.from_user(result.user))

    apply_session_cookies(response, settings, result.session)
    return UserResponse.from_user(result.user)


@router.post(
    "/login",
    response_model=UserResponse,
    responses={
        401: {"description": "Invalid email or password."},
        429: {"description": "Too many login attempts."},
    },
    dependencies=[Depends(rate_limit("auth:login", "auth_login_rate_limit"))],
)
async def login(
    payload: LoginRequest,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> UserResponse:
    result = await service.login(LoginCommand(email=str(payload.email), password=payload.password))
    _no_store(response)
    apply_session_cookies(response, settings, result.session)
    return UserResponse.from_user(result.user)


@router.get(
    "/session",
    response_model=UserResponse,
    responses={401: {"description": "No valid session."}},
    dependencies=[Depends(rate_limit("auth:session", "auth_session_rate_limit"))],
)
async def get_session(
    request: Request,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> UserResponse:
    _no_store(response)
    access_token = request.cookies.get(settings.session_cookie_name)
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    if not access_token and not refresh_token:
        raise SessionRequiredError()

    try:
        result = await service.get_session(
            access_token=access_token,
            refresh_token=refresh_token,
        )
    except (InvalidSessionError, InvalidRefreshTokenError):
        clear_session_cookies(response, settings)
        raise

    if result.session is not None:
        apply_session_cookies(response, settings, result.session)
    else:
        ensure_csrf_cookie(response, request, settings)
    return UserResponse.from_user(result.user)


@router.post(
    "/refresh",
    response_model=UserResponse,
    responses={401: {"description": "The refresh session is invalid or expired."}},
    dependencies=[Depends(rate_limit("auth:refresh", "auth_refresh_rate_limit"))],
)
async def refresh(
    request: Request,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> UserResponse:
    _no_store(response)
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    if not refresh_token:
        raise SessionRequiredError()

    try:
        result = await service.refresh(refresh_token=refresh_token)
    except (InvalidSessionError, InvalidRefreshTokenError):
        clear_session_cookies(response, settings)
        raise

    apply_session_cookies(response, settings, result.session)
    return UserResponse.from_user(result.user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> Response:
    access_token = request.cookies.get(settings.session_cookie_name)
    await service.logout(access_token=access_token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _no_store(response)
    clear_session_cookies(response, settings)
    return response


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
