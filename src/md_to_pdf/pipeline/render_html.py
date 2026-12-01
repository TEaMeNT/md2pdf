from __future__ import annotations

import html as html_lib
import re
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
from md_to_pdf.pipeline.protection import TokenVault
from md_to_pdf.styles.default import get_document_css, get_pygments_css

MARKDOWN_EXTENSIONS = [
    'extra',
    'tables',
    'fenced_code',
    'codehilite',
    'toc',
    'sane_lists',
]


def build_extension_configs() -> dict:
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


def _unescape_prose_dollars(text: str) -> str:
    """Снимает экранирование \\$ -> $ в обычном тексте (после маскировки кода и формул)."""
    return re.sub(r'(?<!\\)((?:\\\\)*)\\\$', r'\1$', text)


def protect_math_and_render(md_text: str) -> tuple[str, bool]:
    """
    Защищает формулы LaTeX ($...$, $$...$$, \\(...\\), \\[...\\]), блоки кода и Mermaid
    от парсера Markdown, поддерживает стандартный Markdown и синтаксис Obsidian
    (callouts, вложенные callouts, wikilinks, YAML frontmatter, ==highlight==, %%comments%%, mermaid).
    Возвращает кортеж (html, has_mermaid).
    """
    md_text = strip_yaml_frontmatter(md_text)

    vault = TokenVault()
    extensions = list(MARKDOWN_EXTENSIONS)
    extension_configs = build_extension_configs()

    def render_segment(segment_md: str) -> str:
        # 1. Извлекаем callouts (с учётом fenced-кода и $$ на текущем уровне) до маскировки,
        # чтобы префиксы '> ' снялись до разбора кода/Mermaid/формул и вложенных callouts.
        text_with_callouts, callout_blocks = extract_obsidian_callouts(
            segment_md, vault=vault
        )

        # 2. Маскируем Mermaid, fenced/inline код и формулы LaTeX в общий TokenVault
        text_masked = vault.mask_text(text_with_callouts)

        # 3. Применяем Obsidian-преобразования только вне блоков кода и формул
        text_masked = convert_obsidian_inline(text_masked)
        text_masked = _unescape_prose_dollars(text_masked)

        # 4. Нормализуем списки
        text_masked = fix_nested_list_indent(text_masked)
        text_masked = fix_loose_lists(text_masked)

        # 5. Возвращаем код в Markdown для подсветки Pygments
        text_masked = vault.restore_code(text_masked)

        segment_html = markdown.markdown(
            text_masked,
            extensions=extensions,
            extension_configs=extension_configs,
        )

        # 6. Рекурсивно рендерим только фактически оставшиеся в тексте Callouts
        # (callouts внутри удалённых комментариев %%...%% не рендерим)
        if callout_blocks:
            rendered_callouts = {
                token: render_callout(
                    ctype,
                    raw_title,
                    body_md,
                    extensions=extensions,
                    extension_configs=extension_configs,
                    vault=vault,
                    render_segment=render_segment,
                )
                for token, (ctype, raw_title, body_md) in callout_blocks.items()
                if token in segment_html
            }
            if rendered_callouts:
                segment_html = vault.restore_html(segment_html, rendered_callouts)

        return segment_html

    html = render_segment(md_text)

    html = vault.restore_html(html, vault.mermaid_blocks)
    html = vault.restore_html(html, vault.math_blocks)
    vault.assert_no_leaked_tokens(html)

    html = unescape_table_code_pipes(html)
    html = unquote_internal_links(html)
    html = smart_anchor_link_fix(html)

    return html, (len(vault.mermaid_blocks) > 0)


def build_full_html(
    html_body: str,
    *,
    title: str,
    has_mermaid: bool,
    pygments_css: str | None = None,
) -> str:
    """Собирает итоговый автономный HTML-документ с MathJax 3, Mermaid 11, CSS и умной пагинацией."""
    if pygments_css is None:
        pygments_css = get_pygments_css()

    escaped_title = html_lib.escape(str(title))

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
    <title>{escaped_title}</title>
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
            skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'],
            ignoreHtmlClass: 'tex2jax_ignore',
            processHtmlClass: 'math-inline|math-display'
        }}
    }};
    </script>
    <script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"></script>{mermaid_script}
    <script>
    (function () {{
        function applySmartPagination() {{
            // 35% от печатной высоты листа A4 (257mm при 96 DPI ≈ 971px)
            var maxKeepTogetherPx = Math.round(257 * (96 / 25.4) * 0.35);
            var blocks = document.querySelectorAll('.callout, .codehilite, pre');
            for (var i = 0; i < blocks.length; i++) {{
                var el = blocks[i];
                if (el.tagName === 'PRE' && el.parentElement && el.parentElement.classList.contains('codehilite')) {{
                    continue;
                }}
                var rect = el.getBoundingClientRect();
                if (rect.height > 0 && rect.height <= maxKeepTogetherPx) {{
                    el.classList.add('keep-together');
                }} else {{
                    el.classList.remove('keep-together');
                }}
            }}
        }}
        window.addEventListener('DOMContentLoaded', applySmartPagination);
        window.addEventListener('load', applySmartPagination);
        window.addEventListener('beforeprint', applySmartPagination);
    }})();
    </script>
    <style>
{document_css}
    </style>
</head>
<body class="tex2jax_ignore">
    {html_body}
</body>
</html>"""
