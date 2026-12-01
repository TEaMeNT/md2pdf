import base64

from md_to_pdf.pipeline.postprocess import (
    embed_images_as_base64,
    gfm_slugify,
    smart_anchor_link_fix,
    unescape_table_code_pipes,
    unquote_internal_links,
)


def test_gfm_slugify_cyrillic_and_punctuation():
    assert (
        gfm_slugify("1. Введение: от чат-бота и RAG к AI-агенту!")
        == "1-введение-от-чат-бота-и-rag-к-ai-агенту"
    )
    assert gfm_slugify("foo_bar — baz") == "foo_bar--baz"


def test_unquote_internal_links_decodes_utf8_anchors():
    html = '<a href="#1-%D1%82%D0%B5%D1%81%D1%82">Тест</a>'
    assert unquote_internal_links(html) == '<a href="#1-тест">Тест</a>'


def test_smart_anchor_link_fix_adds_alias_span_for_shortened_link():
    html = (
        '<a href="#8-визуализация">Раздел 8</a>'
        '<h2 id="8-визуализация-данных-в-matplotlib">8. Визуализация данных в Matplotlib</h2>'
    )
    fixed = smart_anchor_link_fix(html)
    assert '<span id="8-визуализация"></span>' in fixed


def test_smart_anchor_link_fix_noop_when_target_exists():
    html = '<a href="#sec-1">Секция</a><h2 id="sec-1">Секция</h2>'
    assert smart_anchor_link_fix(html) == html


def test_unescape_table_code_pipes_only_inside_table_code():
    html = (
        '<table><tr><td><code>&lt;\\|im_start\\|&gt;</code></td></tr></table>'
        '<p><code>&lt;\\|outside\\|&gt;</code></p>'
    )
    fixed = unescape_table_code_pipes(html)
    assert '<td><code>&lt;|im_start|&gt;</code></td>' in fixed
    assert '<p><code>&lt;\\|outside\\|&gt;</code></p>' in fixed


def test_embed_images_as_base64_local_subdir_remote_and_missing(tmp_path):
    png_bytes = b"\x89PNG\r\n\x1a\nfake"
    (tmp_path / "direct.png").write_bytes(png_bytes)
    images_dir = tmp_path / "images"
    images_dir.mkdir()
    (images_dir / "nested.jpg").write_bytes(b"\xff\xd8\xff")

    html = (
        '<img src="direct.png">'
        '<img src="nested.jpg">'
        '<img src="https://example.com/a.png">'
        '<img src="missing.png">'
    )
    warnings: list[str] = []
    out = embed_images_as_base64(html, str(tmp_path), warnings=warnings)

    expected_png = base64.b64encode(png_bytes).decode("utf-8")
    expected_jpg = base64.b64encode(b"\xff\xd8\xff").decode("utf-8")
    assert f'src="data:image/png;base64,{expected_png}"' in out
    assert f'src="data:image/jpeg;base64,{expected_jpg}"' in out
    assert 'src="https://example.com/a.png"' in out
    assert 'src="missing.png"' in out
    assert len(warnings) == 1
    assert "missing.png" in warnings[0]
