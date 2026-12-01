import markdown

from md_to_pdf.pipeline.frontmatter import strip_yaml_frontmatter
from md_to_pdf.pipeline.lists import fix_loose_lists, fix_nested_list_indent
from md_to_pdf.pipeline.obsidian import (
    convert_obsidian_inline,
    extract_obsidian_callouts,
    render_callout,
)
from md_to_pdf.pipeline.postprocess import (
    gfm_slugify,
    smart_anchor_link_fix,
    unescape_table_code_pipes,
    unquote_internal_links,
)
from md_to_pdf.pipeline.protection import (
    mask_protected_blocks,
    restore_code_blocks,
    restore_html_tokens,
)
from md_to_pdf.styles.default import get_document_css, get_pygments_css

MARKDOWN_EXTENSIONS = [
    'extra',
    'tables',
    'fenced_code',
    'codehilite',
    'toc',
    'sane_lists',
]


def build_extension_configs():
    """Возвращает конфигурацию расширений Python-Markdown."""
    return {
        'codehilite': {
            'linenums': False,
            'guess_lang': True,
            'css_class': 'codehilite',
            'noclasses': False,
        },
        'toc': {
            'slugify': gfm_slugify,
            'permalink': False,
        },
    }


def protect_math_and_render(md_text):
    """
    Защищает формулы LaTeX ($...$ и $$...$$), блоки кода и Mermaid от парсера Markdown,
    поддерживает стандартный Markdown и синтаксис Obsidian (callouts, wikilinks,
    YAML frontmatter, ==highlight==, %%comments%%, mermaid).
    Возвращает кортеж (html, has_mermaid).
    """
    md_text = strip_yaml_frontmatter(md_text)

    text_masked, blocks = mask_protected_blocks(md_text)

    # Применяем Obsidian-преобразования только вне блоков кода и формул
    text_masked = convert_obsidian_inline(text_masked)
    text_masked, callout_blocks = extract_obsidian_callouts(text_masked)

    # Нормализуем списки основного текста
    text_masked = fix_nested_list_indent(text_masked)
    text_masked = fix_loose_lists(text_masked)

    def restore_code(s):
        return restore_code_blocks(s, blocks.code_blocks)

    text_masked = restore_code(text_masked)

    extensions = list(MARKDOWN_EXTENSIONS)
    extension_configs = build_extension_configs()

    html = markdown.markdown(text_masked, extensions=extensions, extension_configs=extension_configs)

    # Рендерим извлечённые Obsidian Callouts с сохранением Markdown, кода и формул внутри
    rendered_callouts = {
        token: render_callout(
            ctype,
            raw_title,
            body_md,
            restore_code=restore_code,
            extensions=extensions,
            extension_configs=extension_configs,
        )
        for token, (ctype, raw_title, body_md) in callout_blocks.items()
    }

    html = restore_html_tokens(html, rendered_callouts)
    html = restore_html_tokens(html, blocks.mermaid_blocks)
    html = restore_html_tokens(html, blocks.math_blocks)

    html = unescape_table_code_pipes(html)
    html = unquote_internal_links(html)
    html = smart_anchor_link_fix(html)

    return html, (len(blocks.mermaid_blocks) > 0)


def build_full_html(html_body, *, title, has_mermaid, pygments_css=None):
    """Собирает итоговый автономный HTML-документ с MathJax 3, Mermaid 11 и CSS."""
    if pygments_css is None:
        pygments_css = get_pygments_css()

    mermaid_script = ""
    if has_mermaid:
        mermaid_script = """
    <script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
    <script>
    if (window.mermaid) {
        mermaid.initialize({
            startOnLoad: true,
            theme: 'default',
            securityLevel: 'loose',
            flowchart: { useMaxWidth: true, htmlLabels: true }
        });
    }
    </script>"""

    document_css = get_document_css(pygments_css)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <!-- Конфигурация MathJax 3 для вывода векторных SVG-формул -->
    <script>
    window.MathJax = {{
        tex: {{
            inlineMath: [['$', '$'], ['\\\\(', '\\\\)']],
            displayMath: [['$$', '$$'], ['\\\\[', '\\\\]']],
            processEscapes: true
        }},
        svg: {{
            fontCache: 'global'
        }},
        options: {{
            skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code']
        }}
    }};
    </script>
    <script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"></script>{mermaid_script}
    <style>
{document_css}
    </style>
</head>
<body>
    {html_body}
</body>
</html>"""
