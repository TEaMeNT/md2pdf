from __future__ import annotations

from dataclasses import dataclass, field
import datetime
import html as html_lib
import re
from typing import Any

import yaml

_FRONTMATTER_RE = re.compile(
    r"\A(?:\ufeff)?---[ \t]*\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|\Z)"
)
_YAML_KEY_RE = re.compile(r"^[A-Za-zА-Яа-я0-9_-]+[ \t]*:", re.MULTILINE)
_MARKDOWN_HEADING_RE = re.compile(r"^#[ \t]+", re.MULTILINE)
_FIRST_H1_RE = re.compile(r"<h1\b[^>]*>([\s\S]*?)</h1>", re.IGNORECASE)


@dataclass
class DocumentMetadata:
    """Метаданные документа, извлечённые из YAML frontmatter."""

    title: str | None = None
    author: str | None = None
    subject: str | None = None
    keywords: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)
    date: str | None = None


def _normalize_date(value: Any) -> str | None:
    if isinstance(value, datetime.date):
        return value.isoformat()
    return _normalize_scalar(value)


def _normalize_scalar(value: Any) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (list, tuple)):
        parts = [str(item).strip() for item in value if item is not None and str(item).strip()]
        return ", ".join(parts) if parts else None
    if isinstance(value, dict):
        return None
    text = str(value).strip()
    return text or None


def _normalize_keywords(*values: Any) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()

    def _add(item: str) -> None:
        cleaned = item.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)

    for value in values:
        if value is None or isinstance(value, bool):
            continue
        if isinstance(value, (list, tuple, set)):
            for elem in value:
                if elem is None or isinstance(elem, (bool, dict)):
                    continue
                for piece in str(elem).split(","):
                    _add(piece)
        elif not isinstance(value, dict):
            for piece in str(value).split(","):
                _add(piece)

    return result


def parse_yaml_frontmatter(md_text: str) -> tuple[DocumentMetadata, str]:
    """
    Извлекает и удаляет YAML frontmatter (--- ... ---) в самом начале документа.
    Возвращает кортеж (DocumentMetadata, markdown_without_frontmatter).
    """
    match = _FRONTMATTER_RE.match(md_text)
    if not match:
        return DocumentMetadata(), md_text

    body = match.group(1)
    # Убеждаемся, что блок действительно похож на YAML (есть key: и нет заголовков #)
    if not _YAML_KEY_RE.search(body) or _MARKDOWN_HEADING_RE.search(body):
        return DocumentMetadata(), md_text

    stripped_md = md_text[match.end():]
    try:
        parsed = yaml.safe_load(body)
    except yaml.YAMLError:
        return DocumentMetadata(), stripped_md

    if not isinstance(parsed, dict):
        return DocumentMetadata(), stripped_md

    lowered = {str(k).strip().lower(): v for k, v in parsed.items()}

    title = _normalize_scalar(lowered.get("title"))
    author = _normalize_scalar(lowered.get("author")) or _normalize_scalar(lowered.get("authors"))
    subject = _normalize_scalar(lowered.get("subject")) or _normalize_scalar(lowered.get("description"))
    keywords = _normalize_keywords(lowered.get("keywords"), lowered.get("tags"))
    date = _normalize_date(lowered.get("date"))

    metadata = DocumentMetadata(
        title=title,
        author=author,
        subject=subject,
        keywords=keywords,
        raw=parsed,
        date=date,
    )
    return metadata, stripped_md


def strip_yaml_frontmatter(md_text: str) -> str:
    """Удаляет YAML frontmatter (--- ... ---) в самом начале файла Obsidian."""
    _, body = parse_yaml_frontmatter(md_text)
    return body


def extract_first_h1(html_body: str) -> str | None:
    """Извлекает текстовое содержимое первого заголовка <h1> из HTML-фрагмента."""
    match = _FIRST_H1_RE.search(html_body)
    if not match:
        return None
    text = html_lib.unescape(re.sub(r"<[^>]+>", "", match.group(1)))
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def resolve_document_title(
    metadata: DocumentMetadata | None,
    html_body: str,
    fallback: str,
) -> str:
    """
    Определяет итоговое название документа по приоритету:
    YAML title -> первый заголовок H1 -> fallback (имя файла без расширения).
    """
    if metadata and metadata.title:
        return metadata.title
    first_h1 = extract_first_h1(html_body)
    if first_h1:
        return first_h1
    return fallback


def render_frontmatter_header(
    metadata: DocumentMetadata,
    *,
    fallback_title: str | None = None,
) -> str:
    """
    Рендерит шапку документа из метаданных YAML frontmatter в HTML.
    Использует <div class="frontmatter-title"> вместо <h1>, чтобы не влиять
    на extract_first_h1(), счётчик заголовков и PDF Outline.
    Возвращает пустую строку, если нет отображаемых полей.
    """
    title = metadata.title or (fallback_title.strip() if fallback_title else None)
    author = metadata.author
    date = metadata.date
    description = metadata.subject
    tags = metadata.keywords

    if not any((title, author, date, description, tags)):
        return ""

    parts: list[str] = ['<header class="frontmatter-header">']
    if title:
        parts.append(f'<div class="frontmatter-title">{html_lib.escape(title)}</div>')
    if author or date:
        meta_parts: list[str] = []
        if author:
            meta_parts.append(
                f'<span class="frontmatter-author">{html_lib.escape(author)}</span>'
            )
        if date:
            meta_parts.append(
                f'<span class="frontmatter-date">{html_lib.escape(date)}</span>'
            )
        parts.append(f'<div class="frontmatter-meta">{"".join(meta_parts)}</div>')
    if description:
        parts.append(
            f'<div class="frontmatter-description">{html_lib.escape(description)}</div>'
        )
    if tags:
        badges = "".join(
            f'<span class="frontmatter-tag">{html_lib.escape(tag)}</span>'
            for tag in tags
        )
        parts.append(f'<div class="frontmatter-tags">{badges}</div>')
    parts.append("</header>")
    return "\n".join(parts)
