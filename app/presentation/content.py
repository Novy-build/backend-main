"""Request content-type guards shared by JSON APIs."""

from __future__ import annotations

from fastapi import Request

from app.domain.errors import UnsupportedMediaTypeError


def require_json_content_type(request: Request) -> None:
    content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if content_type != "application/json":
        raise UnsupportedMediaTypeError("Use Content-Type: application/json.")
