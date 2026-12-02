from __future__ import annotations

import argparse
import sys
from typing import Sequence

from md_to_pdf.assets import download_all_assets
from md_to_pdf.converter import convert_md_to_pdf


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md2pdf",
        description="Конвертер Markdown (включая Obsidian, MathJax и Mermaid) в PDF.",
    )
    parser.add_argument(
        "input_md",
        nargs="?",
        default="theory 5.md",
        help="Путь к входному Markdown-файлу (по умолчанию: theory 5.md).",
    )
    parser.add_argument(
        "output_pdf",
        nargs="?",
        default=None,
        help="Путь к выходному PDF-файлу (по умолчанию: рядом с входным файлом).",
    )
    parser.add_argument(
        "--renderer",
        choices=("cdp", "cli"),
        default="cdp",
        help="Движок печати PDF: 'cdp' (по умолчанию, Chrome DevTools Protocol) или 'cli' (fallback).",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Строгий офлайн-режим: запретить скачивание ассетов и внешние сетевые запросы.",
    )
    parser.add_argument(
        "--no-header-footer",
        action="store_true",
        help="Отключить колонтитулы и нумерацию страниц в PDF.",
    )
    parser.add_argument(
        "--header-title",
        action="store_true",
        help="Отображать название документа в верхнем колонтитуле.",
    )
    parser.add_argument(
        "--download-assets",
        action="store_true",
        help="Скачать и проверить по SHA-256 локальные офлайн-ассеты (MathJax и Mermaid) и выйти.",
    )
    parser.add_argument(
        "--assets-dir",
        default=None,
        help="Переопределить директорию локального кеша офлайн-ассетов.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.download_assets:
        downloaded = download_all_assets(assets_dir=args.assets_dir)
        for name, path in downloaded.items():
            print(f"Ассет '{name}' готов: {path}")
        return 0

    convert_md_to_pdf(
        args.input_md,
        args.output_pdf,
        renderer=args.renderer,
        offline=args.offline,
        display_header_footer=not args.no_header_footer,
        header_title=args.header_title,
        assets_dir=args.assets_dir,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
