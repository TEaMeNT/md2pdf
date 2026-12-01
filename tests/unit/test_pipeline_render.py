from md_to_pdf.pipeline.render_html import build_full_html, protect_math_and_render


def test_protect_math_and_render_preserves_math_code_callout_and_mermaid():
    md = (
        "---\n"
        "title: Demo\n"
        "---\n"
        "# Заголовок\n\n"
        "Инлайн формула $a_1 + b_2$ и код `==not_mark==`.\n\n"
        "$$\n"
        "\\sum_{i=1}^n x_i\n"
        "$$\n\n"
        "> [!tip] Совет с `кодом`\n"
        "> Текст с формулой $E = mc^2$.\n\n"
        "```mermaid\n"
        "graph TD\n"
        "  A --> B\n"
        "```\n"
    )
    html, has_mermaid = protect_math_and_render(md)

    assert has_mermaid is True
    assert "title: Demo" not in html
    assert '<span class="math-inline">$a_1 + b_2$</span>' in html
    assert '<div class="math-display">$$\\sum_{i=1}^n x_i$$</div>' in html
    assert "<code>==not_mark==</code>" in html
    assert '<div class="callout callout-tip">' in html
    assert '<span class="math-inline">$E = mc^2$</span>' in html
    assert '<div class="mermaid">\ngraph TD\n  A --&gt; B\n</div>' in html
    assert "XQ" not in html


def test_callout_renders_fenced_code_mermaid_display_math_and_nested_callout():
    md = (
        "> [!example] Комплексный callout\n"
        "> ```python\n"
        "> def add(a, b):\n"
        ">     return a + b\n"
        "> ```\n"
        ">\n"
        "> $$\n"
        "> a < b\n"
        "> $$\n"
        ">\n"
        "> ```mermaid\n"
        "> graph LR\n"
        ">   A --> B\n"
        "> ```\n"
        ">\n"
        "> > [!tip] Вложенный совет\n"
        "> > Внутри с $x > 0$\n"
    )
    html, has_mermaid = protect_math_and_render(md)

    assert has_mermaid is True
    assert '<div class="callout callout-example">' in html
    assert '<div class="callout callout-tip">' in html
    assert '<div class="codehilite">' in html
    assert "&gt; def add" not in html
    assert '<div class="math-display">$$a &lt; b$$</div>' in html
    assert '<div class="mermaid">\ngraph LR\n  A --&gt; B\n</div>' in html
    assert '<span class="math-inline">$x &gt; 0$</span>' in html


def test_display_math_in_plain_blockquote_strips_quote_prefixes():
    md = (
        "> Обычная цитата:\n"
        "> $$\n"
        "> x = 1\n"
        "> + 2\n"
        "> $$\n"
    )
    html, _ = protect_math_and_render(md)

    assert "<blockquote>" in html
    assert '<div class="math-display">$$x = 1\n+ 2$$</div>' in html
    assert "&gt; x = 1" not in html


def test_callout_inside_list_and_commented_out_callout_with_mermaid():
    md = (
        "- Пункт 1\n\n"
        "    > [!note] Внутри списка\n"
        "    > Содержимое\n\n"
        "- Пункт 2\n\n"
        "%%\n"
        "> [!tip] Скрытый callout\n"
        "> ```mermaid\n"
        "> graph TD\n"
        ">   A --> B\n"
        "> ```\n"
        "%%\n"
    )
    html, has_mermaid = protect_math_and_render(md)

    assert has_mermaid is False
    assert html.count("<ul>") == 1
    assert '<div class="callout callout-info">' in html
    assert "Скрытый callout" not in html
    assert 'class="mermaid"' not in html


def test_build_full_html_toggles_mermaid_script_escapes_title_and_includes_smart_pagination():
    without_mermaid = build_full_html("<p>hi</p>", title='doc <1> & "test".md', has_mermaid=False)
    with_mermaid = build_full_html("<p>hi</p>", title="doc.md", has_mermaid=True)

    assert "MathJax-script" in without_mermaid
    assert "mermaid.min.js" not in without_mermaid
    assert "mermaid.min.js" in with_mermaid
    assert "<title>doc &lt;1&gt; &amp; &quot;test&quot;.md</title>" in without_mermaid
    assert "max-width: 95% !important;" not in without_mermaid
    assert "display: table-header-group;" in without_mermaid
    assert "overflow-wrap: break-word;" in without_mermaid
    assert ".keep-together" in without_mermaid
    assert "applySmartPagination" in without_mermaid
    assert "ignoreHtmlClass: 'tex2jax_ignore'" in without_mermaid
