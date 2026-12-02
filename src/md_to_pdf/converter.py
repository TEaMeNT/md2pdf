from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any, Literal

from md_to_pdf.assets import asset_to_file_uri, ensure_asset
from md_to_pdf.config import ConversionConfig
from md_to_pdf.pipeline.frontmatter import DocumentMetadata, resolve_document_title
from md_to_pdf.pipeline.postprocess import build_vault_file_index, embed_images_as_base64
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
from md_to_pdf.styles import DEFAULT_PAGE_SIZE, DEFAULT_THEME

RendererKind = Literal["cdp", "cli", "html"]
_UNSET: Any = object()


def _pick(explicit: Any, cfg: ConversionConfig | None, attr: str, default: Any) -> Any:
    if explicit is not _UNSET and explicit is not None:
        return explicit
    if cfg is not None:
        return getattr(cfg, attr)
    return default


def _resolve_custom_css(
    explicit_custom_css: str | None,
    cfg: ConversionConfig | None,
) -> str | None:
    if explicit_custom_css is not None:
        return explicit_custom_css
    if cfg is None:
        return None
    if cfg.custom_css is not None:
        return cfg.custom_css
    if cfg.custom_css_path is not None and Path(cfg.custom_css_path).is_file():
        return Path(cfg.custom_css_path).read_text(encoding="utf-8")
    return None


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
    config: ConversionConfig | None = None,
    offline: bool | None = None,
    assets_dir: str | os.PathLike[str] | None = None,
    use_local_assets: bool = True,
    theme: str | None = None,
    page_size: str | None = None,
    landscape: bool | None = None,
    margin: str | None = None,
    custom_css: str | None = None,
    auto_toc: bool | None = None,
    show_frontmatter_header: bool | None = None,
    vault_root: str | os.PathLike[str] | None = None,
    vault_index: dict[str, list[Path]] | None = None,
    embed_notes: bool | None = None,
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

    resolved_offline = bool(_pick(offline, config, "offline", False))
    resolved_assets_dir = _pick(assets_dir, config, "assets_dir", None)
    resolved_theme = str(_pick(theme, config, "theme", DEFAULT_THEME))
    resolved_page_size = str(_pick(page_size, config, "page_size", DEFAULT_PAGE_SIZE))
    resolved_landscape = bool(_pick(landscape, config, "landscape", False))
    resolved_margin = _pick(margin, config, "margin", None)
    resolved_custom_css = _resolve_custom_css(custom_css, config)
    resolved_auto_toc = bool(_pick(auto_toc, config, "auto_toc", False))
    resolved_fm_header = bool(
        _pick(show_frontmatter_header, config, "show_frontmatter_header", False)
    )
    resolved_vault_root = _pick(vault_root, config, "vault_root", None)
    resolved_embed_notes = bool(_pick(embed_notes, config, "embed_notes", False))

    resolved_vault_index = vault_index
    if resolved_vault_index is None and resolved_vault_root is not None:
        vault_path = Path(resolved_vault_root)
        if vault_path.is_dir():
            resolved_vault_index = build_vault_file_index(vault_path)

    with open(abs_md_path, "r", encoding="utf-8") as f:
        md_text = f.read()

    warnings: list[str] = []
    rendered = render_markdown_body(
        md_text,
        source_path=abs_md_path,
        base_dir=base_dir,
        vault_root=resolved_vault_root,
        vault_index=resolved_vault_index,
        embed_notes=resolved_embed_notes,
        auto_toc=resolved_auto_toc,
        show_frontmatter_header=resolved_fm_header,
        warnings=warnings,
    )
    html_body = embed_images_as_base64(
        rendered.html,
        base_dir,
        warnings=warnings,
        vault_root=resolved_vault_root,
        vault_index=resolved_vault_index,
    )
    title = resolve_document_title(
        rendered.metadata,
        html_body,
        fallback=Path(abs_md_path).stem,
    )

    mathjax_src: str | None = None
    mermaid_src: str | None = None
    if use_local_assets:
        if rendered.has_math:
            mathjax_path = ensure_asset(
                "mathjax",
                offline=resolved_offline,
                assets_dir=resolved_assets_dir,
            )
            mathjax_src = asset_to_file_uri(mathjax_path)
        if rendered.has_mermaid:
            mermaid_path = ensure_asset(
                "mermaid",
                offline=resolved_offline,
                assets_dir=resolved_assets_dir,
            )
            mermaid_src = asset_to_file_uri(mermaid_path)

    full_html = build_full_html(
        html_body,
        title=title,
        has_mermaid=rendered.has_mermaid,
        has_math=rendered.has_math,
        mathjax_src=mathjax_src,
        mermaid_src=mermaid_src,
        metadata=rendered.metadata,
        theme=resolved_theme,
        page_size=resolved_page_size,
        landscape=resolved_landscape,
        margin=resolved_margin,
        custom_css=resolved_custom_css,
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
    config: ConversionConfig | None = None,
    renderer: RendererKind | None = None,
    offline: bool | None = None,
    display_header_footer: bool | None = None,
    header_title: bool | None = None,
    assets_dir: str | os.PathLike[str] | None = None,
    cdp_session: BrowserCDPSession | None = None,
    timeout: float | None = None,
    theme: str | None = None,
    page_size: str | None = None,
    landscape: bool | None = None,
    margin: str | None = None,
    custom_css: str | None = None,
    auto_toc: bool | None = None,
    show_frontmatter_header: bool | None = None,
    vault_root: str | os.PathLike[str] | None = None,
    vault_index: dict[str, list[Path]] | None = None,
    embed_notes: bool | None = None,
    keep_html: bool | None = None,
    html_only: bool | None = None,
) -> ConversionResult:
    """Конвертирует Markdown-файл в PDF (или HTML при html_only=True) и возвращает ConversionResult."""
    resolved_renderer = str(_pick(renderer, config, "renderer", "cdp"))
    if resolved_renderer not in ("cdp", "cli"):
        raise ValueError(
            f"Неизвестный рендерер '{resolved_renderer}'. Используйте 'cdp' или 'cli'."
        )

    resolved_offline = bool(_pick(offline, config, "offline", False))
    resolved_header_footer = bool(_pick(display_header_footer, config, "display_header_footer", True))
    resolved_header_title = bool(_pick(header_title, config, "header_title", False))
    resolved_assets_dir = _pick(assets_dir, config, "assets_dir", None)
    resolved_timeout = float(_pick(timeout, config, "timeout", DEFAULT_RENDER_TIMEOUT_SECONDS))
    resolved_theme = str(_pick(theme, config, "theme", DEFAULT_THEME))
    resolved_keep_html = bool(_pick(keep_html, config, "keep_html", False))
    resolved_html_only = bool(_pick(html_only, config, "html_only", False))

    md_path_str = os.fspath(md_file_path)
    if not os.path.isfile(md_path_str):
        raise FileNotFoundError(f"Файл {md_path_str} не найден!")

    abs_md_path = os.path.abspath(md_path_str)
    if output_pdf_path is None:
        default_ext = ".html" if resolved_html_only else ".pdf"
        abs_out_path = os.path.splitext(abs_md_path)[0] + default_ext
    else:
        abs_out_path = os.path.abspath(os.fspath(output_pdf_path))

    print(f"Чтение файла: {abs_md_path}")
    doc = render_markdown_document(
        abs_md_path,
        config=config,
        offline=resolved_offline,
        assets_dir=resolved_assets_dir,
        use_local_assets=True,
        theme=resolved_theme,
        page_size=page_size,
        landscape=landscape,
        margin=margin,
        custom_css=custom_css,
        auto_toc=auto_toc,
        show_frontmatter_header=show_frontmatter_header,
        vault_root=vault_root,
        vault_index=vault_index,
        embed_notes=embed_notes,
    )

    if resolved_html_only:
        out_path_obj = Path(abs_out_path)
        out_path_obj.parent.mkdir(parents=True, exist_ok=True)
        out_path_obj.write_text(doc.html, encoding="utf-8")
        return ConversionResult(
            input_path=Path(abs_md_path),
            output_path=out_path_obj,
            browser_path="",
            has_mermaid=doc.has_mermaid,
            warnings=doc.warnings,
            html=doc.html,
            has_math=doc.has_math,
            title=doc.title,
            metadata=doc.metadata,
            renderer="html",
        )

    browser_path = cdp_session.browser_path if cdp_session is not None else get_browser_path()
    if not browser_path:
        raise RuntimeError("Не найден браузер Edge или Chrome для генерации PDF.")

    if resolved_renderer == "cdp":
        options = PdfRenderOptions(
            display_header_footer=resolved_header_footer,
            header_title=doc.title if resolved_header_title else None,
            generate_document_outline=True,
            generate_tagged_pdf=True,
            offline=resolved_offline,
            timeout=resolved_timeout,
            title=doc.title,
            metadata=doc.metadata,
            theme=resolved_theme,
        )
        used_browser, _report = render_html_to_pdf_cdp(
            doc.html,
            abs_out_path,
            browser_path=browser_path,
            options=options,
            session=cdp_session,
        )
    else:
        used_browser = render_html_to_pdf(
            doc.html,
            abs_out_path,
            has_mermaid=doc.has_mermaid,
            browser_path=browser_path,
            timeout=resolved_timeout,
        )
        apply_pdf_metadata_file(
            abs_out_path,
            title=doc.title,
            metadata=doc.metadata,
            producer="md_to_pdf (Chromium CLI)",
        )

    if resolved_keep_html:
        html_sidecar = Path(abs_out_path).with_suffix(".html")
        html_sidecar.parent.mkdir(parents=True, exist_ok=True)
        html_sidecar.write_text(doc.html, encoding="utf-8")

    return ConversionResult(
        input_path=Path(abs_md_path),
        output_path=Path(abs_out_path),
        browser_path=used_browser,
        has_mermaid=doc.has_mermaid,
        warnings=doc.warnings,
        html=doc.html,
        has_math=doc.has_math,
        title=doc.title,
        metadata=doc.metadata,
        renderer=resolved_renderer,
    )
