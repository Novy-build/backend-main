"""Liveness and readiness probes."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import __version__
from app.presentation.schemas.common import HealthResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=HealthResponse)
async def live() -> HealthResponse:
    return HealthResponse(status="ok", checks={"application": "up", "version": __version__})


@router.get(
    "/ready",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "A dependency is unavailable."}},
)
async def ready(request: Request) -> JSONResponse:
    checks: dict[str, str] = {}
    session_factory = request.app.state.session_factory
    try:
        async with session_factory() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "up"
    except Exception:
        checks["database"] = "down"

    checks["auth"] = "configured" if request.app.state.auth_configured else "not_configured"
    is_ready = checks["database"] == "up" and checks["auth"] == "configured"
    body = HealthResponse(status="ok" if is_ready else "unready", checks=checks)
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content=body.model_dump(mode="json"),
    )
