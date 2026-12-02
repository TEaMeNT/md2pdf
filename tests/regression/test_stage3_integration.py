from __future__ import annotations

import base64
from pathlib import Path
from pypdf import PdfReader
import pytest

from md_to_pdf import (
    AVAILABLE_THEMES,
    BrowserCDPSession,
    cli,
    convert_md_to_pdf,
    download_all_assets,
)
from md_to_pdf.renderers.browser_cli import get_browser_path
from tests.regression.pdf_metrics import extract_pdf_metrics

BROWSER_AVAILABLE = get_browser_path() is not None
_PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def test_stage3_e2e_toml_yaml_cli_precedence_html_only_and_strict(tmp_path: Path):
    """Проверка end-to-end приоритета md2pdf.toml < YAML pdf: < CLI, --html-only и --strict."""
    vault = tmp_path / "vault"
    attachments = vault / "attachments"
    docs = vault / "notes"
    attachments.mkdir(parents=True)
    docs.mkdir(parents=True)

    (attachments / "pixel.png").write_bytes(_PNG_1X1)
    (docs / "Included Note.md").write_text(
        "---\ntitle: Included\n---\n## Секция включения\n\nТекст из заметки.\n",
        encoding="utf-8",
    )

    custom_css = vault / "override.css"
    custom_css.write_text("body { letter-spacing: 0.02em; }", encoding="utf-8")

    (vault / "md2pdf.toml").write_text(
        (
            "[md2pdf]\n"
            'theme = "academic"\n'
            'page_size = "A5"\n'
            "toc = true\n"
            f'vault_root = "{vault.as_posix()}"\n'
            f'css = "{custom_css.as_posix()}"\n'
        ),
        encoding="utf-8",
    )

    main_md = docs / "report.md"
    main_md.write_text(
        (
            "---\n"
            "title: Сводный отчёт\n"
            "author: Мария\n"
            "date: 2026-12-02\n"
            "description: Тест Stage 3\n"
            "tags: [stage3, obsidian]\n"
            "pdf:\n"
            '  theme: compact\n'
            "  frontmatter_header: true\n"
            "  embed_notes: true\n"
            "---\n\n"
            "# Заголовок документа\n\n"
            "## Задачи и разметка\n\n"
            "- [x] Готово\n"
            "- [ ] В процессе\n\n"
            "Текст с ~~зачёркиванием~~ и сноской[^note1].\n\n"
            "![[pixel.png]]\n\n"
            "![[Included Note#Секция включения]]\n\n"
            "[^note1]: Пояснение к сноске.\n"
        ),
        encoding="utf-8",
    )

    # 1. --html-only без --theme: YAML pdf.theme (compact) перекрывает md2pdf.toml (academic)
    out_html_dir = tmp_path / "out_html"
    rc = cli.main(
        [
            str(main_md),
            "--config",
            str(vault / "md2pdf.toml"),
            "--out-dir",
            str(out_html_dir),
            "--html-only",
            "--strict",
        ]
    )
    assert rc == 0
    html_out = (out_html_dir / "report.html").read_text(encoding="utf-8")
    assert 'class="frontmatter-header"' in html_out
    assert 'class="auto-toc"' in html_out
    assert 'class="task-list-item task-list-item-checked"' in html_out
    assert "<del>зачёркиванием</del>" in html_out
    assert "Текст из заметки." in html_out
    assert "data:image/png;base64," in html_out
    assert "letter-spacing: 0.02em;" in html_out
    assert "size: A5;" in html_out
    assert "font-size: 9.5pt;" in html_out  # compact theme

    # 2. CLI --theme dark перекрывает YAML pdf.theme (compact)
    rc_dark = cli.main(
        [
            str(main_md),
            "--config",
            str(vault / "md2pdf.toml"),
            "--out-dir",
            str(out_html_dir),
            "--theme",
            "dark",
            "--html-only",
        ]
    )
    assert rc_dark == 0
    dark_html = (out_html_dir / "report.html").read_text(encoding="utf-8")
    assert "background-color: #0d1117;" in dark_html

    # 3. --strict возвращает ненулевой код при битой картинке или якоре
    broken_md = docs / "broken.md"
    broken_md.write_text("# Broken\n\n![missing](missing_img.png)\n\n[Bad](#no-such-anchor)\n", encoding="utf-8")
    rc_strict = cli.main([str(broken_md), "--out-dir", str(out_html_dir), "--html-only", "--strict"])
    assert rc_strict == 2


@pytest.mark.pdf
@pytest.mark.skipif(not BROWSER_AVAILABLE, reason="Браузер Edge/Chrome не найден")
def test_stage3_batch_recursive_reuses_single_cdp_session_and_keep_html(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Пакетная рекурсивная конвертация с --out-dir переиспользует одну BrowserCDPSession и сохраняет sidecar HTML."""
    download_all_assets()

    src_dir = tmp_path / "docs"
    nested = src_dir / "sub"
    nested.mkdir(parents=True)
    (src_dir / "one.md").write_text("# One\n\n- [x] Task one\n", encoding="utf-8")
    (nested / "two.md").write_text("# Two\n\n~~Old~~ New.\n", encoding="utf-8")

    out_dir = tmp_path / "pdfs"
    starts = {"count": 0}
    orig_start = BrowserCDPSession.start

    def counting_start(self: BrowserCDPSession) -> None:
        starts["count"] += 1
        orig_start(self)

    monkeypatch.setattr(BrowserCDPSession, "start", counting_start)

    rc = cli.main(
        [
            str(src_dir),
            "--recursive",
            "--out-dir",
            str(out_dir),
            "--offline",
            "--keep-html",
            "--strict",
        ]
    )
    assert rc == 0
    assert starts["count"] == 1

    pdf1 = out_dir / "one.pdf"
    pdf2 = out_dir / "sub" / "two.pdf"
    assert pdf1.is_file()
    assert pdf2.is_file()
    assert (out_dir / "one.html").is_file()
    assert (out_dir / "sub" / "two.html").is_file()

    m1 = extract_pdf_metrics(pdf1, expected_headings=["One"])
    m2 = extract_pdf_metrics(pdf2, expected_headings=["Two"])
    assert m1["missing_headings"] == []
    assert m2["missing_headings"] == []


@pytest.mark.pdf
@pytest.mark.skipif(not BROWSER_AVAILABLE, reason="Браузер Edge/Chrome не найден")
def test_stage3_all_themes_page_options_and_extended_obsidian_pdf(tmp_path: Path):
    """End-to-end проверка всех 4 тем, параметров страницы и расширенного Markdown в PDF."""
    download_all_assets()

    md_path = tmp_path / "showcase.md"
    md_path.write_text(
        (
            "---\n"
            "title: Stage 3 Showcase\n"
            "author: Author\n"
            "date: 2026-12-02\n"
            "description: Демонстрация тем и синтаксиса\n"
            "tags: [pdf, themes]\n"
            "---\n\n"
            "# Основной раздел\n\n"
            "## Чеклисты и текст\n\n"
            "- [x] Выполнено\n"
            "- [ ] Осталось\n\n"
            "Обычный текст и ~~устаревший фрагмент~~ со сноской[^1].\n\n"
            "## Формула и таблица\n\n"
            "Инлайн $E = mc^2$.\n\n"
            "| Поле | Значение |\n"
            "| --- | --- |\n"
            "| Тема | ok |\n\n"
            "[^1]: Текст первой сноски.\n"
        ),
        encoding="utf-8",
    )
    custom_css_file = tmp_path / "extra.css"
    custom_css_file.write_text("h2 { letter-spacing: 0.01em; }", encoding="utf-8")

    with BrowserCDPSession() as session:
        for theme in AVAILABLE_THEMES:
            out_pdf = tmp_path / f"showcase_{theme}.pdf"
            res = convert_md_to_pdf(
                md_path,
                out_pdf,
                offline=True,
                theme=theme,
                page_size="Letter" if theme == "academic" else "A4",
                landscape=(theme == "compact"),
                margin="15mm",
                custom_css=custom_css_file.read_text(encoding="utf-8"),
                auto_toc=True,
                show_frontmatter_header=True,
                cdp_session=session,
            )
            assert res.output_path.is_file()
            assert res.warnings == []

            metrics = extract_pdf_metrics(
                out_pdf,
                expected_headings=["Основной раздел", "Чеклисты и текст", "Формула и таблица"],
            )
            assert metrics["missing_headings"] == []
            assert metrics["unexpanded_tokens"] == []
            assert metrics["raw_display_math_count"] == 0
            assert metrics["outline_count"] == 3
            assert metrics["internal_link_annotations"] >= 2

            reader = PdfReader(str(out_pdf))
            box = reader.pages[0].mediabox
            width_pt = float(box.width)
            height_pt = float(box.height)
            if theme == "academic":
                # Letter portrait (~612 x 792 pt)
                assert 605 <= width_pt <= 620
                assert 785 <= height_pt <= 800
            elif theme == "compact":
                # A4 landscape (~842 x 595 pt)
                assert width_pt > height_pt
                assert 835 <= width_pt <= 850
