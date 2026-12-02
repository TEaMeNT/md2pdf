from __future__ import annotations

from dataclasses import dataclass, field
import html as html_lib
import re
import markdown

from md_to_pdf.assets import ASSETS
from md_to_pdf.pipeline.frontmatter import DocumentMetadata, parse_yaml_frontmatter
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


@dataclass
class RenderedHtml:
    """Результат рендеринга Markdown в HTML-фрагмент и сопутствующие метаданные."""

    html: str
    has_mermaid: bool
    has_math: bool
    metadata: DocumentMetadata = field(default_factory=DocumentMetadata)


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


def render_markdown_body(md_text: str) -> RenderedHtml:
    """
    Парсит YAML frontmatter, защищает формулы LaTeX, блоки кода и Mermaid от парсера Markdown,
    поддерживает стандартный Markdown и синтаксис Obsidian и возвращает RenderedHtml.
    """
    metadata, md_body = parse_yaml_frontmatter(md_text)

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

    html = render_segment(md_body)

    # Определяем реальное присутствие Mermaid и формул (исключая удалённые %%...%% комментарии)
    has_mermaid = any(token in html for token in vault.mermaid_blocks)
    has_math = any(token in html for token in vault.math_blocks)

    html = vault.restore_html(html, vault.mermaid_blocks)
    html = vault.restore_html(html, vault.math_blocks)
    vault.assert_no_leaked_tokens(html)

    html = unescape_table_code_pipes(html)
    html = unquote_internal_links(html)
    html = smart_anchor_link_fix(html)

    return RenderedHtml(
        html=html,
        has_mermaid=has_mermaid,
        has_math=has_math,
        metadata=metadata,
    )


def protect_math_and_render(md_text: str) -> tuple[str, bool]:
    """
    Обёртка обратной совместимости: возвращает кортеж (html, has_mermaid).
    Для получения has_math и YAML-метаданных используйте render_markdown_body().
    """
    rendered = render_markdown_body(md_text)
    return rendered.html, rendered.has_mermaid


def _build_meta_tags(metadata: DocumentMetadata | None) -> str:
    if metadata is None:
        return ""
    tags: list[str] = []
    if metadata.author:
        tags.append(f'    <meta name="author" content="{html_lib.escape(metadata.author, quote=True)}">')
    if metadata.subject:
        tags.append(f'    <meta name="description" content="{html_lib.escape(metadata.subject, quote=True)}">')
    if metadata.keywords:
        joined = ", ".join(metadata.keywords)
        tags.append(f'    <meta name="keywords" content="{html_lib.escape(joined, quote=True)}">')
    return ("\n" + "\n".join(tags)) if tags else ""


def build_full_html(
    html_body: str,
    *,
    title: str,
    has_mermaid: bool,
    has_math: bool = True,
    mathjax_src: str | None = None,
    mermaid_src: str | None = None,
    metadata: DocumentMetadata | None = None,
    pygments_css: str | None = None,
) -> str:
    """
    Собирает итоговый автономный HTML-документ с условным подключением MathJax 3 и Mermaid 11,
    CSS, умной пагинацией и детерминированным хуком готовности window.__MD2PDF_READY__.
    """
    if pygments_css is None:
        pygments_css = get_pygments_css()

    escaped_title = html_lib.escape(str(title))
    meta_tags = _build_meta_tags(metadata)

    mathjax_block = ""
    if has_math:
        resolved_mathjax_src = html_lib.escape(mathjax_src or ASSETS["mathjax"].url, quote=True)
        mathjax_block = f"""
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
    <script id="MathJax-script" src="{resolved_mathjax_src}"></script>"""

    mermaid_block = ""
    if has_mermaid:
        resolved_mermaid_src = html_lib.escape(mermaid_src or ASSETS["mermaid"].url, quote=True)
        mermaid_block = f"""
    <script id="Mermaid-script" src="{resolved_mermaid_src}"></script>"""

    has_math_js = "true" if has_math else "false"
    has_mermaid_js = "true" if has_mermaid else "false"

    document_css = get_document_css(pygments_css)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <title>{escaped_title}</title>{meta_tags}{mathjax_block}{mermaid_block}
    <script>
    (function () {{
        var HAS_MATH = {has_math_js};
        var HAS_MERMAID = {has_mermaid_js};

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

        function waitForWindowLoad() {{
            if (document.readyState === 'complete') {{
                return Promise.resolve();
            }}
            return new Promise(function (resolve) {{
                window.addEventListener('load', resolve, {{ once: true }});
            }});
        }}

        function waitForTwoFrames() {{
            return new Promise(function (resolve) {{
                requestAnimationFrame(function () {{
                    requestAnimationFrame(resolve);
                }});
            }});
        }}

        window.__MD2PDF_APPLY_SMART_PAGINATION__ = applySmartPagination;
        window.addEventListener('beforeprint', applySmartPagination);

        window.__MD2PDF_READY__ = (async function () {{
            await waitForWindowLoad();

            if (document.fonts && document.fonts.ready) {{
                try {{
                    await document.fonts.ready;
                }} catch (_err) {{}}
            }}

            if (HAS_MATH && window.MathJax && window.MathJax.startup && window.MathJax.startup.promise) {{
                await window.MathJax.startup.promise;
            }}

            if (HAS_MERMAID && window.mermaid) {{
                window.mermaid.initialize({{
                    startOnLoad: false,
                    theme: 'default',
                    securityLevel: 'loose',
                    flowchart: {{ useMaxWidth: true, htmlLabels: true }}
                }});
                var nodes = document.querySelectorAll('.mermaid');
                if (nodes.length > 0) {{
                    await window.mermaid.run({{ nodes: nodes }});
                }}
            }}

            applySmartPagination();
            await waitForTwoFrames();

            return {{
                ready: true,
                hasMath: HAS_MATH,
                hasMermaid: HAS_MERMAID,
                mathContainers: document.querySelectorAll('mjx-container').length,
                mermaidSvgs: document.querySelectorAll('.mermaid svg').length
            }};
        }})();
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
