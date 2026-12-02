from __future__ import annotations

import re
from dataclasses import dataclass

from pygments.styles import get_all_styles

from md_to_pdf.styles.default import DOCUMENT_CSS_TEMPLATE, get_pygments_css

AVAILABLE_THEMES: tuple[str, ...] = ("github", "academic", "compact", "dark")
AVAILABLE_PAGE_SIZES: tuple[str, ...] = ("A4", "Letter", "A5")

DEFAULT_THEME: str = "github"
DEFAULT_PAGE_SIZE: str = "A4"
DEFAULT_MARGIN: str = "20mm 15mm 20mm 15mm"

_PAGE_SIZE_MAP: dict[str, str] = {
    "a4": "A4",
    "letter": "Letter",
    "a5": "A5",
}

THEME_DEFAULT_MARGINS: dict[str, str] = {
    "github": "20mm 15mm 20mm 15mm",
    "academic": "22mm 20mm 22mm 20mm",
    "compact": "12mm 10mm 12mm 10mm",
    "dark": "20mm 15mm 20mm 15mm",
}


def _resolve_dark_pygments_style() -> str:
    """Выбирает доступный тёмный стиль Pygments (приоритет у github-dark)."""
    installed = set(get_all_styles())
    return "github-dark" if "github-dark" in installed else "monokai"


THEME_PYGMENTS_STYLES: dict[str, str] = {
    "github": "friendly",
    "academic": "friendly",
    "compact": "friendly",
    "dark": _resolve_dark_pygments_style(),
}

THEME_HEADER_FOOTER_COLORS: dict[str, tuple[str, str]] = {
    "github": ("#8c959f", "#6e7781"),
    "academic": ("#8c959f", "#6e7781"),
    "compact": ("#8c959f", "#6e7781"),
    "dark": ("#8b949e", "#8b949e"),
}

_PAGE_BLOCK_RE = re.compile(r"        @page \{\n.*?\n        \}", re.DOTALL)

_SCROLLBAR_HIDE_CSS = """        /* КАТЕГОРИЧЕСКИ ОТКЛЮЧАЕМ ПОЛОСЫ ПРОКРУТКИ В PDF */
        ::-webkit-scrollbar {
            display: none !important;
            width: 0 !important;
            height: 0 !important;
        }

        * {
            scrollbar-width: none !important;
            -ms-overflow-style: none !important;
        }"""

_MATH_BASE_CSS = """        /* Математические формулы: автоматическое масштабирование под страницу БЕЗ скроллбаров */
        .math-display {
            text-align: center;
            margin: 14px 0;
            max-width: 100% !important;
            overflow: visible !important;
            page-break-inside: avoid;
            break-inside: avoid;
        }

        .math-display mjx-container[jax="SVG"] {
            max-width: 100% !important;
            overflow: visible !important;
            margin: 8px 0 !important;
            outline: none;
        }

        .math-display mjx-container[jax="SVG"] > svg {
            max-width: 100% !important;
            height: auto !important;
            display: inline-block;
        }

        .math-inline {
            display: inline;
        }

        .math-inline mjx-container[jax="SVG"] > svg {
            max-width: 100% !important;
            height: auto !important;
        }"""

_LIGHT_CODE_ACCENTS_CSS = """        /* Дополнительные акценты для подсветки кода */
        .codehilite .k  { color: #0000aa; font-weight: bold; }
        .codehilite .kn { color: #0000aa; font-weight: bold; }
        .codehilite .nf { color: #0066bb; font-weight: bold; }
        .codehilite .s, .codehilite .s1, .codehilite .s2 { color: #ba2121; }
        .codehilite .c, .codehilite .c1 { color: #008800; font-style: italic; }
        .codehilite .mi, .codehilite .mf { color: #009999; font-weight: bold; }
        .codehilite .nb { color: #0086b3; }
        .codehilite .o  { color: #666666; }"""

_LIGHT_CALLOUT_VARIANTS_CSS = """        .callout-info      { border-color: #d0e1fd; border-left-color: #0969da; background-color: #f4f8ff; }
        .callout-info      > .callout-title { color: #0550ae; background-color: #e8f2ff; }

        .callout-tip       { border-color: #ccead4; border-left-color: #1a7f37; background-color: #f3fbf5; }
        .callout-tip       > .callout-title { color: #116329; background-color: #e4f7ea; }

        .callout-important { border-color: #dfd2fb; border-left-color: #8250df; background-color: #f8f5ff; }
        .callout-important > .callout-title { color: #6639ba; background-color: #efe8ff; }

        .callout-warning   { border-color: #f5df9c; border-left-color: #bf8700; background-color: #fffbf0; }
        .callout-warning   > .callout-title { color: #9a6700; background-color: #fff3cf; }

        .callout-danger    { border-color: #f7c6c9; border-left-color: #cf222e; background-color: #fff5f5; }
        .callout-danger    > .callout-title { color: #a40e26; background-color: #ffe6e8; }

        .callout-faq       { border-color: #c2e7f0; border-left-color: #0e7490; background-color: #f2fbfd; }
        .callout-faq       > .callout-title { color: #155e75; background-color: #e1f5fa; }

        .callout-example   { border-color: #d4d2fc; border-left-color: #4f46e5; background-color: #f5f5ff; }
        .callout-example   > .callout-title { color: #3730a3; background-color: #eae9fe; }

        .callout-quote     { border-color: #d8dee4; border-left-color: #6e7781; background-color: #f6f8fa; }
        .callout-quote     > .callout-title { color: #57606a; background-color: #eaeef2; }"""

_DARK_CALLOUT_VARIANTS_CSS = """        .callout-info      { border-color: #1f3a5f; border-left-color: #58a6ff; background-color: #101d2e; }
        .callout-info      > .callout-title { color: #79c0ff; background-color: #15263d; }

        .callout-tip       { border-color: #1f4429; border-left-color: #3fb950; background-color: #102116; }
        .callout-tip       > .callout-title { color: #56d364; background-color: #142b1c; }

        .callout-important { border-color: #3b2a5e; border-left-color: #a371f7; background-color: #1a1429; }
        .callout-important > .callout-title { color: #d2a8ff; background-color: #231a38; }

        .callout-warning   { border-color: #4d3808; border-left-color: #d29922; background-color: #211a0c; }
        .callout-warning   > .callout-title { color: #e3b341; background-color: #2c220e; }

        .callout-danger    { border-color: #5c1f24; border-left-color: #f85149; background-color: #251214; }
        .callout-danger    > .callout-title { color: #ffa198; background-color: #331619; }

        .callout-faq       { border-color: #164854; border-left-color: #39c5cf; background-color: #0e2126; }
        .callout-faq       > .callout-title { color: #56d4dd; background-color: #132c33; }

        .callout-example   { border-color: #2e2c6b; border-left-color: #818cf8; background-color: #15162b; }
        .callout-example   > .callout-title { color: #a5b4fc; background-color: #1d1e3b; }

        .callout-quote     { border-color: #30363d; border-left-color: #8b949e; background-color: #161b22; }
        .callout-quote     > .callout-title { color: #b1bac4; background-color: #21262d; }"""


@dataclass(frozen=True)
class _ExtendedPalette:
    muted_text: str
    checkbox_checked: str
    checkbox_unchecked: str
    border: str
    surface: str
    title_text: str
    accent: str
    description_text: str
    tag_bg: str
    tag_text: str
    tag_border: str
    compact: bool = False
    serif: bool = False


_EXTENDED_PALETTES: dict[str, _ExtendedPalette] = {
    "github": _ExtendedPalette(
        muted_text="#57606a",
        checkbox_checked="#1a7f37",
        checkbox_unchecked="#6e7781",
        border="#d0d7de",
        surface="#f6f8fa",
        title_text="#1a1f2c",
        accent="#0969da",
        description_text="#4b5563",
        tag_bg="#eaeef2",
        tag_text="#24292e",
        tag_border="#d0d7de",
    ),
    "academic": _ExtendedPalette(
        muted_text="#4b5563",
        checkbox_checked="#1f2937",
        checkbox_unchecked="#6b7280",
        border="#d1d5db",
        surface="#f9fafb",
        title_text="#111827",
        accent="#1f2937",
        description_text="#374151",
        tag_bg="#f3f4f6",
        tag_text="#1f2937",
        tag_border="#d1d5db",
        serif=True,
    ),
    "compact": _ExtendedPalette(
        muted_text="#57606a",
        checkbox_checked="#1a7f37",
        checkbox_unchecked="#6e7781",
        border="#d0d7de",
        surface="#f6f8fa",
        title_text="#1a1f2c",
        accent="#0969da",
        description_text="#4b5563",
        tag_bg="#eaeef2",
        tag_text="#24292e",
        tag_border="#d0d7de",
        compact=True,
    ),
    "dark": _ExtendedPalette(
        muted_text="#8b949e",
        checkbox_checked="#3fb950",
        checkbox_unchecked="#8b949e",
        border="#30363d",
        surface="#161b22",
        title_text="#f0f6fc",
        accent="#58a6ff",
        description_text="#b1bac4",
        tag_bg="#21262d",
        tag_text="#e6edf3",
        tag_border="#30363d",
    ),
}


def normalize_theme(theme: str) -> str:
    """Валидирует и нормализует имя темы (без учёта регистра)."""
    if not isinstance(theme, str):
        raise ValueError(
            f"Некорректный тип темы: {type(theme).__name__}. "
            f"Доступные темы: {', '.join(AVAILABLE_THEMES)}"
        )
    normalized = theme.strip().lower()
    if normalized not in AVAILABLE_THEMES:
        raise ValueError(
            f"Неизвестная тема оформления: {theme!r}. "
            f"Доступные темы: {', '.join(AVAILABLE_THEMES)}"
        )
    return normalized


def normalize_page_size(page_size: str) -> str:
    """Валидирует и нормализует размер страницы (A4, Letter, A5)."""
    if not isinstance(page_size, str):
        raise ValueError(
            f"Некорректный тип размера страницы: {type(page_size).__name__}. "
            f"Доступные размеры: {', '.join(AVAILABLE_PAGE_SIZES)}"
        )
    normalized = _PAGE_SIZE_MAP.get(page_size.strip().lower())
    if normalized is None:
        raise ValueError(
            f"Неподдерживаемый размер страницы: {page_size!r}. "
            f"Доступные размеры: {', '.join(AVAILABLE_PAGE_SIZES)}"
        )
    return normalized


def get_theme_header_footer_colors(theme: str = DEFAULT_THEME) -> tuple[str, str]:
    """Возвращает цвета (header_color, footer_color) для колонтитулов выбранной темы."""
    normalized_theme = normalize_theme(theme)
    return THEME_HEADER_FOOTER_COLORS[normalized_theme]


def _build_page_rule(
    page_size: str,
    *,
    landscape: bool = False,
    margin: str = DEFAULT_MARGIN,
    background_color: str | None = None,
) -> str:
    size_value = f"{page_size} landscape" if landscape else page_size
    lines = [
        "        @page {",
        f"            size: {size_value};",
        f"            margin: {margin};",
    ]
    if background_color is not None:
        lines.append(f"            background-color: {background_color};")
    lines.append("        }")
    return "\n".join(lines)


def _build_extended_css(theme: str) -> str:
    """Формирует CSS для расширенных элементов печати (task lists, del, сноски, TOC, frontmatter)."""
    p = _EXTENDED_PALETTES[theme]
    toc_margin = "10px 0 14px 0" if p.compact else "16px 0 22px 0"
    toc_padding = "8px 12px" if p.compact else "12px 16px"
    fm_margin = "0 0 12px 0" if p.compact else "0 0 20px 0"
    fm_padding = "10px 12px" if p.compact else "14px 18px"
    fm_title_size = "14pt" if p.compact else "18pt"
    fm_meta_size = "8.5pt" if p.compact else "9.5pt"
    fm_desc_size = "9pt" if p.compact else "10pt"
    fn_margin_top = "16px" if p.compact else "24px"
    fn_font_size = "8.5pt" if p.compact else "9pt"
    fn_line_height = "1.4" if p.serif else "1.45"

    return f"""
        /* Расширенные печатные стили: task-листы, del, сноски, оглавление, frontmatter */
        ul.task-list {{
            list-style: none;
            padding-left: 1.4em;
        }}

        .task-list-item {{
            list-style: none;
            position: relative;
        }}

        .task-checkbox {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 1em;
            height: 1em;
            margin-right: 0.45em;
            vertical-align: -0.15em;
            color: {p.checkbox_unchecked};
            flex-shrink: 0;
        }}

        .task-checkbox svg {{
            width: 100%;
            height: 100%;
            display: block;
        }}

        .task-list-item-checked {{
            color: {p.muted_text};
        }}

        .task-list-item-checked > .task-checkbox {{
            color: {p.checkbox_checked};
        }}

        del {{
            text-decoration: line-through;
            color: {p.muted_text};
        }}

        .footnote {{
            margin-top: {fn_margin_top};
            padding-top: 10px;
            border-top: 1px solid {p.border};
            font-size: {fn_font_size};
            line-height: {fn_line_height};
            color: {p.muted_text};
            text-align: left;
        }}

        .footnote > hr {{
            display: none;
        }}

        .footnote ol {{
            padding-left: 1.5em;
            margin-bottom: 0;
        }}

        .footnote li {{
            margin-bottom: 4px;
        }}

        .footnote-ref {{
            font-size: 0.78em;
            vertical-align: super;
            line-height: 0;
            text-decoration: none;
            padding: 0 2px;
            font-weight: 600;
        }}

        .footnote-backref {{
            text-decoration: none;
            margin-left: 4px;
            font-size: 0.9em;
        }}

        .auto-toc {{
            margin: {toc_margin};
            padding: {toc_padding};
            border: 1px solid {p.border};
            border-radius: 6px;
            background-color: {p.surface};
            text-align: left;
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .auto-toc-title {{
            font-weight: 600;
            font-size: 10.5pt;
            margin-bottom: 8px;
            padding-bottom: 4px;
            border-bottom: 1px solid {p.border};
            color: {p.title_text};
        }}

        .auto-toc ul {{
            list-style: none;
            margin: 4px 0 0 0;
            padding-left: 18px;
        }}

        .auto-toc > ul {{
            padding-left: 0;
            margin-top: 0;
        }}

        .auto-toc li {{
            margin: 3px 0;
        }}

        .auto-toc a {{
            text-decoration: none;
        }}

        .frontmatter-header {{
            margin: {fm_margin};
            padding: {fm_padding};
            border: 1px solid {p.border};
            border-left: 4px solid {p.accent};
            border-radius: 6px;
            background-color: {p.surface};
            text-align: left;
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .frontmatter-title {{
            font-size: {fm_title_size};
            font-weight: 700;
            color: {p.title_text};
            line-height: 1.25;
            margin-bottom: 6px;
        }}

        .frontmatter-meta {{
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            font-size: {fm_meta_size};
            color: {p.muted_text};
            margin-bottom: 4px;
        }}

        .frontmatter-author {{
            font-weight: 600;
        }}

        .frontmatter-date {{
            font-style: normal;
        }}

        .frontmatter-description {{
            font-size: {fm_desc_size};
            color: {p.description_text};
            margin-top: 6px;
            line-height: 1.45;
        }}

        .frontmatter-tags {{
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin-top: 8px;
        }}

        .frontmatter-tag {{
            display: inline-block;
            padding: 2px 8px;
            font-size: 8.5pt;
            font-weight: 500;
            border-radius: 12px;
            background-color: {p.tag_bg};
            color: {p.tag_text};
            border: 1px solid {p.tag_border};
        }}"""


def _build_github_css(
    *,
    page_size: str,
    landscape: bool,
    margin: str,
    pygments_css: str,
) -> str:
    css = DOCUMENT_CSS_TEMPLATE.format(pygments_css=pygments_css)
    if page_size == "A4" and not landscape and margin == DEFAULT_MARGIN:
        return css
    page_rule = _build_page_rule(page_size, landscape=landscape, margin=margin)
    return _PAGE_BLOCK_RE.sub(lambda _m: page_rule, css, count=1)


def _build_academic_css(
    *,
    page_size: str,
    landscape: bool,
    margin: str,
    pygments_css: str,
) -> str:
    page_rule = _build_page_rule(page_size, landscape=landscape, margin=margin)
    serif_stack = 'Georgia, "Times New Roman", "Liberation Serif", "DejaVu Serif", serif'
    mono_stack = 'Consolas, "Fira Code", "Liberation Mono", Menlo, Courier, monospace'
    return f"""{page_rule}

{_SCROLLBAR_HIDE_CSS}

        body {{
            font-family: {serif_stack};
            font-size: 11pt;
            line-height: 1.65;
            color: #1f2328;
            background-color: #fff;
            text-align: justify;
            hyphens: auto;
            margin: 0;
            padding: 0;
        }}

        h1, h2, h3, h4, h5, h6 {{
            font-family: {serif_stack};
            color: #111827;
            text-align: left;
            margin-top: 24px;
            margin-bottom: 10px;
            font-weight: 700;
            page-break-after: avoid;
            break-after: avoid;
        }}

        h1 {{
            font-size: 20pt;
            border-bottom: 1.5px solid #374151;
            padding-bottom: 8px;
            margin-top: 0;
            letter-spacing: -0.01em;
        }}

        h2 {{
            font-size: 14.5pt;
            border-bottom: 1px solid #d1d5db;
            padding-bottom: 5px;
        }}

        h3 {{
            font-size: 12.5pt;
            font-weight: 600;
            color: #1f2937;
        }}

        p, ul, ol {{
            margin-top: 0;
            margin-bottom: 11px;
        }}

        li {{
            margin-bottom: 4px;
        }}

        img {{
            max-width: 95%;
            height: auto;
            display: block;
            margin: 18px auto;
            border-radius: 3px;
            box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
            page-break-inside: avoid;
            break-inside: avoid;
            object-fit: contain;
        }}

        table {{
            border-collapse: collapse;
            width: 100%;
            margin: 18px 0;
            font-size: 9.5pt;
            text-align: left;
        }}

        thead {{
            display: table-header-group;
        }}

        tr {{
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        th, td {{
            border-top: 1px solid #d1d5db;
            border-bottom: 1px solid #d1d5db;
            border-left: none;
            border-right: none;
            padding: 7px 10px;
            text-align: left;
            overflow-wrap: break-word;
            word-wrap: break-word;
        }}

        thead th {{
            border-top: 1.5px solid #1f2937;
            border-bottom: 1.5px solid #1f2937;
            background-color: #f8fafc;
            font-weight: 700;
            color: #111827;
        }}

        tbody tr:last-child td {{
            border-bottom: 1.5px solid #1f2937;
        }}

        tr:nth-child(2n) {{
            background-color: #fafbfc;
        }}

        .keep-together {{
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .codehilite, pre {{
            background-color: #f8fafc !important;
            border: 1px solid #e2e8f0 !important;
            border-radius: 4px;
            padding: 11px 13px;
            font-size: 9pt;
            line-height: 1.45;
            font-family: {mono_stack};
            text-align: left;
            orphans: 3;
            widows: 3;
            margin: 16px 0;
            white-space: pre-wrap !important;
            word-break: break-word !important;
            overflow: visible !important;
        }}

        code {{
            background-color: rgba(27, 31, 35, 0.05);
            padding: 0.15em 0.35em;
            border-radius: 3px;
            font-size: 88%;
            font-family: {mono_stack};
        }}

        .codehilite pre {{
            background-color: transparent !important;
            border: none !important;
            padding: 0 !important;
            margin: 0 !important;
        }}

        .codehilite code, pre code {{
            background-color: transparent !important;
            padding: 0 !important;
            border-radius: 0 !important;
            font-size: inherit !important;
        }}

        {pygments_css}

{_LIGHT_CODE_ACCENTS_CSS}

{_MATH_BASE_CSS}

        blockquote {{
            margin: 14px 0;
            padding: 6px 16px;
            color: #374151;
            border-left: 3px solid #4b5563;
            background-color: #f9fafb;
            font-style: italic;
            border-radius: 0 4px 4px 0;
        }}

        blockquote p {{
            margin-top: 6px;
            margin-bottom: 6px;
        }}

        blockquote ul, blockquote ol {{
            padding-left: 22px;
            margin-top: 6px;
            margin-bottom: 8px;
        }}

        .callout {{
            margin: 14px 0;
            border-radius: 4px;
            border: 1px solid #d0d7de;
            border-left-width: 4px;
            background-color: #f8fafc;
            orphans: 3;
            widows: 3;
        }}

        .callout-title {{
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 8px 14px;
            font-weight: 600;
            font-size: 10.5pt;
            line-height: 1.35;
            text-align: left;
            border-radius: 2px 3px 0 0;
            page-break-after: avoid;
            break-after: avoid;
        }}

        .callout-icon {{
            display: inline-flex;
            align-items: center;
            flex-shrink: 0;
        }}

        .callout-body {{
            padding: 6px 14px 10px 14px;
            color: #1f2328;
            orphans: 3;
            widows: 3;
        }}

        .callout-body > :first-child {{
            margin-top: 2px;
        }}

        .callout-body > :last-child {{
            margin-bottom: 0;
        }}

        .callout-body > .callout {{
            margin: 10px 0;
        }}

{_LIGHT_CALLOUT_VARIANTS_CSS}

        mark {{
            background-color: #fff3b0;
            color: #1f2328;
            padding: 0.05em 0.25em;
            border-radius: 3px;
        }}

        .obsidian-wikilink {{
            color: #1d4ed8;
            font-weight: 500;
        }}

        .mermaid {{
            display: flex;
            justify-content: center;
            margin: 18px 0;
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .mermaid svg {{
            max-width: 100% !important;
            max-height: 235mm !important;
            width: auto !important;
            height: auto !important;
        }}

        a {{
            color: #1d4ed8;
            text-decoration: none;
        }}

        hr {{
            height: 1px;
            background-color: #d1d5db;
            border: none;
            margin: 24px 0;
        }}"""


def _build_compact_css(
    *,
    page_size: str,
    landscape: bool,
    margin: str,
    pygments_css: str,
) -> str:
    page_rule = _build_page_rule(page_size, landscape=landscape, margin=margin)
    sans_stack = '-apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif'
    mono_stack = 'Consolas, "Fira Code", "Liberation Mono", Menlo, Courier, monospace'
    return f"""{page_rule}

{_SCROLLBAR_HIDE_CSS}

        body {{
            font-family: {sans_stack};
            font-size: 9.5pt;
            line-height: 1.4;
            color: #24292e;
            background-color: #fff;
            margin: 0;
            padding: 0;
        }}

        h1, h2, h3, h4, h5, h6 {{
            font-family: {sans_stack};
            color: #1a1f2c;
            margin-top: 12px;
            margin-bottom: 5px;
            font-weight: 600;
            page-break-after: avoid;
            break-after: avoid;
        }}

        h1 {{
            font-size: 15pt;
            border-bottom: 1.5px solid #eaecef;
            padding-bottom: 4px;
            margin-top: 0;
        }}

        h2 {{
            font-size: 12.5pt;
            border-bottom: 1px solid #eaecef;
            padding-bottom: 3px;
        }}

        h3 {{
            font-size: 10.5pt;
        }}

        h4, h5, h6 {{
            font-size: 9.5pt;
        }}

        p, ul, ol {{
            margin-top: 0;
            margin-bottom: 6px;
        }}

        ul, ol {{
            padding-left: 18px;
        }}

        li {{
            margin-bottom: 2px;
        }}

        img {{
            max-width: 95%;
            height: auto;
            display: block;
            margin: 10px auto;
            border-radius: 4px;
            box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
            page-break-inside: avoid;
            break-inside: avoid;
            object-fit: contain;
        }}

        table {{
            border-collapse: collapse;
            width: 100%;
            margin: 8px 0;
            font-size: 8.5pt;
        }}

        thead {{
            display: table-header-group;
        }}

        tr {{
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        th, td {{
            border: 1px solid #dfe2e5;
            padding: 4px 7px;
            text-align: left;
            overflow-wrap: break-word;
            word-wrap: break-word;
        }}

        th {{
            background-color: #f6f8fa;
            font-weight: 600;
        }}

        tr:nth-child(2n) {{
            background-color: #fafbfc;
        }}

        .keep-together {{
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .codehilite, pre {{
            background-color: #f8fafc !important;
            border: 1px solid #e2e8f0 !important;
            border-radius: 4px;
            padding: 7px 10px;
            font-size: 8.5pt;
            line-height: 1.35;
            font-family: {mono_stack};
            orphans: 3;
            widows: 3;
            margin: 8px 0;
            white-space: pre-wrap !important;
            word-break: break-word !important;
            overflow: visible !important;
        }}

        code {{
            background-color: rgba(27, 31, 35, 0.05);
            padding: 0.1em 0.3em;
            border-radius: 3px;
            font-size: 88%;
            font-family: {mono_stack};
        }}

        .codehilite pre {{
            background-color: transparent !important;
            border: none !important;
            padding: 0 !important;
            margin: 0 !important;
        }}

        .codehilite code, pre code {{
            background-color: transparent !important;
            padding: 0 !important;
            border-radius: 0 !important;
            font-size: inherit !important;
        }}

        {pygments_css}

{_LIGHT_CODE_ACCENTS_CSS}

{_MATH_BASE_CSS}

        blockquote {{
            margin: 8px 0;
            padding: 2px 10px;
            color: #57606a;
            border-left: 3px solid #0969da;
            background-color: #f8fafc;
            border-radius: 0 4px 4px 0;
        }}

        blockquote p {{
            margin-top: 3px;
            margin-bottom: 3px;
        }}

        blockquote ul, blockquote ol {{
            padding-left: 18px;
            margin-top: 3px;
            margin-bottom: 4px;
        }}

        .callout {{
            margin: 8px 0;
            border-radius: 4px;
            border: 1px solid #d0d7de;
            border-left-width: 3px;
            background-color: #f8fafc;
            orphans: 3;
            widows: 3;
        }}

        .callout-title {{
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 5px 10px;
            font-weight: 600;
            font-size: 9pt;
            line-height: 1.3;
            border-radius: 2px 3px 0 0;
            page-break-after: avoid;
            break-after: avoid;
        }}

        .callout-icon {{
            display: inline-flex;
            align-items: center;
            flex-shrink: 0;
        }}

        .callout-body {{
            padding: 4px 10px 6px 10px;
            color: #24292e;
            orphans: 3;
            widows: 3;
        }}

        .callout-body > :first-child {{
            margin-top: 1px;
        }}

        .callout-body > :last-child {{
            margin-bottom: 0;
        }}

        .callout-body > .callout {{
            margin: 6px 0;
        }}

{_LIGHT_CALLOUT_VARIANTS_CSS}

        mark {{
            background-color: #fff3b0;
            color: #1f2328;
            padding: 0.05em 0.2em;
            border-radius: 3px;
        }}

        .obsidian-wikilink {{
            color: #0969da;
            font-weight: 500;
        }}

        .mermaid {{
            display: flex;
            justify-content: center;
            margin: 10px 0;
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .mermaid svg {{
            max-width: 100% !important;
            max-height: 235mm !important;
            width: auto !important;
            height: auto !important;
        }}

        a {{
            color: #0969da;
            text-decoration: none;
        }}

        hr {{
            height: 1px;
            background-color: #e1e4e8;
            border: none;
            margin: 12px 0;
        }}"""


def _build_dark_css(
    *,
    page_size: str,
    landscape: bool,
    margin: str,
    pygments_css: str,
) -> str:
    page_rule = _build_page_rule(
        page_size,
        landscape=landscape,
        margin=margin,
        background_color="#0d1117",
    )
    sans_stack = '-apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif'
    mono_stack = 'Consolas, "Fira Code", "Liberation Mono", Menlo, Courier, monospace'
    return f"""{page_rule}

{_SCROLLBAR_HIDE_CSS}

        html, body {{
            font-family: {sans_stack};
            font-size: 11pt;
            line-height: 1.6;
            color: #e6edf3;
            background-color: #0d1117;
            margin: 0;
            padding: 0;
        }}

        h1, h2, h3, h4, h5, h6 {{
            font-family: {sans_stack};
            color: #f0f6fc;
            margin-top: 24px;
            margin-bottom: 12px;
            font-weight: 600;
            page-break-after: avoid;
            break-after: avoid;
        }}

        h1 {{
            font-size: 20pt;
            border-bottom: 2px solid #30363d;
            padding-bottom: 8px;
            margin-top: 0;
        }}

        h2 {{
            font-size: 15pt;
            border-bottom: 1px solid #30363d;
            padding-bottom: 6px;
        }}

        h3 {{
            font-size: 13pt;
        }}

        p, ul, ol {{
            margin-top: 0;
            margin-bottom: 12px;
        }}

        li {{
            margin-bottom: 4px;
        }}

        img {{
            max-width: 95%;
            height: auto;
            display: block;
            margin: 18px auto;
            border-radius: 6px;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.45);
            page-break-inside: avoid;
            break-inside: avoid;
            object-fit: contain;
        }}

        table {{
            border-collapse: collapse;
            width: 100%;
            margin: 16px 0;
            font-size: 10pt;
        }}

        thead {{
            display: table-header-group;
        }}

        tr {{
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        th, td {{
            border: 1px solid #30363d;
            padding: 8px 12px;
            text-align: left;
            color: #e6edf3;
            overflow-wrap: break-word;
            word-wrap: break-word;
        }}

        th {{
            background-color: #161b22;
            color: #f0f6fc;
            font-weight: 600;
        }}

        tr:nth-child(2n) {{
            background-color: #12171e;
        }}

        .keep-together {{
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .codehilite, pre {{
            background-color: #161b22 !important;
            color: #e6edf3;
            border: 1px solid #30363d !important;
            border-radius: 6px;
            padding: 12px 14px;
            font-size: 9.5pt;
            line-height: 1.45;
            font-family: {mono_stack};
            orphans: 3;
            widows: 3;
            margin: 16px 0;
            white-space: pre-wrap !important;
            word-break: break-word !important;
            overflow: visible !important;
        }}

        code {{
            background-color: rgba(110, 118, 129, 0.25);
            color: #e6edf3;
            padding: 0.2em 0.4em;
            border-radius: 3px;
            font-size: 90%;
            font-family: {mono_stack};
        }}

        .codehilite pre {{
            background-color: transparent !important;
            border: none !important;
            padding: 0 !important;
            margin: 0 !important;
            color: inherit;
        }}

        .codehilite code, pre code {{
            background-color: transparent !important;
            padding: 0 !important;
            border-radius: 0 !important;
            font-size: inherit !important;
        }}

        /* Тёмные стили подсветки синтаксиса Pygments (без светлых переопределений) */
        {pygments_css}

{_MATH_BASE_CSS}

        .math-display,
        .math-inline,
        .math-display mjx-container[jax="SVG"],
        .math-inline mjx-container[jax="SVG"],
        .math-display mjx-container[jax="SVG"] > svg,
        .math-inline mjx-container[jax="SVG"] > svg {{
            color: #e6edf3;
        }}

        blockquote {{
            margin: 14px 0;
            padding: 4px 16px;
            color: #8b949e;
            border-left: 4px solid #388bfd;
            background-color: #161b22;
            border-radius: 0 6px 6px 0;
        }}

        blockquote p {{
            margin-top: 6px;
            margin-bottom: 6px;
        }}

        blockquote ul, blockquote ol {{
            padding-left: 22px;
            margin-top: 6px;
            margin-bottom: 8px;
        }}

        .callout {{
            margin: 14px 0;
            border-radius: 6px;
            border: 1px solid #30363d;
            border-left-width: 4px;
            background-color: #161b22;
            orphans: 3;
            widows: 3;
        }}

        .callout-title {{
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 8px 14px;
            font-weight: 600;
            font-size: 10.5pt;
            line-height: 1.35;
            border-radius: 2px 5px 0 0;
            page-break-after: avoid;
            break-after: avoid;
        }}

        .callout-icon {{
            display: inline-flex;
            align-items: center;
            flex-shrink: 0;
        }}

        .callout-body {{
            padding: 6px 14px 10px 14px;
            color: #e6edf3;
            orphans: 3;
            widows: 3;
        }}

        .callout-body > :first-child {{
            margin-top: 2px;
        }}

        .callout-body > :last-child {{
            margin-bottom: 0;
        }}

        .callout-body > .callout {{
            margin: 10px 0;
        }}

{_DARK_CALLOUT_VARIANTS_CSS}

        mark {{
            background-color: rgba(187, 128, 9, 0.35);
            color: #f0f6fc;
            padding: 0.05em 0.25em;
            border-radius: 3px;
        }}

        .obsidian-wikilink {{
            color: #58a6ff;
            font-weight: 500;
        }}

        .mermaid {{
            display: flex;
            justify-content: center;
            margin: 18px 0;
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .mermaid svg {{
            max-width: 100% !important;
            max-height: 235mm !important;
            width: auto !important;
            height: auto !important;
        }}

        a {{
            color: #58a6ff;
            text-decoration: none;
        }}

        hr {{
            height: 1px;
            background-color: #30363d;
            border: none;
            margin: 24px 0;
        }}"""


_THEME_BUILDERS = {
    "github": _build_github_css,
    "academic": _build_academic_css,
    "compact": _build_compact_css,
    "dark": _build_dark_css,
}


def get_theme_css(
    theme: str = DEFAULT_THEME,
    *,
    page_size: str = DEFAULT_PAGE_SIZE,
    landscape: bool = False,
    margin: str | None = None,
    custom_css: str | None = None,
    pygments_css: str | None = None,
    include_extended_styles: bool = True,
) -> str:
    """Возвращает полный CSS документа для заданной темы, размера страницы, полей и custom_css."""
    normalized_theme = normalize_theme(theme)
    normalized_page_size = normalize_page_size(page_size)
    resolved_margin = (
        margin.strip() if (margin is not None and margin.strip()) else THEME_DEFAULT_MARGINS[normalized_theme]
    )
    resolved_pygments_css = (
        pygments_css
        if pygments_css is not None
        else get_pygments_css(THEME_PYGMENTS_STYLES[normalized_theme])
    )

    css = _THEME_BUILDERS[normalized_theme](
        page_size=normalized_page_size,
        landscape=landscape,
        margin=resolved_margin,
        pygments_css=resolved_pygments_css,
    )

    if include_extended_styles:
        css = f"{css}\n{_build_extended_css(normalized_theme)}"

    if custom_css and custom_css.strip():
        css = f"{css}\n\n        /* Пользовательский CSS */\n{custom_css.strip()}"

    return css
