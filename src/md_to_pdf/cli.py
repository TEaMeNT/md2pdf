from __future__ import annotations

import argparse
import sys
from typing import Sequence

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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    convert_md_to_pdf(args.input_md, args.output_pdf)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
