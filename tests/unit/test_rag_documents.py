"""Document extraction and remote-fetch safety coverage."""

from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO

import httpx
import pytest
from app.domain.errors import (
    RagSourceFetchBlockedError,
    RagSourceTooLargeError,
    RagSourceUnsupportedError,
)
from app.infrastructure.rag import documents as document_module
from app.infrastructure.rag.documents import DocumentExtractor, SafeUrlDocumentFetcher
from pypdf import PdfReader, PdfWriter


@pytest.fixture
def public_dns(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Resolve public hostnames to a public address without touching the network."""

    def fake_getaddrinfo(
        host: str, port: object, *args: object, **kwargs: object
    ) -> list[tuple[int, int, int, str, tuple[str, int]]]:
        del host, port, args, kwargs
        return [(2, 1, 6, "", ("93.184.216.34", 443))]

    monkeypatch.setattr(document_module.socket, "getaddrinfo", fake_getaddrinfo)
    yield


def _extractor() -> DocumentExtractor:
    return DocumentExtractor(max_bytes=10_000, max_characters=5_000)


def _pdf_bytes(text: str) -> bytes:
    """Build a minimal one-page PDF whose page contains extractable text."""
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 /MediaBox [0 0 612 792] >>",
        b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    buffer = BytesIO()
    buffer.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(buffer.tell())
        buffer.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref_offset = buffer.tell()
    buffer.write(b"xref\n0 %d\n" % (len(objects) + 1))
    buffer.write(b"0000000000 65535 f \n")
    for offset in offsets:
        buffer.write(b"%010d 00000 n \n" % offset)
    buffer.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF"
        % (len(objects) + 1, xref_offset)
    )
    buffer.seek(0)
    return buffer.getvalue()


def _encrypt_pdf_bytes(content: bytes, user_password: str) -> bytes:
    """Encrypt a PDF copy, allowing permission-only encryption with an empty password."""
    reader = PdfReader(BytesIO(content), strict=True)
    writer = PdfWriter()
    writer.add_page(reader.pages[0])
    writer.encrypt(
        user_password=user_password, owner_password=user_password or None, use_128bit=False
    )
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _encrypted_blank_page_pdf_bytes(pages: int = 2) -> bytes:
    reader = PdfReader(BytesIO(_pdf_bytes("Alpha handbook")), strict=True)
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_page(reader.pages[0])
    writer.encrypt(user_password="", owner_password=None, use_128bit=False)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.unit
def test_extractor_normalizes_plain_text() -> None:
    text = _extractor().extract(b"  Alpha \n\n  Beta  ", "text/plain")

    assert text == "Alpha\nBeta"


@pytest.mark.unit
def test_extractor_removes_scripts_and_styles_from_html() -> None:
    html = (
        b"<html><head><style>body{color:red}</style></head>"
        b"<body><script>alert(1)</script><p>Alpha</p></body></html>"
    )

    text = _extractor().extract(html, "text/html")

    assert "Alpha" in text
    assert "alert" not in text
    assert "color:red" not in text


@pytest.mark.unit
def test_extractor_rejects_unsupported_media_types() -> None:
    with pytest.raises(RagSourceUnsupportedError):
        _extractor().extract(b"\x00\x01binary", "application/octet-stream")


@pytest.mark.unit
def test_extractor_rejects_oversized_content() -> None:
    with pytest.raises(RagSourceTooLargeError):
        _extractor().extract(b"x" * 10_001, "text/plain")


@pytest.mark.unit
def test_extractor_rejects_non_utf8_text() -> None:
    with pytest.raises(RagSourceUnsupportedError):
        _extractor().extract(b"\xff\xfe\x00bad", "text/plain")


@pytest.mark.unit
def test_extractor_accepts_pdfs_encrypted_with_an_empty_user_password() -> None:
    document = _encrypt_pdf_bytes(_pdf_bytes("Alpha handbook"), "")

    text = _extractor().extract(document, "application/pdf")

    assert "Alpha handbook" in text


@pytest.mark.unit
def test_extractor_rejects_password_protected_pdfs() -> None:
    document = _encrypt_pdf_bytes(_pdf_bytes("Alpha handbook"), "secret")

    with pytest.raises(RagSourceUnsupportedError):
        _extractor().extract(document, "application/pdf")


@pytest.mark.unit
def test_extractor_enforces_the_page_limit_for_encrypted_pdfs() -> None:
    document = _encrypted_blank_page_pdf_bytes(pages=2)

    extractor = DocumentExtractor(max_bytes=10_000, max_characters=5_000, max_pdf_pages=1)
    with pytest.raises(RagSourceUnsupportedError):
        extractor.extract(document, "application/pdf")


@pytest.mark.unit
async def test_url_fetcher_blocks_private_and_metadata_targets() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, text="secret")

    fetcher = SafeUrlDocumentFetcher(
        extractor=_extractor(),
        timeout_seconds=5,
        max_bytes=10_000,
        allow_http=True,
        transport=httpx.MockTransport(handler),
    )

    for url in (
        "http://127.0.0.1/notes",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/notes",
        "http://10.0.0.5/notes",
    ):
        with pytest.raises(RagSourceFetchBlockedError):
            await fetcher.fetch(url)


@pytest.mark.unit
async def test_url_fetcher_blocks_credentials_in_the_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, text="secret")

    fetcher = SafeUrlDocumentFetcher(
        extractor=_extractor(),
        timeout_seconds=5,
        max_bytes=10_000,
        allow_http=True,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RagSourceFetchBlockedError):
        await fetcher.fetch("https://user:password@example.com/notes")


@pytest.mark.unit
async def test_url_fetcher_requires_https_outside_development() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, text="secret")

    fetcher = SafeUrlDocumentFetcher(
        extractor=_extractor(),
        timeout_seconds=5,
        max_bytes=10_000,
        allow_http=False,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RagSourceFetchBlockedError):
        await fetcher.fetch("http://example.com/notes")


@pytest.mark.unit
async def test_url_fetcher_validates_every_redirect_target(public_dns: None) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})

    fetcher = SafeUrlDocumentFetcher(
        extractor=_extractor(),
        timeout_seconds=5,
        max_bytes=10_000,
        allow_http=True,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RagSourceFetchBlockedError):
        await fetcher.fetch("https://example.com/notes")


@pytest.mark.unit
async def test_url_fetcher_rejects_oversized_responses(public_dns: None) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, content=b"x" * 5_000)

    fetcher = SafeUrlDocumentFetcher(
        extractor=_extractor(),
        timeout_seconds=5,
        max_bytes=1_000,
        allow_http=True,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RagSourceTooLargeError):
        await fetcher.fetch("https://example.com/notes")
