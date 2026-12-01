from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path

from md_to_pdf.pipeline.postprocess import embed_images_as_base64
from md_to_pdf.pipeline.render_html import build_full_html, protect_math_and_render
from md_to_pdf.renderers.browser_cli import get_browser_path, render_html_to_pdf


@dataclass
class ConversionResult:
    """Структурированный результат конвертации Markdown -> PDF."""

    input_path: Path
    output_path: Path
    browser_path: str
    has_mermaid: bool
    warnings: list[str] = field(default_factory=list)
    html: str = ""


def render_markdown_file_to_html(md_file_path: str | os.PathLike[str]) -> tuple[str, bool, list[str]]:
    """
    Читает Markdown-файл и собирает итоговый автономный HTML без запуска браузера.
    Возвращает кортеж (full_html, has_mermaid, warnings).
    """
    md_path_str = os.fspath(md_file_path)
    if not os.path.isfile(md_path_str):
        raise FileNotFoundError(f"Файл {md_path_str} не найден!")

    abs_md_path = os.path.abspath(md_path_str)
    base_dir = os.path.dirname(abs_md_path)

    with open(abs_md_path, 'r', encoding='utf-8') as f:
        md_text = f.read()

    warnings: list[str] = []
    html_body, has_mermaid = protect_math_and_render(md_text)
    html_body = embed_images_as_base64(html_body, base_dir, warnings=warnings)
    full_html = build_full_html(
        html_body,
        title=os.path.basename(abs_md_path),
        has_mermaid=has_mermaid,
    )
    return full_html, has_mermaid, warnings


def convert_md_to_pdf(
    md_file_path: str | os.PathLike[str],
    output_pdf_path: str | os.PathLike[str] | None = None,
) -> ConversionResult:
    """Конвертирует Markdown-файл в PDF и возвращает ConversionResult."""
    md_path_str = os.fspath(md_file_path)
    if not os.path.isfile(md_path_str):
        raise FileNotFoundError(f"Файл {md_path_str} не найден!")

    abs_md_path = os.path.abspath(md_path_str)
    if output_pdf_path is None:
        abs_pdf_path = os.path.splitext(abs_md_path)[0] + ".pdf"
    else:
        abs_pdf_path = os.path.abspath(os.fspath(output_pdf_path))

    browser_path = get_browser_path()
    if not browser_path:
        raise RuntimeError("Не найден браузер Edge или Chrome для генерации PDF.")

    print(f"Чтение файла: {abs_md_path}")
    full_html, has_mermaid, warnings = render_markdown_file_to_html(abs_md_path)

    temp_html_path = os.path.splitext(abs_md_path)[0] + "_temp_export.html"
    render_html_to_pdf(
        full_html,
        temp_html_path,
        abs_pdf_path,
        has_mermaid=has_mermaid,
        browser_path=browser_path,
    )

    return ConversionResult(
        input_path=Path(abs_md_path),
        output_path=Path(abs_pdf_path),
        browser_path=browser_path,
        has_mermaid=has_mermaid,
        warnings=warnings,
        html=full_html,
    )
