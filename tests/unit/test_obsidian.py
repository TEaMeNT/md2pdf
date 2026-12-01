from md_to_pdf.pipeline.obsidian import convert_obsidian_inline, extract_obsidian_callouts


def test_convert_obsidian_inline_strips_comments():
    assert convert_obsidian_inline("До %%скрытый\nкомментарий%% После") == "До  После"


def test_convert_obsidian_inline_embeds_images_with_and_without_width():
    assert (
        convert_obsidian_inline("![[images/arch.png]]")
        == "![arch.png](images/arch.png)"
    )
    assert (
        convert_obsidian_inline("![[arch.png|500]]")
        == '<img src="arch.png" style="max-width:500px;" alt="arch.png">'
    )
    assert (
        convert_obsidian_inline("![[arch.png|Архитектура]]")
        == "![Архитектура](arch.png)"
    )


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
