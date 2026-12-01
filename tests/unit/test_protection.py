import pytest

from md_to_pdf.pipeline.protection import TokenVault, mask_protected_blocks
from md_to_pdf.pipeline.render_html import protect_math_and_render


def test_token_vault_unique_nonce_and_no_collision_with_user_text():
    v1 = TokenVault()
    v2 = TokenVault()
    assert v1.nonce != v2.nonce

    md = "Текст с буквальным XQCODEBLOCK0X и XQMATHINLINE0X и кодом `x = 1` и формулой $y = 2$."
    html, has_mermaid = protect_math_and_render(md)

    assert has_mermaid is False
    assert "XQCODEBLOCK0X" in html
    assert "XQMATHINLINE0X" in html
    assert "<code>x = 1</code>" in html
    assert '<span class="math-inline">$y = 2$</span>' in html


def test_token_vault_detects_leaked_tokens():
    vault = TokenVault(nonce="ABCD1234")
    token = vault.register_inline_math("x + 1")
    assert token == "XQABCD1234MATHINLINE0X"

    assert vault.find_leaked_tokens(f"<p>{token}</p>") == [token]
    with pytest.raises(RuntimeError, match="нераскрытые токены"):
        vault.assert_no_leaked_tokens(f"<p>{token}</p>")

    # Буквальный чужой токен без нашего nonce не считается утечкой
    vault.assert_no_leaked_tokens("<p>XQMATHINLINE0X</p>")


def test_math_escapes_html_angle_brackets_and_ampersands():
    md = "Сравнение $a < b$ и $c > d$, матрица:\n\n$$\na & b \\\\\nc < d\n$$"
    html, _ = protect_math_and_render(md)

    assert '<span class="math-inline">$a &lt; b$</span>' in html
    assert '<span class="math-inline">$c &gt; d$</span>' in html
    assert '<div class="math-display">$$a &amp; b \\\\\nc &lt; d$$</div>' in html


def test_inline_math_ignores_prices_escaped_dollars_spaces_and_trailing_digit():
    cases = [
        "Цена $100 и $200 в магазине.",
        "Диапазон $5+$10 и $100-$200.",
        r"Экранированные \$100 и \$200 и \$a + b\$.",
        "Пробелы $ a + b $ и $a + b $ не формулы.",
        "Цифра сразу после закрывающего $a$5 не формула.",
    ]
    for src in cases:
        _, blocks = mask_protected_blocks(src)
        assert blocks.math_blocks == {}, f"Не должно считаться формулой: {src!r}"


def test_inline_math_allows_escaped_dollar_inside_and_coexists_with_prices():
    src = r"Цена $100, а формула $x + \$5$ и ещё $y_1 > 0$."
    html, _ = protect_math_and_render(src)

    assert "Цена $100" in html
    assert r'<span class="math-inline">$x + \$5$</span>' in html
    assert '<span class="math-inline">$y_1 &gt; 0$</span>' in html


def test_latex_paren_and_bracket_math_delimiters():
    src = r"Инлайн \(a < b\) и блок:\n\n\[\sum_{i=1}^n x_i > 0\]"
    html, _ = protect_math_and_render(src)

    assert r'<span class="math-inline">\(a &lt; b\)</span>' in html
    assert r'<div class="math-display">\[\sum_{i=1}^n x_i &gt; 0\]</div>' in html


def test_code_masking_four_backticks_tildes_and_double_backtick_inline():
    md = (
        "Инлайн ``a ` b`` и ```c `` d``` с формулой внутри ``$not_math$``.\n\n"
        "````markdown\n"
        "```mermaid\n"
        "graph TD\n"
        "  A --> B\n"
        "```\n"
        "````\n\n"
        "~~~python\n"
        "price = '$100'\n"
        "~~~\n"
    )
    html, has_mermaid = protect_math_and_render(md)

    # Mermaid внутри 4-бэктикового блока документации НЕ должен извлекаться как диаграмма
    assert has_mermaid is False
    assert 'class="mermaid"' not in html
    assert 'class="math-inline"' not in html
    assert "<code>a ` b</code>" in html
    assert "<code>c `` d</code>" in html
    assert "<code>$not_math$</code>" in html
    assert "graph TD" in html
    assert "price" in html


def test_indented_fenced_code_preserves_nested_list_indent_and_blockquote_bracket_math():
    md = (
        "- Level 1\n"
        "  - Level 2a\n\n"
        "    ```python\n"
        "    x = 1\n"
        "    ```\n\n"
        "  - Level 2b\n\n"
        "> Цитата с блочной формулой:\n"
        "> \\[\n"
        "> a + b = c\n"
        "> \\]\n"
    )
    html, _ = protect_math_and_render(md)

    # Level 2b не должен вылетать на верхний уровень списка после замаскированного блока кода
    assert html.count("<li>\n<p>Level 1</p>") == 1
    assert "Level 2b" in html
    # Первый <ul> содержит только один корневой <li> (Level 1), а Level 2b внутри него
    outer_split = html.split("<li>\n<p>Level 1</p>", 1)[1]
    assert "Level 2b" in outer_split.split("<blockquote>", 1)[0]
    assert '<div class="math-display">\\[a + b = c\\]</div>' in html
    assert "&gt; a + b" not in html
