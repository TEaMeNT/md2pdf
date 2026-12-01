from md_to_pdf.pipeline.obsidian import convert_obsidian_inline, extract_obsidian_callouts
from md_to_pdf.pipeline.protection import TokenVault


def test_convert_obsidian_inline_strips_comments():
    assert convert_obsidian_inline("До %%скрытый\nкомментарий%% После") == "До  После"


def test_convert_obsidian_inline_embeds_images_with_and_without_width():
    assert (
        convert_obsidian_inline("![[images/arch.png]]")
        == "![arch.png](images/arch.png)"
    )
    assert (
        convert_obsidian_inline("![[arch.png|500]]")
        == '<img src="arch.png" style="width:500px; max-width:95%;" alt="arch.png">'
    )
    assert (
        convert_obsidian_inline("![[arch.png|500x300]]")
        == '<img src="arch.png" style="width:500px; max-width:95%; height:300px;" alt="arch.png">'
    )
    assert (
        convert_obsidian_inline("![[arch.png|Архитектура системы|500]]")
        == '<img src="arch.png" style="width:500px; max-width:95%;" alt="Архитектура системы">'
    )
    assert (
        convert_obsidian_inline("![[arch.png|Архитектура]]")
        == "![Архитектура](arch.png)"
    )
    assert (
        convert_obsidian_inline("![[my folder/my pic.png]]")
        == "![my pic.png](<my folder/my pic.png>)"
    )


def test_convert_obsidian_inline_escapes_html_in_target_alt_and_label():
    img_out = convert_obsidian_inline('![[a"b<c.png|500]]')
    assert 'src="a&quot;b&lt;c.png"' in img_out
    assert 'alt="a&quot;b&lt;c.png"' in img_out

    link_out = convert_obsidian_inline("[[Note|<script>alert(1)</script> & more]]")
    assert '<span class="obsidian-wikilink">&lt;script&gt;alert(1)&lt;/script&gt; &amp; more</span>' == link_out

    anchor_out = convert_obsidian_inline("[[#Раздел|A < B & C]]")
    assert anchor_out == "[A &lt; B &amp; C](#раздел)"


def test_convert_obsidian_inline_wikilinks_and_numbered_toc():
    src = "1. [[#1. Что такое RAG]]\nСмотри [[#Раздел 2|Второй раздел]] и [[Другая заметка]]"
    out = convert_obsidian_inline(src)
    assert out.startswith("1. [Что такое RAG](#1-что-такое-rag)\n")
    assert "[Второй раздел](#раздел-2)" in out
    assert '<span class="obsidian-wikilink">Другая заметка</span>' in out


def test_convert_obsidian_inline_highlight():
    assert convert_obsidian_inline("Важно ==выделить это== здесь") == "Важно <mark>выделить это</mark> здесь"


def test_extract_obsidian_callouts_separates_callouts_from_plain_blockquotes():
    src = (
        "Абзац до.\n"
        "> [!warning]+ Осторожно\n"
        "> Первая строка\n"
        "> Вторая строка\n"
        "\n"
        "> Обычная цитата\n"
    )
    out, callouts = extract_obsidian_callouts(src)
    assert len(callouts) == 1
    token, payload = next(iter(callouts.items()))
    assert token == "XQCALLOUTBLOCK0X"
    assert payload == ("warning", "Осторожно", "Первая строка\nВторая строка")
    assert token in out
    assert "> Обычная цитата" in out


def test_extract_obsidian_callouts_ignores_fenced_code_and_preserves_nested():
    src = (
        "```markdown\n"
        "> [!note] Не настоящий callout\n"
        "> Текст внутри кода\n"
        "```\n\n"
        "~~~markdown\n"
        "> [!tip] Тоже внутри кода\n"
        "~~~\n\n"
        "> [!info] Внешний\n"
        "> Текст\n"
        "> > [!tip] Вложенный\n"
        "> > Внутренний текст\n"
    )
    vault = TokenVault(nonce="1122AABB")
    out, callouts = extract_obsidian_callouts(src, vault=vault)

    assert len(callouts) == 1
    token, (ctype, title, body) = next(iter(callouts.items()))
    assert token == "XQ1122AABBCALLOUTBLOCK0X"
    assert ctype == "info"
    assert title == "Внешний"
    assert "> [!tip] Вложенный\n> Внутренний текст" in body
    assert "> [!note] Не настоящий callout" in out
    assert "> [!tip] Тоже внутри кода" in out


def test_extract_obsidian_callouts_handles_display_math_with_content_on_fence_lines():
    src = (
        "$$x = 1\n"
        "+ 2\n"
        "$$\n\n"
        "> [!warning] После первой формулы\n"
        "> Текст 1\n\n"
        "$$\n"
        "y = 2 $$\n\n"
        "> [!tip] После второй формулы\n"
        "> Текст 2\n"
    )
    out, callouts = extract_obsidian_callouts(src)

    assert len(callouts) == 2
    titles = [title for _ctype, title, _body in callouts.values()]
    assert titles == ["После первой формулы", "После второй формулы"]
    assert "XQCALLOUTBLOCK0X" in out
    assert "XQCALLOUTBLOCK1X" in out


def test_extract_obsidian_callouts_preserves_indent_inside_list():
    src = (
        "- Пункт 1\n\n"
        "    > [!note] Заметка внутри списка\n"
        "    > Строка заметки\n\n"
        "- Пункт 2\n"
    )
    out, callouts = extract_obsidian_callouts(src)

    assert len(callouts) == 1
    assert "    XQCALLOUTBLOCK0X" in out
