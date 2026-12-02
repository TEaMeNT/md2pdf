from __future__ import annotations

import pytest
from pygments.styles import get_all_styles

from md_to_pdf.styles import (
    AVAILABLE_PAGE_SIZES,
    AVAILABLE_THEMES,
    DEFAULT_MARGIN,
    DEFAULT_PAGE_SIZE,
    DEFAULT_THEME,
    DOCUMENT_CSS_TEMPLATE,
    THEME_DEFAULT_MARGINS,
    THEME_PYGMENTS_STYLES,
    get_document_css,
    get_pygments_css,
    get_theme_css,
    get_theme_header_footer_colors,
)
from md_to_pdf.styles import themes as themes_module


EXTENDED_SELECTORS = (
    "ul.task-list",
    ".task-list-item",
    ".task-list-item-checked",
    ".task-checkbox",
    "del",
    ".footnote",
    ".footnote-ref",
    ".footnote-backref",
    ".auto-toc",
    ".auto-toc-title",
    ".frontmatter-header",
    ".frontmatter-title",
    ".frontmatter-meta",
    ".frontmatter-author",
    ".frontmatter-date",
    ".frontmatter-description",
    ".frontmatter-tags",
    ".frontmatter-tag",
)


def test_styles_constants_and_pygments_mapping():
    assert AVAILABLE_THEMES == ("github", "academic", "compact", "dark")
    assert AVAILABLE_PAGE_SIZES == ("A4", "Letter", "A5")
    assert DEFAULT_THEME == "github"
    assert DEFAULT_PAGE_SIZE == "A4"
    assert DEFAULT_MARGIN == "20mm 15mm 20mm 15mm"

    assert THEME_PYGMENTS_STYLES["github"] == "friendly"
    assert THEME_PYGMENTS_STYLES["academic"] == "friendly"
    assert THEME_PYGMENTS_STYLES["compact"] == "friendly"

    installed = set(get_all_styles())
    expected_dark = "github-dark" if "github-dark" in installed else "monokai"
    assert THEME_PYGMENTS_STYLES["dark"] == expected_dark


def test_dark_pygments_fallback_to_monokai(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(themes_module, "get_all_styles", lambda: ["friendly", "monokai"])
    assert themes_module._resolve_dark_pygments_style() == "monokai"

    monkeypatch.setattr(
        themes_module, "get_all_styles", lambda: ["friendly", "github-dark", "monokai"]
    )
    assert themes_module._resolve_dark_pygments_style() == "github-dark"


def test_github_byte_identity_with_default_document_css():
    expected_default = get_document_css()
    assert expected_default == DOCUMENT_CSS_TEMPLATE.format(
        pygments_css=get_pygments_css("friendly")
    )

    assert (
        get_theme_css(
            "github",
            page_size="A4",
            landscape=False,
            margin=None,
            custom_css=None,
            include_extended_styles=False,
        )
        == expected_default
    )
    assert (
        get_theme_css(
            "GitHub",
            page_size="a4",
            landscape=False,
            margin="20mm 15mm 20mm 15mm",
            custom_css="",
            include_extended_styles=False,
        )
        == expected_default
    )
    assert (
        get_theme_css(
            "github",
            pygments_css="/* custom pygments */",
            include_extended_styles=False,
        )
        == DOCUMENT_CSS_TEMPLATE.format(pygments_css="/* custom pygments */")
    )


@pytest.mark.parametrize(
    ("raw_theme", "raw_size", "expected_size"),
    [
        ("GITHUB", "a4", "A4"),
        ("Academic", "letter", "Letter"),
        ("  compact ", "LETTER", "Letter"),
        ("DaRk", "a5", "A5"),
    ],
)
def test_case_insensitive_normalization_and_page_size(
    raw_theme: str, raw_size: str, expected_size: str
):
    css = get_theme_css(raw_theme, page_size=raw_size)
    assert f"size: {expected_size};" in css


@pytest.mark.parametrize("bad_theme", ["", "solarized", "unknown", "github-dark"])
def test_invalid_theme_raises_value_error(bad_theme: str):
    with pytest.raises(ValueError):
        get_theme_css(bad_theme)
    with pytest.raises(ValueError):
        get_theme_header_footer_colors(bad_theme)


@pytest.mark.parametrize("bad_size", ["", "B5", "Legal", "A3"])
def test_invalid_page_size_raises_value_error(bad_size: str):
    with pytest.raises(ValueError):
        get_theme_css("github", page_size=bad_size)


@pytest.mark.parametrize("theme", AVAILABLE_THEMES)
@pytest.mark.parametrize("page_size", AVAILABLE_PAGE_SIZES)
def test_page_rule_landscape_and_margin_override(theme: str, page_size: str):
    default_css = get_theme_css(theme, page_size=page_size, landscape=False)
    assert f"size: {page_size};" in default_css
    assert f"margin: {THEME_DEFAULT_MARGINS[theme]};" in default_css

    landscape_css = get_theme_css(
        theme, page_size=page_size, landscape=True, margin="10mm 12mm"
    )
    assert f"size: {page_size} landscape;" in landscape_css
    assert "margin: 10mm 12mm;" in landscape_css


def test_academic_theme_typography_and_layout():
    css = get_theme_css("academic")
    assert 'Georgia, "Times New Roman", "Liberation Serif", "DejaVu Serif", serif' in css
    assert "text-align: justify;" in css
    assert "margin: 22mm 20mm 22mm 20mm;" in css
    assert ".footnote {" in css


def test_compact_theme_dense_layout():
    css = get_theme_css("compact")
    assert "font-size: 9.5pt;" in css
    assert "line-height: 1.4;" in css
    assert "margin: 12mm 10mm 12mm 10mm;" in css


def test_dark_theme_colors_callouts_math_and_pygments():
    css = get_theme_css("dark")
    assert "background-color: #0d1117;" in css
    assert "html, body" in css
    assert "color: #e6edf3;" in css
    assert "color: #58a6ff;" in css

    # Math SVG light foreground color
    assert 'mjx-container[jax="SVG"] > svg' in css

    # All 8 callout themes present
    for variant in ("info", "tip", "important", "warning", "danger", "faq", "example", "quote"):
        assert f".callout-{variant}" in css

    # Dark Pygments style used and NO light .codehilite overrides
    assert "#0000aa" not in css
    assert "#ba2121" not in css
    assert "#008800" not in css
    dark_style_snippet = get_pygments_css(THEME_PYGMENTS_STYLES["dark"])
    assert dark_style_snippet in css
    assert ".codehilite code, pre code" in css


@pytest.mark.parametrize("theme", AVAILABLE_THEMES)
def test_extended_styles_toggle_for_all_themes(theme: str):
    with_ext = get_theme_css(theme, include_extended_styles=True)
    without_ext = get_theme_css(theme, include_extended_styles=False)

    for selector in EXTENDED_SELECTORS:
        assert selector in with_ext, f"{selector} missing in {theme} with extended styles"
        assert selector not in without_ext, f"{selector} unexpectedly in {theme} without extended styles"


def test_custom_css_appended_at_end():
    marker = "body { font-size: 13pt !important; }"
    css = get_theme_css("academic", custom_css=marker)
    assert css.endswith(marker)
    assert css.index("text-align: justify;") < css.index(marker)

    # Whitespace-only custom_css does not alter default github byte-identity
    assert (
        get_theme_css("github", custom_css="   \n  ", include_extended_styles=False)
        == get_document_css()
    )


def test_header_footer_colors():
    assert get_theme_header_footer_colors("github") == ("#8c959f", "#6e7781")
    assert get_theme_header_footer_colors("ACADEMIC") == ("#8c959f", "#6e7781")
    assert get_theme_header_footer_colors("compact") == ("#8c959f", "#6e7781")
    assert get_theme_header_footer_colors("Dark") == ("#8b949e", "#8b949e")
