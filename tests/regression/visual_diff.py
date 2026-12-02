from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys
from typing import Sequence

from PIL import Image, ImageChops, ImageDraw
import pypdfium2 as pdfium

_NATURAL_NUM_RE = re.compile(r"(\d+)")


@dataclass
class PageDiffMetrics:
    """Метрики визуального сравнения одной страницы PDF."""

    page_number: int
    width: int
    height: int
    changed_pixels: int
    total_pixels: int
    changed_percent: float
    mae: float
    status: str
    diff_image_path: str | None = None


@dataclass
class VisualDiffReport:
    """Сводный отчёт визуального сравнения двух PDF-документов."""

    reference: str
    candidate: str
    reference_pages: int
    candidate_pages: int
    dpi: int
    pixel_threshold: int
    max_changed_percent: float
    mean_changed_percent: float
    max_mae: float
    has_diff: bool
    pages: list[PageDiffMetrics]


def _natural_sort_key(path: Path) -> list[object]:
    parts = _NATURAL_NUM_RE.split(path.name.lower())
    return [int(p) if p.isdigit() else p for p in parts]


def render_pdf_to_images(
    pdf_path: str | Path,
    *,
    dpi: int = 150,
    pages: Sequence[int] | None = None,
) -> list[Image.Image]:
    """
    Рендерит страницы PDF-файла в список RGB-изображений Pillow с помощью pypdfium2.
    Параметр pages (при указании) задаёт 1-based номера страниц.
    """
    if dpi <= 0:
        raise ValueError(f"DPI должен быть положительным, получено: {dpi}")

    src = Path(pdf_path)
    if not src.is_file():
        raise FileNotFoundError(f"PDF-файл не найден: {src}")

    scale = dpi / 72.0
    images: list[Image.Image] = []
    try:
        doc = pdfium.PdfDocument(str(src))
    except pdfium.PdfiumError:
        from pypdf import PdfReader

        if len(PdfReader(str(src)).pages) == 0:
            return []
        raise
    try:
        total = len(doc)
        if pages is None:
            indices = list(range(total))
        else:
            indices = []
            for p in pages:
                if p < 1 or p > total:
                    raise ValueError(
                        f"Номер страницы {p} вне диапазона [1..{total}] для {src}"
                    )
                indices.append(p - 1)

        for idx in indices:
            page = doc[idx]
            bitmap = page.render(scale=scale)
            try:
                pil_img = bitmap.to_pil().convert("RGB")
                images.append(pil_img)
            finally:
                bitmap.close()
                page.close()
    finally:
        doc.close()

    return images


def save_pdf_pages_as_png(
    pdf_path: str | Path,
    out_dir: str | Path,
    *,
    dpi: int = 150,
    prefix: str = "page",
    pages: Sequence[int] | None = None,
) -> list[Path]:
    """Сохраняет страницы PDF как PNG в указанную директорию (например, .artifacts/visual_baseline/)."""
    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    images = render_pdf_to_images(pdf_path, dpi=dpi, pages=pages)
    saved: list[Path] = []
    for idx, img in enumerate(images, start=1):
        page_num = pages[idx - 1] if pages is not None else idx
        target = out_root / f"{prefix}_{page_num:03d}.png"
        img.save(target, format="PNG")
        saved.append(target)
    return saved


def load_reference_images(
    reference: str | Path,
    *,
    dpi: int = 150,
) -> list[Image.Image]:
    """Загружает эталонные страницы из PDF-файла или директории с PNG-снимками."""
    ref_path = Path(reference)
    if ref_path.is_dir():
        png_files = sorted(
            (p for p in ref_path.iterdir() if p.is_file() and p.suffix.lower() == ".png"),
            key=_natural_sort_key,
        )
        if not png_files:
            raise FileNotFoundError(f"В эталонной директории нет PNG-файлов: {ref_path}")
        images: list[Image.Image] = []
        for png in png_files:
            with Image.open(png) as opened:
                images.append(opened.convert("RGB"))
        return images
    return render_pdf_to_images(ref_path, dpi=dpi)


def _pad_to_canvas(img: Image.Image, width: int, height: int) -> Image.Image:
    if img.size == (width, height):
        return img.convert("RGB")
    canvas = Image.new("RGB", (width, height), (255, 255, 255))
    canvas.paste(img.convert("RGB"), (0, 0))
    return canvas


def _build_overlay_and_side_by_side(
    ref_img: Image.Image,
    cand_img: Image.Image,
    changed_mask: Image.Image,
) -> Image.Image:
    """Строит наглядное изображение [Эталон | Подсветка отличий | Кандидат]."""
    w, h = ref_img.size
    white_bg = Image.new("RGB", (w, h), (255, 255, 255))
    dimmed = Image.blend(white_bg, ref_img, 0.35)
    red_layer = Image.new("RGB", (w, h), (235, 36, 36))
    overlay = Image.composite(red_layer, dimmed, changed_mask)

    sep = 4
    total_w = w * 3 + sep * 2
    combined = Image.new("RGB", (total_w, h), (210, 214, 220))
    combined.paste(ref_img, (0, 0))
    combined.paste(overlay, (w + sep, 0))
    combined.paste(cand_img, (w * 2 + sep * 2, 0))

    draw = ImageDraw.Draw(combined)
    draw.rectangle([0, 0, w - 1, h - 1], outline=(180, 185, 192))
    draw.rectangle([w + sep, 0, w * 2 + sep - 1, h - 1], outline=(220, 60, 60))
    draw.rectangle([w * 2 + sep * 2, 0, total_w - 1, h - 1], outline=(180, 185, 192))
    return combined


def compare_images(
    ref_img: Image.Image,
    cand_img: Image.Image,
    *,
    pixel_threshold: int = 5,
    render_diff_image: bool = True,
) -> tuple[float, float, int, int, bool, Image.Image | None]:
    """
    Попиксельно сравнивает два RGB-изображения.
    Возвращает (changed_percent, mae, changed_pixels, total_pixels, size_mismatch, diff_image).
    """
    if pixel_threshold < 0 or pixel_threshold > 255:
        raise ValueError(f"pixel_threshold должен быть в [0..255], получено: {pixel_threshold}")

    size_mismatch = ref_img.size != cand_img.size
    width = max(ref_img.width, cand_img.width)
    height = max(ref_img.height, cand_img.height)
    ref_norm = _pad_to_canvas(ref_img, width, height)
    cand_norm = _pad_to_canvas(cand_img, width, height)

    diff = ImageChops.difference(ref_norm, cand_norm)
    r_ch, g_ch, b_ch = diff.split()
    max_channel_diff = ImageChops.lighter(ImageChops.lighter(r_ch, g_ch), b_ch)
    changed_mask = max_channel_diff.point(lambda v: 255 if v > pixel_threshold else 0)

    total_pixels = width * height
    changed_pixels = int(changed_mask.histogram()[255]) if total_pixels else 0
    changed_percent = round((changed_pixels / total_pixels) * 100.0, 4) if total_pixels else 0.0

    # diff.histogram() для RGB содержит 768 корзин: R[0..255], G[0..255], B[0..255].
    hist = diff.histogram()
    abs_sum = sum((idx % 256) * count for idx, count in enumerate(hist))
    mae = round(abs_sum / (total_pixels * 3), 4) if total_pixels else 0.0

    diff_img: Image.Image | None = None
    if render_diff_image and (changed_pixels > 0 or size_mismatch):
        diff_img = _build_overlay_and_side_by_side(ref_norm, cand_norm, changed_mask)

    return changed_percent, mae, changed_pixels, total_pixels, size_mismatch, diff_img


def compare_pdfs(
    reference: str | Path,
    candidate: str | Path,
    *,
    out_dir: str | Path | None = None,
    dpi: int = 150,
    pixel_threshold: int = 5,
    save_all: bool = False,
) -> VisualDiffReport:
    """
    Сравнивает эталон (PDF или папку с PNG) и кандидатный PDF постранично.
    Сохраняет diff-изображения для изменённых страниц (или всех при save_all=True) и report.json в out_dir.
    """
    ref_images = load_reference_images(reference, dpi=dpi)
    cand_images = render_pdf_to_images(candidate, dpi=dpi)

    out_root = Path(out_dir) if out_dir is not None else None
    if out_root is not None:
        out_root.mkdir(parents=True, exist_ok=True)

    max_pages = max(len(ref_images), len(cand_images))
    page_metrics: list[PageDiffMetrics] = []

    for idx in range(max_pages):
        page_num = idx + 1
        has_ref = idx < len(ref_images)
        has_cand = idx < len(cand_images)

        if has_ref and has_cand:
            ref_img = ref_images[idx]
            cand_img = cand_images[idx]
            need_img = out_root is not None
            changed_pct, mae, changed_px, total_px, size_mismatch, diff_img = compare_images(
                ref_img,
                cand_img,
                pixel_threshold=pixel_threshold,
                render_diff_image=need_img,
            )
            if size_mismatch:
                status = "size_mismatch"
            elif changed_px > 0:
                status = "changed"
            else:
                status = "match"

            if out_root is not None and save_all and diff_img is None:
                empty_mask = Image.new("L", ref_img.size, 0)
                diff_img = _build_overlay_and_side_by_side(ref_img, cand_img, empty_mask)
        elif has_ref:
            ref_img = ref_images[idx]
            blank = Image.new("RGB", ref_img.size, (255, 255, 255))
            changed_pct, mae, changed_px, total_px, _, diff_img = compare_images(
                ref_img,
                blank,
                pixel_threshold=pixel_threshold,
                render_diff_image=(out_root is not None),
            )
            if out_root is not None and diff_img is None:
                full_mask = Image.new("L", ref_img.size, 255)
                diff_img = _build_overlay_and_side_by_side(ref_img, blank, full_mask)
            changed_pct = 100.0
            changed_px = total_px
            status = "missing_candidate"
        else:
            cand_img = cand_images[idx]
            blank = Image.new("RGB", cand_img.size, (255, 255, 255))
            changed_pct, mae, changed_px, total_px, _, diff_img = compare_images(
                blank,
                cand_img,
                pixel_threshold=pixel_threshold,
                render_diff_image=(out_root is not None),
            )
            if out_root is not None and diff_img is None:
                full_mask = Image.new("L", cand_img.size, 255)
                diff_img = _build_overlay_and_side_by_side(blank, cand_img, full_mask)
            changed_pct = 100.0
            changed_px = total_px
            status = "missing_reference"

        diff_path_str: str | None = None
        if out_root is not None and diff_img is not None and (save_all or status != "match"):
            diff_file = out_root / f"diff_page_{page_num:03d}.png"
            diff_img.save(diff_file, format="PNG")
            diff_path_str = str(diff_file)

        width = (
            max(ref_images[idx].width if has_ref else 0, cand_images[idx].width if has_cand else 0)
        )
        height = (
            max(ref_images[idx].height if has_ref else 0, cand_images[idx].height if has_cand else 0)
        )
        page_metrics.append(
            PageDiffMetrics(
                page_number=page_num,
                width=width,
                height=height,
                changed_pixels=changed_px,
                total_pixels=total_px,
                changed_percent=changed_pct,
                mae=mae,
                status=status,
                diff_image_path=diff_path_str,
            )
        )

    max_changed = max((m.changed_percent for m in page_metrics), default=0.0)
    mean_changed = round(
        sum(m.changed_percent for m in page_metrics) / len(page_metrics), 4
    ) if page_metrics else 0.0
    max_mae = max((m.mae for m in page_metrics), default=0.0)
    has_diff = any(m.status != "match" for m in page_metrics)

    report = VisualDiffReport(
        reference=str(reference),
        candidate=str(candidate),
        reference_pages=len(ref_images),
        candidate_pages=len(cand_images),
        dpi=dpi,
        pixel_threshold=pixel_threshold,
        max_changed_percent=max_changed,
        mean_changed_percent=mean_changed,
        max_mae=max_mae,
        has_diff=has_diff,
        pages=page_metrics,
    )

    if out_root is not None:
        report_file = out_root / "report.json"
        report_file.write_text(
            json.dumps(asdict(report), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tests.regression.visual_diff",
        description="Визуальное попиксельное сравнение двух PDF (или PDF против папки с эталонными PNG).",
    )
    parser.add_argument(
        "reference",
        help="Эталонный PDF-файл или директория с PNG-страницами.",
    )
    parser.add_argument(
        "candidate",
        nargs="?",
        default=None,
        help="Проверяемый PDF-файл (опционально при использовании --export-baseline).",
    )
    parser.add_argument(
        "--out-dir",
        default=".artifacts/visual_diff",
        help="Директория для diff-PNG и report.json (по умолчанию: .artifacts/visual_diff).",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=150,
        help="Разрешение рендеринга страниц PDF в PNG (по умолчанию: 150).",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=5,
        help="Допустимая разница канала RGB [0..255] без учёта в diff (по умолчанию: 5).",
    )
    parser.add_argument(
        "--max-diff-percent",
        type=float,
        default=None,
        help="Порог процента отличий; при превышении процесс завершится с кодом 1.",
    )
    parser.add_argument(
        "--save-all",
        action="store_true",
        help="Сохранять diff-PNG даже для полностью совпадающих страниц.",
    )
    parser.add_argument(
        "--export-baseline",
        default=None,
        help="Сохранить страницы reference PDF в PNG в указанную директорию и выйти.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.export_baseline is not None:
        saved = save_pdf_pages_as_png(args.reference, args.export_baseline, dpi=args.dpi)
        print(f"Сохранено эталонных PNG-страниц: {len(saved)} -> {args.export_baseline}")
        return 0

    if not args.candidate:
        parser.error("Укажите путь к candidate.pdf (или используйте --export-baseline).")

    report = compare_pdfs(
        args.reference,
        args.candidate,
        out_dir=args.out_dir,
        dpi=args.dpi,
        pixel_threshold=args.threshold,
        save_all=args.save_all,
    )

    print(
        f"Сравнение: {report.reference} ({report.reference_pages} стр.) "
        f"vs {report.candidate} ({report.candidate_pages} стр.)"
    )
    print(
        f"Макс. отличия: {report.max_changed_percent:.4f}%, "
        f"среднее: {report.mean_changed_percent:.4f}%, макс. MAE: {report.max_mae:.4f}"
    )
    for page in report.pages:
        extra = f" -> {page.diff_image_path}" if page.diff_image_path else ""
        print(
            f"  стр. {page.page_number:03d}: [{page.status}] "
            f"diff={page.changed_percent:.4f}%, mae={page.mae:.4f}{extra}"
        )

    if args.max_diff_percent is not None and report.max_changed_percent > args.max_diff_percent:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
