from __future__ import annotations

import json
from pathlib import Path
import pytest

from md_to_pdf import convert_md_to_pdf, render_markdown_file_to_html
from tests.regression.pdf_metrics import extract_html_metrics, extract_pdf_metrics

BASELINE_PATH = Path(__file__).with_name("baseline.json")
BASELINE_DATA = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
REFERENCE_PARAMS = [
    pytest.param(
        doc_key,
        doc_spec,
        id=doc_key,
        marks=pytest.mark.skipif(
            not Path(doc_spec["source_path"]).is_file(),
            reason=f"Эталонный файл отсутствует на этой машине: {doc_spec['source_path']}",
        ),
    )
    for doc_key, doc_spec in BASELINE_DATA["documents"].items()
]


@pytest.mark.parametrize(("doc_key", "doc_spec"), REFERENCE_PARAMS)
def test_reference_html_invariants(doc_key: str, doc_spec: dict):
    """Быстрая проверка HTML-инвариантов (без запуска браузера) по baseline.json."""
    source_path = Path(doc_spec["source_path"])
    expected_html = doc_spec["html"]

    full_html, has_mermaid, warnings = render_markdown_file_to_html(source_path)
    actual = extract_html_metrics(full_html, image_warnings=warnings)

    assert actual["image_warnings_count"] == 0, f"Предупреждения по картинкам: {warnings}"
    assert actual["unexpanded_tokens"] == [], f"Найдены нераскрытые токены: {actual['unexpanded_tokens']}"
    assert has_mermaid == expected_html["has_mermaid_script"]
    assert actual["has_math_script"] == expected_html["has_math_script"]
    assert actual["has_external_cdn"] is False
    assert actual["has_ready_hook"] is True
    assert actual["headings_count"] == expected_html["headings_count"]
    assert actual["headings"] == expected_html["headings"]
    assert actual["callouts_count"] == expected_html["callouts_count"]
    assert actual["mermaid_blocks_count"] == expected_html["mermaid_blocks_count"]
    assert actual["math_display_count"] == expected_html["math_display_count"]
    assert actual["math_inline_count"] == expected_html["math_inline_count"]
    assert actual["base64_images_count"] == expected_html["base64_images_count"]
    assert actual["html_sha256"] == expected_html["html_sha256"], (
        f"HTML для {doc_key} отличается от baseline.json"
    )


@pytest.mark.pdf
@pytest.mark.parametrize(("doc_key", "doc_spec"), REFERENCE_PARAMS)
def test_reference_pdf_matches_baseline(doc_key: str, doc_spec: dict, tmp_path: Path):
    """Полная регрессионная проверка генерации PDF (в строгом офлайн-режиме CDP) и сверка с baseline.json."""
    source_path = Path(doc_spec["source_path"])
    expected_html = doc_spec["html"]
    expected_pdf = doc_spec["pdf"]
    out_pdf = tmp_path / f"{doc_key}.pdf"

    result = convert_md_to_pdf(source_path, out_pdf, offline=True)

    assert result.output_path == out_pdf
    assert out_pdf.is_file()
    assert result.warnings == []
    assert result.has_mermaid == expected_html["has_mermaid_script"]
    assert result.has_math == expected_html["has_math_script"]
    assert result.renderer == "cdp"

    actual_pdf = extract_pdf_metrics(out_pdf, expected_headings=expected_html["headings"])

    assert actual_pdf["page_count"] == expected_pdf["page_count"]
    assert actual_pdf["link_annotations_total"] == expected_pdf["link_annotations_total"]
    assert actual_pdf["internal_link_annotations"] == expected_pdf["internal_link_annotations"]
    assert actual_pdf["internal_link_annotations"] > 0
    assert actual_pdf["unexpanded_tokens"] == []
    assert actual_pdf["raw_display_math_count"] == 0
    assert actual_pdf["raw_mermaid_markers"] == []
    assert actual_pdf["missing_headings"] == []
    assert actual_pdf["outline_count"] == expected_pdf["outline_count"]
    assert actual_pdf["outline_count"] > 0
    assert actual_pdf["metadata"]["title"] == expected_pdf["metadata_title"]
    assert actual_pdf["has_page_numbers"] is True
