from md_to_pdf.pipeline.frontmatter import strip_yaml_frontmatter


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
