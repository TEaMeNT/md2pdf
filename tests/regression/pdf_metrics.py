from __future__ import annotations

import hashlib
import html as html_lib
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader

UNEXPANDED_TOKEN_RE = re.compile(
    r"XQ[A-Za-z0-9]*(?:MERMAIDBLOCK|CODEBLOCK|MATHDISPLAY|MATHINLINE|CALLOUTBLOCK)\d+X"
)
RAW_MERMAID_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("graph TD", re.compile(r"\bgraph\s+TD\b")),
    ("graph LR", re.compile(r"\bgraph\s+LR\b")),
    ("flowchart TD", re.compile(r"\bflowchart\s+TD\b")),
    ("flowchart LR", re.compile(r"\bflowchart\s+LR\b")),
    ("sequenceDiagram", re.compile(r"\bsequenceDiagram\b")),
)
_LOCAL_ASSET_URI_RE = re.compile(
    r'file:///[^"\'\s]+/(mathjax/[^"\'\s]+|mermaid/[^"\'\s]+)'
)


def extract_headings_from_html(full_html: str) -> list[str]:
    """Извлекает текстовые заголовки H1..H6 из HTML-документа."""
    body_match = re.search(r"<body\b[^>]*>([\s\S]*?)</body>", full_html, flags=re.IGNORECASE)
    body = body_match.group(1) if body_match else full_html
    headings: list[str] = []
    for _level, inner in re.findall(r"<h([1-6])[^>]*>([\s\S]*?)</h\1>", body, flags=re.IGNORECASE):
        text = html_lib.unescape(re.sub(r"<[^>]+>", "", inner))
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            headings.append(text)
    return headings


def normalize_html_for_hash(full_html: str) -> str:
    """Нормализует машинозависимые абсолютные file:///-пути к локальному кешу ассетов перед хешированием."""
    return _LOCAL_ASSET_URI_RE.sub(r"file://<ASSETS>/\1", full_html)


def extract_html_metrics(full_html: str, image_warnings: list[str] | None = None) -> dict[str, Any]:
    """Извлекает структурные метрики и инварианты из сгенерированного HTML."""
    body_match = re.search(r"<body\b[^>]*>([\s\S]*?)</body>", full_html, flags=re.IGNORECASE)
    body = body_match.group(1) if body_match else full_html
    headings = extract_headings_from_html(full_html)
    normalized_html = normalize_html_for_hash(full_html)
    return {
        "html_sha256": hashlib.sha256(normalized_html.encode("utf-8")).hexdigest(),
        "headings_count": len(headings),
        "headings": headings,
        "callouts_count": len(re.findall(r'class="callout ', body)),
        "mermaid_blocks_count": len(re.findall(r'class="mermaid"', body)),
        "has_mermaid_script": "mermaid.min.js" in full_html,
        "has_math_script": "MathJax-script" in full_html,
        "has_external_cdn": "cdn.jsdelivr.net" in full_html,
        "has_ready_hook": "window.__MD2PDF_READY__" in full_html,
        "math_display_count": len(re.findall(r'class="math-display"', body)),
        "math_inline_count": len(re.findall(r'class="math-inline"', body)),
        "base64_images_count": len(re.findall(r"data:image/", body)),
        "unexpanded_tokens": UNEXPANDED_TOKEN_RE.findall(body),
        "image_warnings_count": len(image_warnings or []),
    }


def _flatten_outline_titles(outline_items: list[Any]) -> list[str]:
    titles: list[str] = []
    for item in outline_items:
        if isinstance(item, list):
            titles.extend(_flatten_outline_titles(item))
        else:
            title = getattr(item, "title", None)
            if title is None and isinstance(item, dict):
                title = item.get("/Title")
            if title:
                titles.append(re.sub(r"\s+", " ", str(title)).strip())
    return titles


def extract_pdf_outline_titles(reader: PdfReader) -> list[str]:
    """Извлекает плоский список названий всех закладок PDF (Outline) в порядке обхода."""
    try:
        outline = reader.outline
    except Exception:
        return []
    if not outline:
        return []
    return _flatten_outline_titles(outline)


def extract_pdf_metadata(reader: PdfReader) -> dict[str, str | None]:
    """Извлекает основные метаданные PDF (/Title, /Author, /Subject, /Keywords)."""
    meta = reader.metadata or {}

    def _get(key: str) -> str | None:
        val = meta.get(key)
        if val is None:
            return None
        text = str(val).strip()
        return text or None

    return {
        "title": _get("/Title"),
        "author": _get("/Author"),
        "subject": _get("/Subject"),
        "keywords": _get("/Keywords"),
    }


def extract_pdf_metrics(
    pdf_path: str | Path,
    expected_headings: list[str] | None = None,
) -> dict[str, Any]:
    """Извлекает метрики и проверки целостности из PDF-файла с помощью pypdf."""
    reader = PdfReader(str(pdf_path))
    page_count = len(reader.pages)

    link_annotations_total = 0
    internal_link_annotations = 0
    external_link_annotations = 0
    text_parts: list[str] = []
    pages_with_footer_counter = 0

    for idx, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text() or ""
        text_parts.append(page_text)
        if f"{idx} / {page_count}" in page_text:
            pages_with_footer_counter += 1

        annots = page.get("/Annots") or []
        for annot_ref in annots:
            annot = annot_ref.get_object()
            if annot.get("/Subtype") != "/Link":
                continue
            link_annotations_total += 1
            action = annot.get("/A")
            if action is not None:
                action = action.get_object()
            if "/Dest" in annot:
                internal_link_annotations += 1
            elif action is not None and (action.get("/S") == "/GoTo" or "/D" in action):
                internal_link_annotations += 1
            elif action is not None and "/URI" in action:
                external_link_annotations += 1

    full_text = "\n".join(text_parts)
    compact_text = re.sub(r"\s+", "", full_text)

    unexpanded_tokens = UNEXPANDED_TOKEN_RE.findall(full_text)
    raw_display_math_count = full_text.count("$$")
    raw_mermaid_markers = [
        label for label, pattern in RAW_MERMAID_PATTERNS if pattern.search(full_text)
    ]

    missing_headings: list[str] = []
    if expected_headings:
        for heading in expected_headings:
            compact_heading = re.sub(r"\s+", "", heading)
            if compact_heading and compact_heading not in compact_text:
                missing_headings.append(heading)

    outline_titles = extract_pdf_outline_titles(reader)
    metadata = extract_pdf_metadata(reader)

    return {
        "page_count": page_count,
        "link_annotations_total": link_annotations_total,
        "internal_link_annotations": internal_link_annotations,
        "external_link_annotations": external_link_annotations,
        "unexpanded_tokens": unexpanded_tokens,
        "raw_display_math_count": raw_display_math_count,
        "raw_mermaid_markers": raw_mermaid_markers,
        "missing_headings": missing_headings,
        "outline_count": len(outline_titles),
        "outline_titles": outline_titles,
        "metadata": metadata,
        "has_page_numbers": page_count > 0 and pages_with_footer_counter == page_count,
    }
