from __future__ import annotations

from dataclasses import dataclass, field
import html as html_lib
import os
from pathlib import Path
import re
import markdown

from md_to_pdf.assets import ASSETS
from md_to_pdf.pipeline.frontmatter import (
    DocumentMetadata,
    parse_yaml_frontmatter,
    render_frontmatter_header,
)
from md_to_pdf.pipeline.lists import fix_loose_lists, fix_nested_list_indent
from md_to_pdf.pipeline.obsidian import (
    convert_obsidian_inline,
    extract_obsidian_callouts,
    render_callout,
    resolve_note_transclusions,
)
from md_to_pdf.pipeline.postprocess import (
    convert_task_lists,
    gfm_slugify,
    insert_auto_toc,
    smart_anchor_link_fix,
    unescape_table_code_pipes,
    unquote_internal_links,
)
from md_to_pdf.pipeline.protection import TokenVault
from md_to_pdf.styles import (
    DEFAULT_MARGIN,
    DEFAULT_PAGE_SIZE,
    DEFAULT_THEME,
    get_theme_css,
)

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


_FOOTNOTE_ITEM_ID_RE = re.compile(r'<li\b[^>]*\bid=["\']fn:([^"\']+)["\']', re.IGNORECASE)
_CODE_OR_PRE_HTML_RE = re.compile(r'(<pre\b[\s\S]*?</pre>|<code\b[\s\S]*?</code>)', re.IGNORECASE)


def _resolve_callout_footnote_refs(html_content: str) -> str:
    """
    Разрешает ссылки на сноски [^id] внутри callouts (которые рендерятся отдельно от корневого
    Markdown-документа и поэтому не видят корневых определений [^id]: ...).
    Не затрагивает теги <pre> и <code>.
    """
    if '<div class="footnote">' not in html_content:
        return html_content

    fn_map: dict[str, int] = {}
    for idx, fn_id in enumerate(_FOOTNOTE_ITEM_ID_RE.findall(html_content), start=1):
        fn_map.setdefault(fn_id, idx)

    if not fn_map:
        return html_content

    id_pattern = "|".join(re.escape(k) for k in sorted(fn_map, key=len, reverse=True))
    ref_re = re.compile(rf'\[\^({id_pattern})\]')
    existing_fnrefs: set[str] = set(re.findall(r'\bid=["\'](fnref[^"\']*)["\']', html_content))

    def replace_outside_code(segment: str) -> str:
        def repl(m: re.Match[str]) -> str:
            fn_id = m.group(1)
            fn_num = fn_map[fn_id]
            esc_id = html_lib.escape(fn_id, quote=True)
            base_ref_id = f"fnref:{fn_id}"
            if base_ref_id not in existing_fnrefs:
                ref_id = base_ref_id
            else:
                suffix = 2
                while f"fnref{suffix}:{fn_id}" in existing_fnrefs:
                    suffix += 1
                ref_id = f"fnref{suffix}:{fn_id}"
            existing_fnrefs.add(ref_id)
            esc_ref_id = html_lib.escape(ref_id, quote=True)
            return f'<sup id="{esc_ref_id}"><a class="footnote-ref" href="#fn:{esc_id}">{fn_num}</a></sup>'

        return ref_re.sub(repl, segment)

    parts = _CODE_OR_PRE_HTML_RE.split(html_content)
    for idx in range(0, len(parts), 2):
        parts[idx] = replace_outside_code(parts[idx])
    return "".join(parts)


def render_markdown_body(
    md_text: str,
    *,
    source_path: str | os.PathLike[str] | None = None,
    base_dir: str | os.PathLike[str] | None = None,
    vault_root: str | os.PathLike[str] | None = None,
    vault_index: dict[str, list[Path]] | None = None,
    embed_notes: bool = False,
    auto_toc: bool = False,
    show_frontmatter_header: bool = False,
    warnings: list[str] | None = None,
) -> RenderedHtml:
    """
    Парсит YAML frontmatter, защищает формулы LaTeX, блоки кода и Mermaid от парсера Markdown,
    поддерживает стандартный Markdown и синтаксис Obsidian и возвращает RenderedHtml.
    """
    metadata, md_body = parse_yaml_frontmatter(md_text)

    if embed_notes:
        md_body = resolve_note_transclusions(
            md_body,
            source_path=source_path,
            base_dir=base_dir,
            vault_root=vault_root,
            vault_index=vault_index,
            warnings=warnings,
        )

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

    html = _resolve_callout_footnote_refs(html)
    html = convert_task_lists(html)

    html = vault.restore_html(html, vault.mermaid_blocks)
    html = vault.restore_html(html, vault.math_blocks)
    vault.assert_no_leaked_tokens(html)

    html = unescape_table_code_pipes(html)
    html = unquote_internal_links(html)
    html = smart_anchor_link_fix(html, warnings=warnings)

    if auto_toc:
        html = insert_auto_toc(html)

    if show_frontmatter_header:
        fm_header = render_frontmatter_header(metadata)
        if fm_header:
            html = f"{fm_header}\n{html}"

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


_EXTENDED_HTML_MARKERS: tuple[str, ...] = (
    'class="task-list-item',
    "<del>",
    'class="footnote"',
    'class="auto-toc"',
    'class="frontmatter-header"',
)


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
    theme: str = DEFAULT_THEME,
    page_size: str = DEFAULT_PAGE_SIZE,
    landscape: bool = False,
    margin: str | None = None,
    custom_css: str | None = None,
    document_css: str | None = None,
    mermaid_theme: str | None = None,
) -> str:
    """
    Собирает итоговый автономный HTML-документ с условным подключением MathJax 3 и Mermaid 11,
    CSS-темой, умной пагинацией и детерминированным хуком готовности window.__MD2PDF_READY__.
    """
    normalized_theme = theme.strip().lower()
    if document_css is None:
        normalized_margin = margin.strip() if (margin is not None and margin.strip()) else None
        has_extended_markup = any(marker in html_body for marker in _EXTENDED_HTML_MARKERS)
        is_default_github = (
            normalized_theme == DEFAULT_THEME
            and page_size.strip().upper() == DEFAULT_PAGE_SIZE
            and not landscape
            and normalized_margin in (None, DEFAULT_MARGIN)
            and not (custom_css and custom_css.strip())
            and not has_extended_markup
        )
        document_css = get_theme_css(
            theme,
            page_size=page_size,
            landscape=landscape,
            margin=margin,
            custom_css=custom_css,
            pygments_css=pygments_css,
            include_extended_styles=not is_default_github,
        )

    resolved_mermaid_theme = (
        mermaid_theme
        if mermaid_theme is not None
        else ("dark" if normalized_theme == "dark" else "default")
    )
    safe_mermaid_theme = re.sub(r"[^A-Za-z0-9_-]", "", resolved_mermaid_theme) or "default"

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
        init_override = ""
        if safe_mermaid_theme != "default":
            init_override = (
                f"\n    <script>if (window.mermaid) {{ window.mermaid.initialize({{ "
                f"startOnLoad: false, theme: '{safe_mermaid_theme}', securityLevel: 'loose', "
                f"flowchart: {{ useMaxWidth: true, htmlLabels: true }} }}); }}</script>"
            )
        mermaid_block = f"""
    <script id="Mermaid-script" src="{resolved_mermaid_src}"></script>{init_override}"""

    has_math_js = "true" if has_math else "false"
    has_mermaid_js = "true" if has_mermaid else "false"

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
                    theme: '{safe_mermaid_theme}',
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
