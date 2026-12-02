"""Тонкая обёртка обратной совместимости для запуска `python md_to_pdf.py input.md [output.pdf]`."""

from pathlib import Path
import sys

_SRC_DIR = Path(__file__).resolve().parent / "src"
_PKG_DIR = _SRC_DIR / "md_to_pdf"

if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

# Если скрипт импортирован из корня репозитория как модуль `md_to_pdf`,
# делегируем поиск подмодулей реальному пакету `src/md_to_pdf/`.
if __name__ == "md_to_pdf":
    __path__ = [str(_PKG_DIR)]
    __package__ = "md_to_pdf"

from md_to_pdf.assets import download_all_assets, ensure_asset, get_assets_dir
from md_to_pdf.cli import main
from md_to_pdf.converter import (
    ConversionResult,
    RenderedDocument,
    convert_md_to_pdf,
    render_markdown_document,
    render_markdown_file_to_html,
)
from md_to_pdf.pipeline import (
    CALLOUT_ICONS,
    CALLOUT_TYPES,
    DocumentMetadata,
    RenderedHtml,
    TokenVault,
    convert_obsidian_inline,
    embed_images_as_base64,
    extract_obsidian_callouts,
    fix_loose_lists,
    fix_nested_list_indent,
    gfm_slugify,
    parse_yaml_frontmatter,
    protect_math_and_render,
    render_markdown_body,
    resolve_document_title,
    smart_anchor_link_fix,
    strip_yaml_frontmatter,
    unescape_table_code_pipes,
    unquote_internal_links,
)
from md_to_pdf.renderers import (
    BrowserCDPSession,
    PdfRenderOptions,
    get_browser_path,
    path_to_file_uri,
)

__all__ = [
    "BrowserCDPSession",
    "CALLOUT_ICONS",
    "CALLOUT_TYPES",
    "ConversionResult",
    "DocumentMetadata",
    "PdfRenderOptions",
    "RenderedDocument",
    "RenderedHtml",
    "TokenVault",
    "convert_md_to_pdf",
    "convert_obsidian_inline",
    "download_all_assets",
    "embed_images_as_base64",
    "ensure_asset",
    "extract_obsidian_callouts",
    "fix_loose_lists",
    "fix_nested_list_indent",
    "get_assets_dir",
    "get_browser_path",
    "gfm_slugify",
    "main",
    "parse_yaml_frontmatter",
    "path_to_file_uri",
    "protect_math_and_render",
    "render_markdown_body",
    "render_markdown_document",
    "render_markdown_file_to_html",
    "resolve_document_title",
    "smart_anchor_link_fix",
    "strip_yaml_frontmatter",
    "unescape_table_code_pipes",
    "unquote_internal_links",
]

if __name__ == "__main__":
    raise SystemExit(main())
