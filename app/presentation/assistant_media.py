"""Bounded, in-memory validation for builder-assistant design references."""

from __future__ import annotations

import base64
import binascii
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.application.ports.assistant_model import AssistantImage
from app.domain.errors import ValidationError
from app.presentation.schemas.assistant import AssistantImageRequest

_FORMAT_BY_MIME = {
    "image/png": "PNG",
    "image/jpeg": "JPEG",
    "image/gif": "GIF",
    "image/webp": "WEBP",
}
_ROLE_ORDER = {
    "mobile-reference": 0,
    "tablet-reference": 1,
    "desktop-reference": 2,
    "design-reference": 3,
}


@dataclass(frozen=True, slots=True)
class AssistantMediaLimits:
    max_count: int
    max_bytes_each: int
    max_bytes_total: int
    max_pixels_each: int
    max_pixels_total: int


def decode_assistant_references(
    requests: Sequence[AssistantImageRequest],
    *,
    limits: AssistantMediaLimits,
) -> list[AssistantImage]:
    """Decode, verify, bound, and canonically order transient references."""
    if len(requests) > limits.max_count:
        raise ValidationError(f"Assistant requests support at most {limits.max_count} references.")

    decoded: list[AssistantImage] = []
    total_bytes = 0
    total_pixels = 0
    for index, reference in enumerate(requests):
        try:
            data = base64.b64decode(reference.contentBase64, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValidationError("Reference content must be valid Base64.") from exc
        if len(data) > limits.max_bytes_each:
            raise ValidationError(
                f"Each assistant reference must not exceed {limits.max_bytes_each} bytes."
            )
        total_bytes += len(data)
        if total_bytes > limits.max_bytes_total:
            raise ValidationError(
                f"Assistant references must not exceed {limits.max_bytes_total} bytes in total."
            )

        width, height, frame_count = _verified_image_metadata(data, reference.mimeType)
        pixels = width * height
        if pixels > limits.max_pixels_each:
            raise ValidationError(
                f"Each assistant reference must not exceed {limits.max_pixels_each} pixels."
            )
        total_pixels += pixels
        if total_pixels > limits.max_pixels_total:
            raise ValidationError(
                f"Assistant references must not exceed {limits.max_pixels_total} pixels in total."
            )

        mime_type = reference.mimeType
        name = reference.name
        if mime_type == "image/gif" and frame_count > 1:
            data = _first_gif_frame_as_png(data)
            mime_type = "image/png"
            name = f"{Path(name).stem[:115]}.png"
        else:
            _validate_image_load(data, reference.mimeType)
        decoded.append(
            AssistantImage(
                name=name,
                mime_type=mime_type,
                data=data,
                role=getattr(reference, "role", "design-reference"),
                order=getattr(reference, "order", index),
                width=width,
                height=height,
            )
        )

    return sorted(
        decoded,
        key=lambda item: (
            item.order,
            _ROLE_ORDER.get(item.role, len(_ROLE_ORDER)),
            item.name.casefold(),
        ),
    )


def _verified_image_metadata(data: bytes, mime_type: str) -> tuple[int, int, int]:
    expected_format = _FORMAT_BY_MIME[mime_type]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=(expected_format,)) as image:
                if image.format != expected_format:
                    raise ValidationError("Reference bytes do not match the declared media type.")
                width, height = image.size
                frame_count = getattr(image, "n_frames", 1)
                if width <= 0 or height <= 0:
                    raise ValidationError("Reference dimensions must be positive.")
                image.verify()
    except ValidationError:
        raise
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise ValidationError("Reference image data is malformed or unsupported.") from exc
    return width, height, frame_count


def _validate_image_load(data: bytes, mime_type: str) -> None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=(_FORMAT_BY_MIME[mime_type],)) as image:
                image.seek(0)
                image.load()
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise ValidationError("Reference image data is malformed or unsupported.") from exc


def _first_gif_frame_as_png(data: bytes) -> bytes:
    output = BytesIO()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=("GIF",)) as image:
                image.seek(0)
                image.convert("RGBA").save(output, format="PNG", optimize=False)
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise ValidationError("Reference image data is malformed or unsupported.") from exc
    return output.getvalue()
