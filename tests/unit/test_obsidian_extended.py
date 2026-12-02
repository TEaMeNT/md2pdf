from __future__ import annotations

import base64
import datetime
from pathlib import Path

from md_to_pdf.pipeline import (
    DocumentMetadata,
    build_full_html,
    build_vault_file_index,
    convert_obsidian_inline,
    convert_task_lists,
    embed_images_as_base64,
    extract_first_h1,
    insert_auto_toc,
    parse_yaml_frontmatter,
    protect_math_and_render,
    render_frontmatter_header,
    render_markdown_body,
    resolve_document_title,
    resolve_note_transclusions,
    smart_anchor_link_fix,
    unquote_internal_links,
)


# ---------------------------------------------------------------------------
# 1. Frontmatter: date + render_frontmatter_header
# ---------------------------------------------------------------------------


def test_parse_yaml_frontmatter_parses_date_types_and_preserves_positional_init():
    meta_pos = DocumentMetadata("T", "A", "S", ["k"], {"Title": "T"})
    assert meta_pos.date is None

    src_date = "---\ntitle: Заметка\ndate: 2025-03-15\n---\n# Body\n"
    meta_d, body_d = parse_yaml_frontmatter(src_date)
    assert meta_d.date == "2025-03-15"
    assert isinstance(meta_d.raw["date"], datetime.date)
    assert body_d == "# Body\n"

    src_dt = "---\ndate: 2025-03-15T14:25:00\n---\nBody"
    meta_dt, _ = parse_yaml_frontmatter(src_dt)
    assert meta_dt.date == "2025-03-15T14:25:00"

    src_str = '---\ndate: "2025-04-01"\n---\nBody'
    meta_str, _ = parse_yaml_frontmatter(src_str)
    assert meta_str.date == "2025-04-01"


def test_render_frontmatter_header_escapes_uses_div_title_and_returns_empty_when_blank():
    assert render_frontmatter_header(DocumentMetadata()) == ""
    assert render_frontmatter_header(DocumentMetadata(), fallback_title="   ") == ""

    meta = DocumentMetadata(
        title='Guide <1> & "2"',
        author="Alice <dev>",
        subject="Overview & notes",
        keywords=["ai", "<tag>"],
        date="2025-05-01",
    )
    header_html = render_frontmatter_header(meta)
    assert header_html.startswith('<header class="frontmatter-header">')
    assert "<h1" not in header_html
    assert '<div class="frontmatter-title">Guide &lt;1&gt; &amp; &quot;2&quot;</div>' in header_html
    assert '<span class="frontmatter-author">Alice &lt;dev&gt;</span>' in header_html
    assert '<span class="frontmatter-date">2025-05-01</span>' in header_html
    assert '<div class="frontmatter-description">Overview &amp; notes</div>' in header_html
    assert '<span class="frontmatter-tag">ai</span>' in header_html
    assert '<span class="frontmatter-tag">&lt;tag&gt;</span>' in header_html
    assert extract_first_h1(header_html) is None

    fallback_html = render_frontmatter_header(DocumentMetadata(), fallback_title="Fallback Name")
    assert '<div class="frontmatter-title">Fallback Name</div>' in fallback_html


# ---------------------------------------------------------------------------
# 2. GFM Task Lists
# ---------------------------------------------------------------------------


def test_convert_task_lists_tight_loose_nested_and_regular_lists():
    md = (
        "- [ ] Открытая задача\n"
        "- [x] Выполненная задача\n"
        "- [X] Верхний регистр\n"
        "  - [ ] Вложенная задача\n"
        "  - Обычный вложенный пункт\n"
    )
    rendered = render_markdown_body(md)
    html = rendered.html

    assert '<ul class="task-list">' in html
    assert html.count('class="task-list-item"') == 2
    assert html.count('class="task-list-item task-list-item-checked"') == 2
    assert html.count('class="task-checkbox"') == 4
    assert 'aria-hidden="true"' in html
    assert "<li>Обычный вложенный пункт</li>" in html
    assert "[ ]" not in html
    assert "[x]" not in html
    assert "[X]" not in html


def test_convert_task_lists_loose_list_and_mixed_parent_regular_ul():
    md = (
        "- Обычный родитель\n\n"
        "    - [ ] Вложенная свободная задача\n\n"
        "    - [x] Вторая свободная задача\n"
    )
    html = render_markdown_body(md).html

    # Внешний <ul> содержит только обычный <li>, поэтому class="task-list" только у вложенного <ul>
    assert html.count('<ul class="task-list">') == 1
    assert "<ul>\n<li>\n<p>Обычный родитель</p>" in html
    assert '<li class="task-list-item">\n<p><span class="task-checkbox" aria-hidden="true">' in html
    assert '<li class="task-list-item task-list-item-checked">\n<p><span class="task-checkbox" aria-hidden="true">' in html


def test_convert_task_lists_in_callouts_with_math_and_protects_code():
    md = (
        "> [!todo] План\n"
        "> - [ ] Решить $x^2 = 4$\n"
        "> - [x] Готово\n\n"
        "- `[-]` `[ ]` код в списке\n"
        "- [ ]no-space не задача\n"
        "- [ ]\n"
    )
    rendered = render_markdown_body(md)
    html = rendered.html

    assert rendered.has_math is True
    assert '<div class="callout callout-info">' in html
    assert html.count('class="task-list-item"') == 2
    assert html.count('class="task-list-item task-list-item-checked"') == 1
    assert '<span class="math-inline">$x^2 = 4$</span>' in html
    assert "<code>[ ]</code> код в списке" in html
    assert "<li>[ ]no-space не задача</li>" in html

    raw_code_html = "<ul><li><code>[ ]</code></li></ul><pre><ul><li>[ ]</li></ul></pre>"
    assert convert_task_lists(raw_code_html) == raw_code_html

    merged = convert_task_lists('<ul id="u1" class="my-ul"><li class="item">[x] Ok</li></ul>')
    assert '<ul id="u1" class="my-ul task-list">' in merged
    assert '<li class="item task-list-item task-list-item-checked">' in merged


# ---------------------------------------------------------------------------
# 3. Strikethrough
# ---------------------------------------------------------------------------


def test_strikethrough_conversion_and_protection():
    assert convert_obsidian_inline("~~удалено~~ и ~~a~~") == "<del>удалено</del> и <del>a</del>"
    assert convert_obsidian_inline("~~ не текст ~~") == "~~ не текст ~~"
    assert convert_obsidian_inline("~~~tilde~~~") == "~~~tilde~~~"

    md = (
        "Обычный ~~зачёркнутый текст~~ и `~~inline_code~~` и формула $~~x~~$.\n\n"
        "```python\n"
        "s = '~~fenced~~'\n"
        "```\n"
    )
    rendered = render_markdown_body(md)
    assert "<del>зачёркнутый текст</del>" in rendered.html
    assert "<code>~~inline_code~~</code>" in rendered.html
    assert '<span class="math-inline">$~~x~~$</span>' in rendered.html
    assert "~~fenced~~" in rendered.html
    assert "<del>fenced</del>" not in rendered.html


# ---------------------------------------------------------------------------
# 4. Footnotes & broken anchor warnings
# ---------------------------------------------------------------------------


def test_footnotes_and_smart_anchor_link_fix_warnings():
    md = (
        "# Заголовок\n\n"
        "Первая[^1], повторная[^1], именованная[^note-one], кириллическая[^прим_1].\n\n"
        "[^1]: Первая сноска\n"
        "[^note-one]: Вторая сноска\n"
        "[^прим_1]: Кириллическая сноска\n"
    )
    warnings: list[str] = []
    rendered = render_markdown_body(md, warnings=warnings)
    assert warnings == []
    assert 'href="#fn:1"' in rendered.html
    assert 'id="fn:1"' in rendered.html
    assert 'href="#fnref:1"' in rendered.html
    assert 'href="#fnref2:1"' in rendered.html
    assert 'href="#fn:прим_1"' in rendered.html
    assert 'id="fn:прим_1"' in rendered.html

    html_with_broken = unquote_internal_links(
        '<a href="#missing-target">Битая</a><h2 id="other">Другой</h2>'
    )
    anchor_warnings: list[str] = []
    fixed = smart_anchor_link_fix(html_with_broken, warnings=anchor_warnings)
    assert fixed == html_with_broken
    assert anchor_warnings == ["Предупреждение: битая внутренняя ссылка-якорь: #missing-target"]
    assert smart_anchor_link_fix(html_with_broken) == html_with_broken


# ---------------------------------------------------------------------------
# 5. Obsidian Vault attachment lookup
# ---------------------------------------------------------------------------


def test_build_vault_file_index_skips_service_dirs_and_sorts_deterministically(tmp_path: Path):
    vault = tmp_path / "vault"
    (vault / ".git").mkdir(parents=True)
    (vault / ".obsidian").mkdir()
    (vault / ".trash").mkdir()
    (vault / ".venv").mkdir()
    (vault / "node_modules").mkdir()

    (vault / ".git" / "diag.png").write_bytes(b"git")
    (vault / ".obsidian" / "diag.png").write_bytes(b"obs")
    (vault / ".trash" / "diag.png").write_bytes(b"trash")
    (vault / ".venv" / "diag.png").write_bytes(b"venv")
    (vault / "node_modules" / "diag.png").write_bytes(b"nm")

    (vault / "notes" / "deep" / "sub").mkdir(parents=True)
    other = vault / "notes" / "deep" / "sub" / "Diag.png"
    other.write_bytes(b"other")

    (vault / "images").mkdir()
    img_dir = vault / "images" / "diag.png"
    img_dir.write_bytes(b"images")

    (vault / "assets").mkdir()
    assets_dir = vault / "assets" / "diag.png"
    assets_dir.write_bytes(b"assets")

    (vault / "attachments").mkdir()
    attach_dir = vault / "attachments" / "diag.png"
    attach_dir.write_bytes(b"attachments")

    index = build_vault_file_index(vault)
    assert "diag.png" in index
    assert index["diag.png"] == [attach_dir, assets_dir, img_dir, other]
    assert index["attachments/diag.png"] == [attach_dir]
    assert build_vault_file_index(tmp_path / "nonexistent") == {}


def test_embed_images_as_base64_prefers_local_then_falls_back_to_vault(tmp_path: Path):
    vault = tmp_path / "vault"
    note_dir = vault / "notes" / "2025"
    note_dir.mkdir(parents=True)
    (vault / "attachments").mkdir()
    (vault / "assets").mkdir()
    (vault / "deep" / "folder").mkdir(parents=True)

    local_bytes = b"local-png"
    attach_bytes = b"attach-png"
    deep_bytes = b"deep-png"

    (note_dir / "same.png").write_bytes(local_bytes)
    (vault / "attachments" / "same.png").write_bytes(b"vault-shadowed")
    (vault / "attachments" / "chart.png").write_bytes(attach_bytes)
    (vault / "deep" / "folder" / "unique_photo.webp").write_bytes(deep_bytes)

    html = (
        '<img src="same.png">'
        '<img src="chart.png">'
        '<img src="deep/folder/unique_photo.webp">'
        '<img src="absent.png">'
    )
    warnings: list[str] = []
    out = embed_images_as_base64(html, str(note_dir), warnings=warnings, vault_root=vault)

    assert base64.b64encode(local_bytes).decode() in out
    assert base64.b64encode(b"vault-shadowed").decode() not in out
    assert base64.b64encode(attach_bytes).decode() in out
    assert base64.b64encode(deep_bytes).decode() in out
    assert len(warnings) == 1
    assert "absent.png" in warnings[0]


# ---------------------------------------------------------------------------
# 6. Note Transclusion
# ---------------------------------------------------------------------------


def test_resolve_note_transclusions_full_note_and_section(tmp_path: Path):
    vault = tmp_path / "vault"
    sub = vault / "notes"
    sub.mkdir(parents=True)

    (sub / "Target Note.md").write_text(
        "---\ntitle: Target\nauthor: Bob\n---\n"
        "# Главный заголовок\n\n"
        "Вступление.\n\n"
        "## Секция 1\n\n"
        "Текст первой секции.\n\n"
        "```markdown\n"
        "## Заголовок внутри кода не прерывает секцию\n"
        "```\n\n"
        "### Подсекция 1.1\n\n"
        "Детали подсекции.\n\n"
        "## Секция 2\n\n"
        "Текст второй секции.\n",
        encoding="utf-8",
    )
    (sub / "Simple.md").write_text("---\ntags: [x]\n---\nПростой абзац.\n", encoding="utf-8")

    md = (
        "# Главная\n\n"
        "![[Simple]]\n\n"
        "![[Target Note#Секция 1]]\n\n"
        "![[photo.png|300]]\n\n"
        "`![[Missing Inside Inline Code]]`\n\n"
        "```md\n"
        "![[Missing Inside Fence]]\n"
        "```\n\n"
        "$$\n"
        "![[Missing Inside Math]]\n"
        "$$\n"
    )
    warnings: list[str] = []
    resolved = resolve_note_transclusions(md, base_dir=sub, vault_root=vault, warnings=warnings)

    assert warnings == []
    assert "Простой абзац." in resolved
    assert "tags: [x]" not in resolved
    assert "## Секция 1" in resolved
    assert "Текст первой секции." in resolved
    assert "### Подсекция 1.1" in resolved
    assert "Детали подсекции." in resolved
    assert "## Заголовок внутри кода не прерывает секцию" in resolved
    assert "Текст второй секции." not in resolved
    assert "![[photo.png|300]]" in resolved
    assert "`![[Missing Inside Inline Code]]`" in resolved
    assert "![[Missing Inside Fence]]" in resolved
    assert "![[Missing Inside Math]]" in resolved


def test_resolve_note_transclusions_cycles_depth_siblings_and_missing(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()

    (vault / "A.md").write_text("Из A:\n![[B]]", encoding="utf-8")
    (vault / "B.md").write_text("Из B:\n![[A]]", encoding="utf-8")
    (vault / "Chain1.md").write_text("1 -> ![[Chain2]]", encoding="utf-8")
    (vault / "Chain2.md").write_text("2 -> ![[Chain3]]", encoding="utf-8")
    (vault / "Chain3.md").write_text("3", encoding="utf-8")
    (vault / "Shared.md").write_text("## One\nОдин\n## Two\nДва\n", encoding="utf-8")

    cycle_warnings: list[str] = []
    cycle_out = resolve_note_transclusions("![[A]]", vault_root=vault, warnings=cycle_warnings)
    assert "Из A:" in cycle_out
    assert "Из B:" in cycle_out
    assert '<span class="obsidian-wikilink">A</span>' in cycle_out
    assert any("циклич" in w.lower() for w in cycle_warnings)

    depth_warnings: list[str] = []
    depth_out = resolve_note_transclusions(
        "![[Chain1]]", vault_root=vault, max_depth=2, warnings=depth_warnings
    )
    assert "1 -> 2 -> " in depth_out
    assert '<span class="obsidian-wikilink">Chain3</span>' in depth_out
    assert any("глубин" in w.lower() for w in depth_warnings)

    sibling_warnings: list[str] = []
    sibling_out = resolve_note_transclusions(
        "![[Shared#One]]\n\n![[Shared#Two]]",
        vault_root=vault,
        warnings=sibling_warnings,
    )
    assert sibling_warnings == []
    assert "Один" in sibling_out
    assert "Два" in sibling_out

    missing_warnings: list[str] = []
    missing_out = resolve_note_transclusions(
        "![[No Such Note]]\n![[Shared#No Such Section]]",
        vault_root=vault,
        warnings=missing_warnings,
    )
    assert '<span class="obsidian-wikilink">No Such Note</span>' in missing_out
    assert '<span class="obsidian-wikilink">Shared › No Such Section</span>' in missing_out
    assert len(missing_warnings) == 2


def test_resolve_note_transclusions_direct_self_reference_via_source_path(tmp_path: Path):
    from md_to_pdf.converter import render_markdown_document

    vault = tmp_path / "vault"
    vault.mkdir()
    self_note = vault / "Self.md"
    self_note.write_text("# Заголовок Self\n\nНачало Self.\n\n![[Self]]\n", encoding="utf-8")

    direct_warnings: list[str] = []
    direct_out = resolve_note_transclusions(
        self_note.read_text(encoding="utf-8"),
        source_path=self_note,
        vault_root=vault,
        warnings=direct_warnings,
    )
    assert direct_out.count("Начало Self.") == 1
    assert '<span class="obsidian-wikilink">Self</span>' in direct_out
    assert len(direct_warnings) == 1
    assert "циклическ" in direct_warnings[0].lower()

    doc = render_markdown_document(self_note, vault_root=vault, embed_notes=True)
    assert doc.html.count("Начало Self.") == 1
    assert '<span class="obsidian-wikilink">Self</span>' in doc.html
    assert len(doc.warnings) == 1
    assert "циклическ" in doc.warnings[0].lower()


# ---------------------------------------------------------------------------
# 7. Auto-TOC
# ---------------------------------------------------------------------------


def test_insert_auto_toc_nests_h3_under_h2_and_skips_when_empty():
    no_subheadings = '<h1 id="top">Only H1</h1><p>Text</p>'
    assert insert_auto_toc(no_subheadings) == no_subheadings

    body = (
        '<h1 id="title">Документ</h1>'
        '<p>Введение</p>'
        '<h2 id="sec-1">Раздел <code>1</code> &amp; Старт</h2>'
        '<h3 id="sub-1-1">Подраздел 1.1</h3>'
        '<h3 id="sub-1-2">Подраздел 1.2</h3>'
        '<h2 id="sec-2">Раздел 2</h2>'
    )
    with_toc = insert_auto_toc(body)
    assert '<h1 id="title">Документ</h1>\n<nav class="auto-toc">' in with_toc
    assert '<div class="auto-toc-title">Содержание</div>' in with_toc
    assert (
        '<li><a href="#sec-1">Раздел 1 &amp; Старт</a>\n<ul>\n'
        '<li><a href="#sub-1-1">Подраздел 1.1</a></li>\n'
        '<li><a href="#sub-1-2">Подраздел 1.2</a></li>\n'
        '</ul>\n</li>'
    ) in with_toc
    assert '<li><a href="#sec-2">Раздел 2</a>\n</li>' in with_toc

    no_h1 = '<h2 id="only-h2">Раздел</h2>'
    with_toc_top = insert_auto_toc(no_h1, title="TOC")
    assert with_toc_top.startswith('<nav class="auto-toc">\n<div class="auto-toc-title">TOC</div>')


# ---------------------------------------------------------------------------
# 8. End-to-end Pipeline Integration & Backward Compatibility
# ---------------------------------------------------------------------------


def test_render_markdown_body_extended_integration_and_defaults(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "Snippet.md").write_text("## Встроенный раздел\n\n- [x] Сделано\n", encoding="utf-8")

    md = (
        "---\n"
        "title: Итоговый отчёт\n"
        "author: Команда\n"
        "date: 2025-06-01\n"
        "description: Краткое описание\n"
        "tags: [obsidian, pdf]\n"
        "---\n"
        "# Главный заголовок\n\n"
        "Текст с ~~ошибкой~~.\n\n"
        "![[Snippet]]\n\n"
        "## Итоги\n\n"
        "### Детали\n"
    )
    warnings: list[str] = []
    rendered = render_markdown_body(
        md,
        base_dir=vault,
        vault_root=vault,
        embed_notes=True,
        auto_toc=True,
        show_frontmatter_header=True,
        warnings=warnings,
    )

    assert warnings == []
    assert rendered.html.startswith('<header class="frontmatter-header">')
    assert '<div class="frontmatter-title">Итоговый отчёт</div>' in rendered.html
    assert '<h1 id="главный-заголовок">Главный заголовок</h1>\n<nav class="auto-toc">' in rendered.html
    assert '<a href="#встроенный-раздел">Встроенный раздел</a>' in rendered.html
    assert '<a href="#итоги">Итоги</a>' in rendered.html
    assert '<a href="#детали">Детали</a>' in rendered.html
    assert "<del>ошибкой</del>" in rendered.html
    assert 'class="task-list-item task-list-item-checked"' in rendered.html
    assert extract_first_h1(rendered.html) == "Главный заголовок"
    assert resolve_document_title(rendered.metadata, rendered.html, "stem") == "Итоговый отчёт"

    # Backward compatibility: default render_markdown_body & protect_math_and_render
    plain_md = "# Заголовок\n\nПростой текст и ![[Snippet]]."
    default_rendered = render_markdown_body(plain_md)
    compat_html, compat_mermaid = protect_math_and_render(plain_md)
    assert default_rendered.html == compat_html
    assert default_rendered.has_mermaid == compat_mermaid is False
    assert '<nav class="auto-toc">' not in compat_html
    assert '<header class="frontmatter-header">' not in compat_html


def test_build_full_html_supports_custom_css_and_mermaid_theme_preserving_defaults():
    default_html = build_full_html("<p>Hello</p>", title="Doc", has_mermaid=True)
    explicit_default = build_full_html(
        "<p>Hello</p>",
        title="Doc",
        has_mermaid=True,
        document_css=None,
        mermaid_theme="default",
    )
    assert default_html == explicit_default
    assert "theme: 'default'," in default_html

    custom_html = build_full_html(
        "<p>Hello</p>",
        title="Doc",
        has_mermaid=True,
        document_css="body { color: #e6edf3; }",
        mermaid_theme="dark",
    )
    assert "body { color: #e6edf3; }" in custom_html
    assert "theme: 'dark'," in custom_html
    assert "startOnLoad: false, theme: 'dark'" in custom_html


def test_footnotes_cited_inside_callout_and_math_in_auto_toc():
    md = (
        "# Документ\n\n"
        "## Закон $E = mc^2$\n\n"
        "> [!tip] Подсказка\n"
        "> Важное замечание[^2], а не `[^2]` в коде.\n\n"
        "[^2]: Подробное объяснение.\n"
    )
    warnings: list[str] = []
    rendered = render_markdown_body(md, auto_toc=True, warnings=warnings)

    assert warnings == []
    assert '<sup id="fnref:2"><a class="footnote-ref" href="#fn:2">1</a></sup>' in rendered.html
    assert "<code>[^2]</code>" in rendered.html
    assert '<nav class="auto-toc">' in rendered.html
    assert '<span class="math-inline">$E = mc^2$</span></a>' in rendered.html
