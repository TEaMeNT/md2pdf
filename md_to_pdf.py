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
from md_to_pdf.config import (
    ConversionConfig,
    extract_frontmatter_pdf_overrides,
    find_config_file,
    load_toml_config,
    resolve_conversion_config,
)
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
    build_vault_file_index,
    convert_obsidian_inline,
    convert_task_lists,
    embed_images_as_base64,
    extract_obsidian_callouts,
    fix_loose_lists,
    fix_nested_list_indent,
    gfm_slugify,
    insert_auto_toc,
    parse_yaml_frontmatter,
    protect_math_and_render,
    render_callout,
    render_frontmatter_header,
    render_markdown_body,
    resolve_document_title,
    resolve_note_transclusions,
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
from md_to_pdf.styles import (
    AVAILABLE_PAGE_SIZES,
    AVAILABLE_THEMES,
    get_theme_css,
)

__all__ = [
    "AVAILABLE_PAGE_SIZES",
    "AVAILABLE_THEMES",
    "BrowserCDPSession",
    "CALLOUT_ICONS",
    "CALLOUT_TYPES",
    "ConversionConfig",
    "ConversionResult",
    "DocumentMetadata",
    "PdfRenderOptions",
    "RenderedDocument",
    "RenderedHtml",
    "TokenVault",
    "build_vault_file_index",
    "convert_md_to_pdf",
    "convert_obsidian_inline",
    "convert_task_lists",
    "download_all_assets",
    "embed_images_as_base64",
    "ensure_asset",
    "extract_frontmatter_pdf_overrides",
    "extract_obsidian_callouts",
    "find_config_file",
    "fix_loose_lists",
    "fix_nested_list_indent",
    "get_assets_dir",
    "get_browser_path",
    "get_theme_css",
    "gfm_slugify",
    "insert_auto_toc",
    "load_toml_config",
    "main",
    "parse_yaml_frontmatter",
    "path_to_file_uri",
    "protect_math_and_render",
    "render_callout",
    "render_frontmatter_header",
    "render_markdown_body",
    "render_markdown_document",
    "render_markdown_file_to_html",
    "resolve_conversion_config",
    "resolve_document_title",
    "resolve_note_transclusions",
    "smart_anchor_link_fix",
    "strip_yaml_frontmatter",
    "unescape_table_code_pipes",
    "unquote_internal_links",
]

if __name__ == "__main__":
    raise SystemExit(main())
