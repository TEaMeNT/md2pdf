from md_to_pdf.pipeline.frontmatter import (
    DocumentMetadata,
    extract_first_h1,
    parse_yaml_frontmatter,
    resolve_document_title,
    strip_yaml_frontmatter,
)


def test_strips_valid_yaml_frontmatter():
    src = "---\ntitle: RAG Guide\ntags: [ai, rag]\n---\n# Heading\nBody"
    assert strip_yaml_frontmatter(src) == "# Heading\nBody"


def test_strips_yaml_frontmatter_with_bom_and_crlf():
    src = "\ufeff---\r\nauthor: Иванов\r\n---\r\nТекст"
    assert strip_yaml_frontmatter(src) == "Текст"


def test_preserves_horizontal_rule_without_yaml_keys():
    src = "---\nПросто текст без ключей\n---\nДальше"
    assert strip_yaml_frontmatter(src) == src


def test_preserves_block_containing_markdown_heading():
    src = "---\nkey: value\n# Заголовок внутри\n---\nТекст"
    assert strip_yaml_frontmatter(src) == src


def test_leaves_plain_markdown_untouched():
    src = "# Обычный документ\n\nТекст"
    assert strip_yaml_frontmatter(src) == src


def test_parse_yaml_frontmatter_extracts_standard_metadata():
    src = (
        "---\n"
        "Title: Руководство по MCP\n"
        "author: [Иван Иванов, Мария Петрова]\n"
        "description: Полный конспект по протоколу MCP\n"
        "tags:\n"
        "  - mcp\n"
        "  - ai\n"
        "keywords: ai, docker, sqlite\n"
        "---\n"
        "# Заголовок\n"
    )
    meta, body = parse_yaml_frontmatter(src)

    assert body == "# Заголовок\n"
    assert meta.title == "Руководство по MCP"
    assert meta.author == "Иван Иванов, Мария Петрова"
    assert meta.subject == "Полный конспект по протоколу MCP"
    assert meta.keywords == ["ai", "docker", "sqlite", "mcp"]
    assert meta.raw["Title"] == "Руководство по MCP"


def test_parse_yaml_frontmatter_subject_takes_priority_over_description():
    src = "---\nsubject: Основная тема\ndescription: Запасное описание\n---\nBody"
    meta, body = parse_yaml_frontmatter(src)

    assert body == "Body"
    assert meta.subject == "Основная тема"


def test_parse_yaml_frontmatter_handles_invalid_yaml_gracefully():
    src = "---\ntitle: [unclosed\nauthor: test\n---\n# Body"
    meta, body = parse_yaml_frontmatter(src)

    assert body == "# Body"
    assert meta == DocumentMetadata()


def test_extract_first_h1_strips_tags_and_unescapes_entities():
    html = '<p>Intro</p><h1 id="top">Курс &amp; <code>MCP</code></h1><h1>Второй</h1>'
    assert extract_first_h1(html) == "Курс & MCP"
    assert extract_first_h1("<h2>Only H2</h2>") is None


def test_resolve_document_title_priority_yaml_then_h1_then_stem():
    html = "<h1>Заголовок из H1</h1><p>Текст</p>"
    yaml_meta = DocumentMetadata(title="Заголовок из YAML")

    assert resolve_document_title(yaml_meta, html, "fallback_stem") == "Заголовок из YAML"
    assert resolve_document_title(DocumentMetadata(), html, "fallback_stem") == "Заголовок из H1"
    assert resolve_document_title(DocumentMetadata(), "<h2>Без H1</h2>", "fallback_stem") == "fallback_stem"
