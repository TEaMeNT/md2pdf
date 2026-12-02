from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Literal

from md_to_pdf.assets import asset_to_file_uri, ensure_asset
from md_to_pdf.pipeline.frontmatter import DocumentMetadata, resolve_document_title
from md_to_pdf.pipeline.postprocess import embed_images_as_base64
from md_to_pdf.pipeline.render_html import build_full_html, render_markdown_body
from md_to_pdf.renderers.browser_cdp import (
    BrowserCDPSession,
    PdfRenderOptions,
    render_html_to_pdf_cdp,
)
from md_to_pdf.renderers.browser_cli import (
    DEFAULT_RENDER_TIMEOUT_SECONDS,
    get_browser_path,
    render_html_to_pdf,
)
from md_to_pdf.renderers.pdf_postprocess import apply_pdf_metadata_file

RendererKind = Literal["cdp", "cli"]


@dataclass
class RenderedDocument:
    """Полный результат сборки Markdown-файла в автономный HTML до печати в PDF."""

    html: str
    has_mermaid: bool
    has_math: bool
    title: str
    metadata: DocumentMetadata = field(default_factory=DocumentMetadata)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ConversionResult:
    """Структурированный результат конвертации Markdown -> PDF."""

    input_path: Path
    output_path: Path
    browser_path: str
    has_mermaid: bool
    warnings: list[str] = field(default_factory=list)
    html: str = ""
    has_math: bool = False
    title: str = ""
    metadata: DocumentMetadata = field(default_factory=DocumentMetadata)
    renderer: str = "cdp"


def render_markdown_document(
    md_file_path: str | os.PathLike[str],
    *,
    offline: bool = False,
    assets_dir: str | os.PathLike[str] | None = None,
    use_local_assets: bool = True,
) -> RenderedDocument:
    """
    Читает Markdown-файл, извлекает YAML-метаданные, определяет has_math/has_mermaid,
    при необходимости подключает локальные офлайн-ассеты и собирает автономный HTML.
    """
    md_path_str = os.fspath(md_file_path)
    if not os.path.isfile(md_path_str):
        raise FileNotFoundError(f"Файл {md_path_str} не найден!")

    abs_md_path = os.path.abspath(md_path_str)
    base_dir = os.path.dirname(abs_md_path)

    with open(abs_md_path, "r", encoding="utf-8") as f:
        md_text = f.read()

    warnings: list[str] = []
    rendered = render_markdown_body(md_text)
    html_body = embed_images_as_base64(rendered.html, base_dir, warnings=warnings)
    title = resolve_document_title(
        rendered.metadata,
        html_body,
        fallback=Path(abs_md_path).stem,
    )

    mathjax_src: str | None = None
    mermaid_src: str | None = None
    if use_local_assets:
        if rendered.has_math:
            mathjax_path = ensure_asset("mathjax", offline=offline, assets_dir=assets_dir)
            mathjax_src = asset_to_file_uri(mathjax_path)
        if rendered.has_mermaid:
            mermaid_path = ensure_asset("mermaid", offline=offline, assets_dir=assets_dir)
            mermaid_src = asset_to_file_uri(mermaid_path)

    full_html = build_full_html(
        html_body,
        title=title,
        has_mermaid=rendered.has_mermaid,
        has_math=rendered.has_math,
        mathjax_src=mathjax_src,
        mermaid_src=mermaid_src,
        metadata=rendered.metadata,
    )

    return RenderedDocument(
        html=full_html,
        has_mermaid=rendered.has_mermaid,
        has_math=rendered.has_math,
        title=title,
        metadata=rendered.metadata,
        warnings=warnings,
    )


def render_markdown_file_to_html(
    md_file_path: str | os.PathLike[str],
    *,
    offline: bool = False,
    assets_dir: str | os.PathLike[str] | None = None,
    use_local_assets: bool = True,
) -> tuple[str, bool, list[str]]:
    """
    Обёртка обратной совместимости: читает Markdown-файл и собирает итоговый автономный HTML.
    Возвращает кортеж (full_html, has_mermaid, warnings).
    Для получения has_math, title и YAML-метаданных используйте render_markdown_document().
    """
    doc = render_markdown_document(
        md_file_path,
        offline=offline,
        assets_dir=assets_dir,
        use_local_assets=use_local_assets,
    )
    return doc.html, doc.has_mermaid, doc.warnings


def convert_md_to_pdf(
    md_file_path: str | os.PathLike[str],
    output_pdf_path: str | os.PathLike[str] | None = None,
    *,
    renderer: RendererKind = "cdp",
    offline: bool = False,
    display_header_footer: bool = True,
    header_title: bool = False,
    assets_dir: str | os.PathLike[str] | None = None,
    cdp_session: BrowserCDPSession | None = None,
    timeout: float = DEFAULT_RENDER_TIMEOUT_SECONDS,
) -> ConversionResult:
    """Конвертирует Markdown-файл в PDF и возвращает ConversionResult."""
    if renderer not in ("cdp", "cli"):
        raise ValueError(f"Неизвестный рендерер '{renderer}'. Используйте 'cdp' или 'cli'.")

    md_path_str = os.fspath(md_file_path)
    if not os.path.isfile(md_path_str):
        raise FileNotFoundError(f"Файл {md_path_str} не найден!")

    abs_md_path = os.path.abspath(md_path_str)
    if output_pdf_path is None:
        abs_pdf_path = os.path.splitext(abs_md_path)[0] + ".pdf"
    else:
        abs_pdf_path = os.path.abspath(os.fspath(output_pdf_path))

    browser_path = cdp_session.browser_path if cdp_session is not None else get_browser_path()
    if not browser_path:
        raise RuntimeError("Не найден браузер Edge или Chrome для генерации PDF.")

    print(f"Чтение файла: {abs_md_path}")
    doc = render_markdown_document(
        abs_md_path,
        offline=offline,
        assets_dir=assets_dir,
        use_local_assets=True,
    )

    if renderer == "cdp":
        options = PdfRenderOptions(
            display_header_footer=display_header_footer,
            header_title=doc.title if header_title else None,
            generate_document_outline=True,
            generate_tagged_pdf=True,
            offline=offline,
            timeout=timeout,
            title=doc.title,
            metadata=doc.metadata,
        )
        used_browser, _report = render_html_to_pdf_cdp(
            doc.html,
            abs_pdf_path,
            browser_path=browser_path,
            options=options,
            session=cdp_session,
        )
    else:
        used_browser = render_html_to_pdf(
            doc.html,
            abs_pdf_path,
            has_mermaid=doc.has_mermaid,
            browser_path=browser_path,
            timeout=timeout,
        )
        apply_pdf_metadata_file(
            abs_pdf_path,
            title=doc.title,
            metadata=doc.metadata,
            producer="md_to_pdf (Chromium CLI)",
        )

    return ConversionResult(
        input_path=Path(abs_md_path),
        output_path=Path(abs_pdf_path),
        browser_path=used_browser,
        has_mermaid=doc.has_mermaid,
        warnings=doc.warnings,
        html=doc.html,
        has_math=doc.has_math,
        title=doc.title,
        metadata=doc.metadata,
        renderer=renderer,
    )
