"""Filesystem ingestion for approved Markdown, text, and PDF documentation."""

from __future__ import annotations

import re
from hashlib import sha256
from pathlib import Path

from pypdf import PdfReader

from app.application.assistant.knowledge import KnowledgeDocument, KnowledgeSection

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_SUPPORTED_SUFFIXES = {".md", ".txt", ".pdf"}


def load_knowledge_documents(paths: list[str]) -> list[KnowledgeDocument]:
    files: set[Path] = set()
    for raw_path in paths:
        path = Path(raw_path).expanduser().resolve()
        if path.is_dir():
            files.update(
                candidate
                for candidate in path.rglob("*")
                if candidate.is_file() and candidate.suffix.lower() in _SUPPORTED_SUFFIXES
            )
        elif path.is_file() and path.suffix.lower() in _SUPPORTED_SUFFIXES:
            files.add(path)
        else:
            raise ValueError(f"Knowledge source does not exist or is unsupported: {raw_path}")
    return [_load_file(path) for path in sorted(files)]


def _load_file(path: Path) -> KnowledgeDocument:
    raw = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(path)
        pdf_sections: list[KnowledgeSection] = []
        for page_number, page in enumerate(reader.pages, start=1):
            content = (page.extract_text() or "").strip()
            if content:
                pdf_sections.append(
                    KnowledgeSection(
                        heading=f"Page {page_number}",
                        page=page_number,
                        content=content,
                    )
                )
        sections = tuple(pdf_sections)
    else:
        text = raw.decode("utf-8")
        sections = tuple(_markdown_sections(text))
    return KnowledgeDocument(
        title=_document_title(path),
        uri=_display_uri(path),
        content_hash=sha256(raw).hexdigest(),
        sections=sections,
    )


def _document_title(path: Path) -> str:
    source = path.parent.name if path.name.lower() == "skill.md" else path.stem
    return source.replace("-", " ").replace("_", " ").strip()


def _markdown_sections(text: str) -> list[KnowledgeSection]:
    sections: list[KnowledgeSection] = []
    heading_stack: list[str] = []
    lines: list[str] = []
    in_fence = False

    def flush() -> None:
        content = "\n".join(lines).strip()
        if content:
            sections.append(
                KnowledgeSection(
                    heading=" > ".join(heading_stack) or None,
                    page=None,
                    content=content,
                )
            )
        lines.clear()

    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            lines.append(line)
            continue
        match = _HEADING.match(line) if not in_fence else None
        if match:
            flush()
            level = len(match.group(1))
            heading_stack[level - 1 :] = [match.group(2).strip()]
            continue
        lines.append(line)
    flush()
    return sections


def _display_uri(path: Path) -> str:
    parts = list(path.parts)
    for root_name in ("novy-web", "novy-backend"):
        if root_name in parts:
            index = parts.index(root_name)
            return "/".join(parts[index:])
    return path.name
