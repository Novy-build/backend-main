"""Bounded document extraction and SSRF-resistant public URL loading."""

from __future__ import annotations

import asyncio
import io
import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
from pypdf import PdfReader

from app.domain.errors import (
    RagSourceFetchBlockedError,
    RagSourceTooLargeError,
    RagSourceUnsupportedError,
)

_TEXT_MEDIA = {"text/plain", "text/markdown", "text/x-markdown"}
_HTML_MEDIA = {"text/html", "application/xhtml+xml"}
_PDF_MEDIA = {"application/pdf"}


class DocumentExtractor:
    def __init__(self, *, max_bytes: int, max_characters: int, max_pdf_pages: int = 200) -> None:
        self._max_bytes = max_bytes
        self._max_characters = max_characters
        self._max_pdf_pages = max_pdf_pages

    def extract(self, content: bytes, media_type: str) -> str:
        if len(content) > self._max_bytes:
            raise RagSourceTooLargeError()
        normalized_type = media_type.partition(";")[0].strip().lower()
        if normalized_type in _TEXT_MEDIA:
            text = _decode_text(content)
        elif normalized_type in _HTML_MEDIA:
            parser = _VisibleTextParser()
            parser.feed(_decode_text(content))
            text = parser.text
        elif normalized_type in _PDF_MEDIA:
            text = self._pdf(content)
        else:
            raise RagSourceUnsupportedError()
        normalized = _normalize_text(text)
        if not normalized:
            raise RagSourceUnsupportedError("The document does not contain extractable text.")
        if len(normalized) > self._max_characters:
            raise RagSourceTooLargeError()
        return normalized

    def _pdf(self, content: bytes) -> str:
        try:
            reader = PdfReader(io.BytesIO(content), strict=True)
            if reader.is_encrypted and not reader.decrypt(""):
                raise RagSourceUnsupportedError(
                    "The PDF is password-protected or has restrictions; "
                    "upload an unprotected PDF or a text document."
                )
            if len(reader.pages) > self._max_pdf_pages:
                raise RagSourceUnsupportedError()
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except RagSourceUnsupportedError:
            raise
        except Exception as exc:
            raise RagSourceUnsupportedError() from exc


class SafeUrlDocumentFetcher:
    def __init__(
        self,
        *,
        extractor: DocumentExtractor,
        timeout_seconds: float,
        max_bytes: int,
        allow_http: bool,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._extractor = extractor
        self._max_bytes = max_bytes
        self._allow_http = allow_http
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=False,
            headers={"Accept": "text/plain, text/markdown, text/html, application/pdf"},
            trust_env=False,
            transport=transport,
        )

    async def fetch(self, url: str) -> tuple[str, str]:
        current = url.strip()
        for _ in range(4):
            await self._validate_url(current)
            try:
                async with self._client.stream("GET", current) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise RagSourceFetchBlockedError()
                        current = urljoin(current, location)
                        continue
                    response.raise_for_status()
                    content = bytearray()
                    async for part in response.aiter_bytes():
                        content.extend(part)
                        if len(content) > self._max_bytes:
                            raise RagSourceTooLargeError()
                    media_type = response.headers.get("content-type", "").partition(";")[0]
                    return self._extractor.extract(bytes(content), media_type), current
            except (RagSourceTooLargeError, RagSourceUnsupportedError, RagSourceFetchBlockedError):
                raise
            except httpx.HTTPError as exc:
                raise RagSourceFetchBlockedError(
                    "The remote document could not be fetched."
                ) from exc
        raise RagSourceFetchBlockedError("The remote document redirected too many times.")

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _validate_url(self, url: str) -> None:
        parsed = urlparse(url)
        allowed_schemes = {"https", "http"} if self._allow_http else {"https"}
        if (
            parsed.scheme not in allowed_schemes
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
        ):
            raise RagSourceFetchBlockedError()
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            rows = await asyncio.to_thread(
                socket.getaddrinfo, parsed.hostname, port, type=socket.SOCK_STREAM
            )
        except OSError as exc:
            raise RagSourceFetchBlockedError() from exc
        addresses = {str(row[4][0]) for row in rows}
        if not addresses or any(not _public_address(address) for address in addresses):
            raise RagSourceFetchBlockedError()


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignored_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag.lower() in {"script", "style", "noscript", "svg", "canvas"}:
            self._ignored_depth += 1
        elif not self._ignored_depth and tag.lower() in {"p", "div", "br", "li", "h1", "h2", "h3"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg", "canvas"}:
            self._ignored_depth = max(0, self._ignored_depth - 1)

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self._parts.append(data)

    @property
    def text(self) -> str:
        return " ".join(self._parts)


def _decode_text(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RagSourceUnsupportedError("Text document sources must use UTF-8.") from exc


def _normalize_text(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.replace("\x00", "").splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _public_address(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    return address.is_global and not (
        address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    )
