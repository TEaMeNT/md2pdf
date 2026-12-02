from __future__ import annotations

from pathlib import Path
from pypdf import PdfReader
import pytest

from md_to_pdf import (
    BrowserCDPSession,
    PdfRenderOptions,
    convert_md_to_pdf,
    download_all_assets,
    render_markdown_document,
)
from md_to_pdf.renderers.browser_cli import get_browser_path
from tests.regression.pdf_metrics import extract_pdf_metrics

BROWSER_AVAILABLE = get_browser_path() is not None


@pytest.mark.pdf
@pytest.mark.skipif(not BROWSER_AVAILABLE, reason="Браузер Edge/Chrome не найден")
def test_strict_offline_cdp_renders_math_mermaid_outline_and_metadata(tmp_path: Path):
    """
    Интеграционный тест в строгом офлайн-режиме:
    все http/https-запросы заблокированы через CDP (Network.emulateNetworkConditions + Fetch.enable),
    формулы MathJax и диаграммы Mermaid рендерятся из локального кеша, а в PDF присутствуют
    закладки (Outline), метаданные из YAML frontmatter и колонтитул «X / Y».
    """
    # Убеждаемся, что кеш прогрет (при повторных запусках сеть не используется)
    download_all_assets()

    md_path = tmp_path / "offline_sample.md"
    pdf_path = tmp_path / "offline_sample.pdf"
    md_path.write_text(
        (
            "---\n"
            "title: Автономный отчёт CDP\n"
            "author: Инженер Тестировщик\n"
            "description: Проверка строгого офлайн-рендеринга\n"
            "tags: [offline, mathjax, mermaid]\n"
            "---\n\n"
            "# Главный раздел\n\n"
            "См. [Формулы и диаграмма](#формулы-и-диаграмма).\n\n"
            "## Формулы и диаграмма\n\n"
            "Инлайн-формула $E = mc^2$ и блочная формула:\n\n"
            "$$\n"
            "\\int_{0}^{\\infty} e^{-x^2} dx = \\frac{\\sqrt{\\pi}}{2}\n"
            "$$\n\n"
            "### Подраздел с Mermaid\n\n"
            "```mermaid\n"
            "graph TD\n"
            "  A[Markdown] --> B[Local HTML]\n"
            "  B --> C[Offline PDF]\n"
            "```\n"
        ),
        encoding="utf-8",
    )

    doc = render_markdown_document(md_path, offline=True)
    assert doc.has_math is True
    assert doc.has_mermaid is True
    assert doc.title == "Автономный отчёт CDP"
    assert "cdn.jsdelivr.net" not in doc.html

    with BrowserCDPSession() as session:
        options = PdfRenderOptions(
            display_header_footer=True,
            header_title=None,
            generate_document_outline=True,
            offline=True,
            title=doc.title,
            metadata=doc.metadata,
        )
        report = session.render_html_to_pdf_report(doc.html, options=options)

    assert report.blocked_network_urls == []
    assert report.ready_payload.get("ready") is True
    assert report.ready_payload.get("mathContainers", 0) >= 2
    assert report.ready_payload.get("mermaidSvgs") == 1

    pdf_path.write_bytes(report.pdf_bytes)
    metrics = extract_pdf_metrics(
        pdf_path,
        expected_headings=["Главный раздел", "Формулы и диаграмма", "Подраздел с Mermaid"],
    )

    assert metrics["page_count"] >= 1
    assert metrics["raw_display_math_count"] == 0
    assert metrics["raw_mermaid_markers"] == []
    assert metrics["unexpanded_tokens"] == []
    assert metrics["missing_headings"] == []
    assert metrics["internal_link_annotations"] >= 1
    assert metrics["has_page_numbers"] is True
    assert metrics["outline_titles"] == [
        "Главный раздел",
        "Формулы и диаграмма",
        "Подраздел с Mermaid",
    ]
    assert metrics["metadata"] == {
        "title": "Автономный отчёт CDP",
        "author": "Инженер Тестировщик",
        "subject": "Проверка строгого офлайн-рендеринга",
        "keywords": "offline, mathjax, mermaid",
    }


@pytest.mark.pdf
@pytest.mark.skipif(not BROWSER_AVAILABLE, reason="Браузер Edge/Chrome не найден")
def test_cdp_session_reuse_conditional_math_and_header_title(tmp_path: Path):
    """
    Проверяет переиспользование одной BrowserCDPSession для нескольких документов,
    отсутствие MathJax для документа без формул и опциональный верхний колонтитул.
    """
    plain_md = tmp_path / "plain.md"
    plain_md.write_text("# Простой документ\n\nНикаких формул и диаграмм.\n", encoding="utf-8")

    titled_md = tmp_path / "titled.md"
    titled_md.write_text(
        "---\ntitle: Заголовок в шапке\n---\n# Глава 1\n\nФормула $a + b = c$.\n",
        encoding="utf-8",
    )

    plain_pdf = tmp_path / "plain.pdf"
    titled_pdf = tmp_path / "titled.pdf"

    with BrowserCDPSession() as session:
        res1 = convert_md_to_pdf(
            plain_md,
            plain_pdf,
            renderer="cdp",
            offline=True,
            cdp_session=session,
        )
        assert session.is_running is True

        res2 = convert_md_to_pdf(
            titled_md,
            titled_pdf,
            renderer="cdp",
            offline=True,
            header_title=True,
            cdp_session=session,
        )
        assert session.is_running is True

    assert session.is_running is False

    assert res1.has_math is False
    assert res1.has_mermaid is False
    assert "MathJax-script" not in res1.html
    assert res1.title == "Простой документ"

    assert res2.has_math is True
    assert "MathJax-script" in res2.html
    assert res2.title == "Заголовок в шапке"

    m1 = extract_pdf_metrics(plain_pdf, expected_headings=["Простой документ"])
    assert m1["metadata"]["title"] == "Простой документ"
    assert m1["outline_titles"] == ["Простой документ"]
    assert m1["has_page_numbers"] is True

    reader2 = PdfReader(str(titled_pdf))
    page_text2 = reader2.pages[0].extract_text() or ""
    assert "Заголовок в шапке" in page_text2
    assert "1 / 1" in page_text2


@pytest.mark.pdf
@pytest.mark.skipif(not BROWSER_AVAILABLE, reason="Браузер Edge/Chrome не найден")
def test_cli_fallback_renderer_still_works_and_writes_metadata(tmp_path: Path):
    """Проверяет работоспособность fallback-рендерера renderer='cli' и запись PDF-метаданных."""
    md_path = tmp_path / "cli_doc.md"
    pdf_path = tmp_path / "cli_doc.pdf"
    md_path.write_text(
        "---\ntitle: CLI Fallback Test\nauthor: Bot\n---\n# Заголовок CLI\n\nТекст.\n",
        encoding="utf-8",
    )

    res = convert_md_to_pdf(md_path, pdf_path, renderer="cli", offline=True)
    assert res.renderer == "cli"
    assert pdf_path.is_file()

    metrics = extract_pdf_metrics(pdf_path, expected_headings=["Заголовок CLI"])
    assert metrics["page_count"] == 1
    assert metrics["missing_headings"] == []
    assert metrics["metadata"]["title"] == "CLI Fallback Test"
    assert metrics["metadata"]["author"] == "Bot"
