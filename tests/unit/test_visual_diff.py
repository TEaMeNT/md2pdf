from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from pypdf import PdfWriter
import pytest

from tests.regression import visual_diff


def _create_single_page_pdf(
    pdf_path: Path,
    *,
    width_px: int = 300,
    height_px: int = 400,
    bg_rgb: tuple[int, int, int] = (255, 255, 255),
    rect: tuple[int, int, int, int] = (40, 40, 140, 120),
    rect_rgb: tuple[int, int, int] = (20, 40, 120),
) -> None:
    """Создаёт минимальный валидный одностраничный PDF из растрового изображения."""
    img = Image.new("RGB", (width_px, height_px), bg_rgb)
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    draw.rectangle(list(rect), fill=rect_rgb)
    img.save(pdf_path, format="PDF", resolution=72.0)


def _create_two_page_pdf(pdf_path: Path) -> None:
    p1 = Image.new("RGB", (200, 260), (255, 255, 255))
    p2 = Image.new("RGB", (200, 260), (240, 240, 240))
    p1.save(pdf_path, format="PDF", save_all=True, append_images=[p2], resolution=72.0)


def test_visual_diff_identical_pdfs_return_zero_diff(tmp_path: Path):
    ref_pdf = tmp_path / "ref.pdf"
    cand_pdf = tmp_path / "cand.pdf"
    diff_dir = tmp_path / "diff_out"

    _create_single_page_pdf(ref_pdf)
    _create_single_page_pdf(cand_pdf)

    report = visual_diff.compare_pdfs(ref_pdf, cand_pdf, out_dir=diff_dir, dpi=72)

    assert report.reference_pages == 1
    assert report.candidate_pages == 1
    assert report.max_changed_percent == 0.0
    assert report.mean_changed_percent == 0.0
    assert report.max_mae == 0.0
    assert report.has_diff is False
    assert len(report.pages) == 1
    assert report.pages[0].status == "match"
    assert report.pages[0].diff_image_path is None
    assert not (diff_dir / "diff_page_001.png").exists()
    assert (diff_dir / "report.json").is_file()


def test_visual_diff_detects_changed_region_and_writes_diff_png(tmp_path: Path):
    ref_pdf = tmp_path / "ref.pdf"
    cand_pdf = tmp_path / "cand.pdf"
    diff_dir = tmp_path / "diff_out"

    _create_single_page_pdf(ref_pdf, rect=(40, 40, 140, 120), rect_rgb=(20, 40, 120))
    _create_single_page_pdf(cand_pdf, rect=(40, 40, 200, 180), rect_rgb=(180, 30, 30))

    report = visual_diff.compare_pdfs(ref_pdf, cand_pdf, out_dir=diff_dir, dpi=72)

    assert report.has_diff is True
    assert report.max_changed_percent > 5.0
    assert report.max_mae > 1.0
    assert report.pages[0].status == "changed"
    diff_png = diff_dir / "diff_page_001.png"
    assert diff_png.is_file()
    assert report.pages[0].diff_image_path == str(diff_png)

    with Image.open(diff_png) as img:
        # 3 панели side-by-side: ширина должна быть больше 3 * 300
        assert img.width > 900
        assert img.height == 400

    saved_report = json.loads((diff_dir / "report.json").read_text(encoding="utf-8"))
    assert saved_report["has_diff"] is True
    assert saved_report["pages"][0]["status"] == "changed"


def test_visual_diff_baseline_directory_and_page_count_mismatch(tmp_path: Path):
    ref_pdf = tmp_path / "ref_one.pdf"
    cand_pdf = tmp_path / "cand_two.pdf"
    baseline_dir = tmp_path / "baseline_pngs"
    diff_dir = tmp_path / "diff_out"

    _create_single_page_pdf(ref_pdf, width_px=200, height_px=260, rect=(10, 10, 50, 50))
    _create_two_page_pdf(cand_pdf)

    rc_export = visual_diff.main(
        [str(ref_pdf), "--export-baseline", str(baseline_dir), "--dpi", "72"]
    )
    assert rc_export == 0
    assert (baseline_dir / "page_001.png").is_file()

    rc_diff = visual_diff.main(
        [
            str(baseline_dir),
            str(cand_pdf),
            "--out-dir",
            str(diff_dir),
            "--dpi",
            "72",
            "--max-diff-percent",
            "0.5",
        ]
    )
    assert rc_diff == 1
    assert (diff_dir / "diff_page_002.png").is_file()
    report_data = json.loads((diff_dir / "report.json").read_text(encoding="utf-8"))
    assert report_data["reference_pages"] == 1
    assert report_data["candidate_pages"] == 2
    assert report_data["pages"][1]["status"] == "missing_reference"
    assert report_data["pages"][1]["changed_percent"] == 100.0


def test_visual_diff_handles_empty_pdf_gracefully(tmp_path: Path):
    empty_pdf = tmp_path / "empty.pdf"
    writer = PdfWriter()
    with open(empty_pdf, "wb") as f:
        writer.write(f)

    with pytest.raises(FileNotFoundError):
        visual_diff.load_reference_images(tmp_path / "missing_dir")

    images = visual_diff.render_pdf_to_images(empty_pdf)
    assert images == []
