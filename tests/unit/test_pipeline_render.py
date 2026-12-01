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


def test_build_full_html_toggles_mermaid_script():
    without_mermaid = build_full_html("<p>hi</p>", title="doc.md", has_mermaid=False)
    with_mermaid = build_full_html("<p>hi</p>", title="doc.md", has_mermaid=True)

    assert "MathJax-script" in without_mermaid
    assert "mermaid.min.js" not in without_mermaid
    assert "mermaid.min.js" in with_mermaid
