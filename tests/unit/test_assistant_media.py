from __future__ import annotations

import base64
from io import BytesIO

import pytest
from app.domain.errors import ValidationError
from app.presentation.assistant_media import AssistantMediaLimits, decode_assistant_references
from app.presentation.schemas.assistant import AssistantReferenceRequest
from PIL import Image


def image_bytes(
    image_format: str = "PNG",
    *,
    size: tuple[int, int] = (4, 3),
    animated: bool = False,
) -> bytes:
    output = BytesIO()
    image = Image.new("RGB", size, "white")
    if animated:
        second = Image.new("RGB", size, "black")
        image.save(output, format="GIF", save_all=True, append_images=[second], duration=50, loop=0)
    else:
        image.save(output, format=image_format)
    return output.getvalue()


def reference(
    data: bytes,
    *,
    name: str = "reference.png",
    mime_type: str = "image/png",
    role: str = "design-reference",
    order: int = 0,
) -> AssistantReferenceRequest:
    return AssistantReferenceRequest.model_validate(
        {
            "name": name,
            "mimeType": mime_type,
            "contentBase64": base64.b64encode(data).decode("ascii"),
            "role": role,
            "order": order,
        }
    )


def limits(**overrides: int) -> AssistantMediaLimits:
    values = {
        "max_count": 6,
        "max_bytes_each": 3_145_728,
        "max_bytes_total": 12_582_912,
        "max_pixels_each": 16_000_000,
        "max_pixels_total": 40_000_000,
        **overrides,
    }
    return AssistantMediaLimits(**values)


@pytest.mark.unit
def test_references_are_decoded_with_dimensions_and_canonical_order() -> None:
    png = image_bytes()
    decoded = decode_assistant_references(
        [
            reference(png, name="desktop.png", role="desktop-reference", order=1),
            reference(png, name="mobile.png", role="mobile-reference", order=0),
        ],
        limits=limits(),
    )

    assert [item.name for item in decoded] == ["mobile.png", "desktop.png"]
    assert [(item.width, item.height) for item in decoded] == [(4, 3), (4, 3)]
    assert [item.role for item in decoded] == ["mobile-reference", "desktop-reference"]


@pytest.mark.unit
def test_animated_gif_is_reduced_to_one_transient_png_frame() -> None:
    decoded = decode_assistant_references(
        [reference(image_bytes("GIF", animated=True), name="board.gif", mime_type="image/gif")],
        limits=limits(),
    )

    assert decoded[0].name == "board.png"
    assert decoded[0].mime_type == "image/png"
    assert decoded[0].data.startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("requests", "media_limits", "message"),
    [
        ([reference(image_bytes())] * 2, limits(max_count=1), "at most 1"),
        ([reference(image_bytes())], limits(max_bytes_each=1), "Each assistant reference"),
        ([reference(image_bytes())] * 2, limits(max_bytes_total=1), "in total"),
        ([reference(image_bytes(size=(5, 5)))], limits(max_pixels_each=24), "24 pixels"),
        (
            [reference(image_bytes(size=(4, 4))), reference(image_bytes(size=(4, 4)), order=1)],
            limits(max_pixels_total=31),
            "31 pixels in total",
        ),
    ],
)
def test_reference_limits_fail_before_provider_use(
    requests: list[AssistantReferenceRequest],
    media_limits: AssistantMediaLimits,
    message: str,
) -> None:
    with pytest.raises(ValidationError, match=message):
        decode_assistant_references(requests, limits=media_limits)


@pytest.mark.unit
def test_reference_decoder_rejects_invalid_base64_mime_and_truncated_data() -> None:
    invalid_base64 = AssistantReferenceRequest(
        name="bad.png",
        mimeType="image/png",
        contentBase64="not-base64!",
        order=0,
    )
    with pytest.raises(ValidationError, match="valid Base64"):
        decode_assistant_references([invalid_base64], limits=limits())

    with pytest.raises(ValidationError, match="malformed or unsupported"):
        decode_assistant_references(
            [reference(image_bytes("JPEG"), name="wrong.png", mime_type="image/png")],
            limits=limits(),
        )

    with pytest.raises(ValidationError, match="malformed or unsupported"):
        decode_assistant_references(
            [reference(b"\x89PNG\r\n\x1a\ntruncated")],
            limits=limits(),
        )
