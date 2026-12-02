from __future__ import annotations

import argparse
from contextlib import ExitStack
import glob
import os
from pathlib import Path
import sys
import time
from typing import Any, Iterable, Sequence

from md_to_pdf.assets import download_all_assets
from md_to_pdf.config import (
    AVAILABLE_PAGE_SIZES,
    AVAILABLE_RENDERERS,
    AVAILABLE_THEMES,
    ConversionConfig,
    find_config_file,
    resolve_conversion_config,
)
from md_to_pdf.converter import convert_md_to_pdf, render_markdown_document
from md_to_pdf.pipeline.frontmatter import parse_yaml_frontmatter
from md_to_pdf.pipeline.postprocess import build_vault_file_index
from md_to_pdf.renderers.browser_cdp import BrowserCDPSession

_GLOB_CHARS: frozenset[str] = frozenset({"*", "?", "["})
_PAGE_SIZE_LOOKUP: dict[str, str] = {size.lower(): size for size in AVAILABLE_PAGE_SIZES}


def _normalize_page_size_arg(value: str) -> str:
    return _PAGE_SIZE_LOOKUP.get(value.strip().lower(), value)


def _is_single_output_pair(
    inputs: Sequence[str],
    *,
    out_dir: str | None,
    recursive: bool,
    output: str | None,
) -> bool:
    return (
        len(inputs) == 2
        and inputs[1].lower().endswith((".pdf", ".html"))
        and not Path(inputs[1]).is_dir()
        and not out_dir
        and not recursive
        and output is None
    )


class _MD2PDFArgumentParser(argparse.ArgumentParser):
    """Сохраняет атрибуты args.input_md и args.output_pdf для обратной совместимости."""

    def parse_known_args(
        self,
        args: Sequence[str] | None = None,
        namespace: argparse.Namespace | None = None,
    ) -> tuple[argparse.Namespace, list[str]]:
        ns, remaining = super().parse_known_args(args=args, namespace=namespace)
        inputs = list(getattr(ns, "inputs", []) or [])
        ns.input_md = inputs[0] if inputs else "theory 5.md"
        if _is_single_output_pair(
            inputs,
            out_dir=getattr(ns, "out_dir", None),
            recursive=bool(getattr(ns, "recursive", False)),
            output=getattr(ns, "output", None),
        ):
            ns.output_pdf = inputs[1]
        else:
            ns.output_pdf = getattr(ns, "output", None)
        return ns, remaining


def build_parser() -> argparse.ArgumentParser:
    parser = _MD2PDFArgumentParser(
        prog="md2pdf",
        description="Конвертер Markdown (включая Obsidian, MathJax и Mermaid) в PDF.",
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        help="Входные .md файлы, директории или glob-паттерны (по умолчанию: theory 5.md), "
        "либо 'input.md output.pdf' для одиночной конвертации.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Явный путь к выходному файлу (для одного входного файла).",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Директория для сохранения результатов (сохраняет структуру подпапок).",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="Рекурсивный поиск *.md при передаче директорий.",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Путь к TOML-файлу конфигурации (по умолчанию ищется md2pdf.toml).",
    )
    parser.add_argument(
        "--renderer",
        choices=AVAILABLE_RENDERERS,
        default=None,
        help="Движок печати PDF: 'cdp' (по умолчанию, Chrome DevTools Protocol) или 'cli' (fallback).",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        default=None,
        help="Строгий офлайн-режим: запретить скачивание ассетов и внешние сетевые запросы.",
    )
    parser.add_argument(
        "--no-header-footer",
        action="store_true",
        default=None,
        help="Отключить колонтитулы и нумерацию страниц в PDF.",
    )
    parser.add_argument(
        "--header-title",
        action="store_true",
        default=None,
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
    parser.add_argument(
        "--theme",
        type=str.lower,
        choices=AVAILABLE_THEMES,
        default=None,
        help="Тема оформления документа: github, academic, compact, dark.",
    )
    parser.add_argument(
        "--css",
        default=None,
        help="Путь к пользовательскому CSS-файлу.",
    )
    parser.add_argument(
        "--page-size",
        type=_normalize_page_size_arg,
        choices=AVAILABLE_PAGE_SIZES,
        default=None,
        help="Размер страницы PDF: A4, Letter, A5.",
    )
    parser.add_argument(
        "--landscape",
        action="store_true",
        default=None,
        help="Альбомная ориентация страницы.",
    )
    parser.add_argument(
        "--margin",
        default=None,
        help="Поля страницы CSS @page (например, '15mm 20mm').",
    )
    parser.add_argument(
        "--toc",
        action="store_true",
        default=None,
        help="Автоматически вставлять оглавление документа.",
    )
    parser.add_argument(
        "--frontmatter-header",
        action="store_true",
        default=None,
        help="Рендерить блок метаданных YAML frontmatter в шапке документа.",
    )
    parser.add_argument(
        "--vault-root",
        default=None,
        help="Корневая директория Obsidian vault для разрешения ссылок и заметок.",
    )
    parser.add_argument(
        "--embed-notes",
        action="store_true",
        default=None,
        help="Разворачивать встроенные заметки ![[note]] из vault.",
    )
    parser.add_argument(
        "--keep-html",
        action="store_true",
        default=None,
        help="Сохранять промежуточный автономный HTML рядом с выходным PDF.",
    )
    parser.add_argument(
        "--html-only",
        action="store_true",
        default=None,
        help="Экспортировать только автономный HTML без генерации PDF и запуска браузера.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        default=None,
        help="Завершаться с ненулевым кодом (2) при наличии предупреждений конвертации.",
    )
    parser.add_argument(
        "-w",
        "--watch",
        action="store_true",
        help="Наблюдать за изменениями входного файла (и конфига/CSS) и пересобирать автоматически.",
    )
    parser.add_argument(
        "--watch-interval",
        type=float,
        default=0.5,
        help="Интервал опроса файлов в режиме --watch (в секундах, по умолчанию: 0.5).",
    )
    return parser


def _has_glob(pattern: str) -> bool:
    return any(ch in _GLOB_CHARS for ch in pattern)


def _glob_base_dir(pattern: str) -> Path:
    prefix_parts: list[str] = []
    for part in Path(pattern).parts:
        if _has_glob(part):
            break
        prefix_parts.append(part)
    if not prefix_parts:
        return Path.cwd().resolve()
    base = Path(*prefix_parts)
    if base.is_file():
        base = base.parent
    return base.resolve()


def collect_input_files(
    inputs: Sequence[str],
    *,
    recursive: bool = False,
) -> list[tuple[Path, Path]]:
    """
    Собирает входные Markdown-файлы из списка файлов, директорий и glob-паттернов.
    Возвращает дедуплицированный список пар (resolved_file_path, base_dir).
    """
    collected: list[tuple[Path, Path]] = []
    seen: set[Path] = set()

    def _add(file_path: Path, base_dir: Path) -> None:
        resolved = file_path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            collected.append((resolved, base_dir))

    for raw in inputs:
        if _has_glob(raw):
            glob_base = _glob_base_dir(raw)
            matches = sorted(Path(m) for m in glob.glob(raw, recursive=True))
            for match_path in matches:
                if match_path.is_file() and match_path.suffix.lower() in (".md", ".markdown"):
                    _add(match_path, glob_base)
            continue

        candidate = Path(raw)
        if candidate.is_dir():
            dir_base = candidate.resolve()
            pattern_iter = candidate.rglob("*.md") if recursive else candidate.glob("*.md")
            for md_file in sorted(pattern_iter):
                if md_file.is_file():
                    _add(md_file, dir_base)
        elif candidate.is_file():
            resolved_file = candidate.resolve()
            _add(resolved_file, resolved_file.parent)
        else:
            raise FileNotFoundError(f"Входной файл или директория не найдены: {raw}")

    if not collected:
        raise FileNotFoundError("Не найдено ни одного Markdown-файла для конвертации.")

    return collected


def resolve_output_path(
    input_path: Path,
    *,
    base_dir: Path | None = None,
    out_dir: str | os.PathLike[str] | None = None,
    explicit_output: str | os.PathLike[str] | None = None,
    html_only: bool = False,
) -> Path:
    """Вычисляет путь к выходному файлу (.pdf или .html) с учётом --out-dir и поддиректорий."""
    if explicit_output is not None:
        return Path(explicit_output).resolve()

    suffix = ".html" if html_only else ".pdf"
    if out_dir is not None:
        out_root = Path(out_dir).resolve()
        if base_dir is not None:
            try:
                rel = input_path.resolve().relative_to(base_dir.resolve())
            except ValueError:
                rel = Path(input_path.name)
        else:
            rel = Path(input_path.name)
        return (out_root / rel).with_suffix(suffix)

    return input_path.with_suffix(suffix)


def build_cli_overrides(args: argparse.Namespace) -> dict[str, Any]:
    """Формирует словарь переопределений ConversionConfig только из явно переданных CLI-флагов."""
    overrides: dict[str, Any] = {}

    if getattr(args, "renderer", None) is not None:
        overrides["renderer"] = args.renderer
    if getattr(args, "offline", None) is not None:
        overrides["offline"] = args.offline
    if getattr(args, "no_header_footer", None) is not None:
        overrides["display_header_footer"] = not bool(args.no_header_footer)
    if getattr(args, "header_title", None) is not None:
        overrides["header_title"] = args.header_title
    if getattr(args, "assets_dir", None) is not None:
        overrides["assets_dir"] = Path(args.assets_dir)
    if getattr(args, "theme", None) is not None:
        overrides["theme"] = args.theme
    if getattr(args, "css", None) is not None:
        overrides["custom_css_path"] = Path(args.css)
    if getattr(args, "page_size", None) is not None:
        overrides["page_size"] = args.page_size
    if getattr(args, "landscape", None) is not None:
        overrides["landscape"] = args.landscape
    if getattr(args, "margin", None) is not None:
        overrides["margin"] = args.margin
    if getattr(args, "toc", None) is not None:
        overrides["auto_toc"] = args.toc
    if getattr(args, "frontmatter_header", None) is not None:
        overrides["show_frontmatter_header"] = args.frontmatter_header
    if getattr(args, "vault_root", None) is not None:
        overrides["vault_root"] = Path(args.vault_root)
    if getattr(args, "embed_notes", None) is not None:
        overrides["embed_notes"] = args.embed_notes
    if getattr(args, "keep_html", None) is not None:
        overrides["keep_html"] = args.keep_html
    if getattr(args, "html_only", None) is not None:
        overrides["html_only"] = args.html_only
    if getattr(args, "strict", None) is not None:
        overrides["strict"] = args.strict

    return overrides


def _convert_single_job(
    md_path: Path,
    out_path: Path,
    cfg: ConversionConfig,
    *,
    cdp_session: BrowserCDPSession | None = None,
    vault_index: dict[str, list[Path]] | None = None,
) -> list[str]:
    extra_kwargs: dict[str, Any] = (
        {"vault_index": vault_index} if vault_index is not None else {}
    )
    if cfg.html_only:
        doc = render_markdown_document(md_path, config=cfg, **extra_kwargs)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(doc.html, encoding="utf-8")
        return list(doc.warnings)

    result = convert_md_to_pdf(
        md_path,
        out_path,
        config=cfg,
        cdp_session=cdp_session,
        **extra_kwargs,
    )
    return list(result.warnings)


def _snapshot_paths(paths: Iterable[Path]) -> dict[Path, tuple[int, int] | None]:
    snapshot: dict[Path, tuple[int, int] | None] = {}
    for path in paths:
        try:
            st = path.stat()
            snapshot[path] = (st.st_mtime_ns, st.st_size)
        except OSError:
            snapshot[path] = None
    return snapshot


def watch_file(
    md_path: Path,
    *,
    cli_overrides: dict[str, Any] | None = None,
    explicit_config: str | os.PathLike[str] | None = None,
    explicit_output: str | os.PathLike[str] | None = None,
    out_dir: str | os.PathLike[str] | None = None,
    base_dir: Path | None = None,
    interval: float = 0.5,
) -> int:
    """
    Отслеживает изменения (mtime_ns, size) входного Markdown-файла (и конфига/CSS)
    и пересобирает документ с переиспользованием одной BrowserCDPSession.
    """
    resolved_md = Path(md_path).resolve()

    with ExitStack() as stack:
        cdp_session: BrowserCDPSession | None = None

        def _run_once() -> set[Path]:
            nonlocal cdp_session
            md_text = resolved_md.read_text(encoding="utf-8")
            metadata, _ = parse_yaml_frontmatter(md_text)
            cfg = resolve_conversion_config(
                cli_overrides=cli_overrides,
                frontmatter_raw=metadata.raw,
                doc_path=resolved_md,
                explicit_config=explicit_config,
            )
            out_path = resolve_output_path(
                resolved_md,
                base_dir=base_dir,
                out_dir=out_dir,
                explicit_output=explicit_output,
                html_only=cfg.html_only,
            )

            watched: set[Path] = {resolved_md}
            cfg_file = find_config_file(
                doc_dir=resolved_md.parent,
                explicit_config=explicit_config,
            )
            if cfg_file is not None:
                watched.add(cfg_file)
            if cfg.custom_css_path is not None:
                watched.add(cfg.custom_css_path)

            active_session: BrowserCDPSession | None = None
            if not cfg.html_only and cfg.renderer == "cdp":
                if cdp_session is None:
                    cdp_session = stack.enter_context(BrowserCDPSession())
                active_session = cdp_session

            warnings = _convert_single_job(
                resolved_md,
                out_path,
                cfg,
                cdp_session=active_session,
            )
            if cfg.strict and warnings:
                for warning in warnings:
                    print(f"[strict] {resolved_md}: {warning}", file=sys.stderr)
            return watched

        watched_paths: set[Path] = {resolved_md}
        try:
            cfg_file = find_config_file(
                doc_dir=resolved_md.parent,
                explicit_config=explicit_config,
            )
            if cfg_file is not None:
                watched_paths.add(cfg_file)
        except FileNotFoundError:
            pass

        try:
            try:
                watched_paths = _run_once()
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                print(f"Ошибка конвертации ({resolved_md}): {exc}", file=sys.stderr)

            snapshot = _snapshot_paths(watched_paths)
            while True:
                time.sleep(interval)
                current = _snapshot_paths(watched_paths)
                if current != snapshot:
                    try:
                        watched_paths = _run_once()
                    except KeyboardInterrupt:
                        raise
                    except Exception as exc:
                        print(f"Ошибка конвертации ({resolved_md}): {exc}", file=sys.stderr)
                    snapshot = _snapshot_paths(watched_paths)
        except KeyboardInterrupt:
            return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.download_assets:
        downloaded = download_all_assets(assets_dir=args.assets_dir)
        for name, path in downloaded.items():
            print(f"Ассет '{name}' готов: {path}")
        return 0

    raw_inputs = list(args.inputs or [])
    if not raw_inputs:
        raw_inputs = ["theory 5.md"]

    explicit_output: str | None = args.output
    if _is_single_output_pair(
        raw_inputs,
        out_dir=args.out_dir,
        recursive=bool(args.recursive),
        output=args.output,
    ):
        explicit_output = raw_inputs[1]
        input_specs = [raw_inputs[0]]
    else:
        input_specs = raw_inputs

    collected = collect_input_files(input_specs, recursive=bool(args.recursive))

    if explicit_output is not None and (len(collected) > 1 or args.out_dir is not None):
        parser.error(
            "Аргумент вывода (-o/--output или output.pdf) нельзя использовать "
            "для нескольких входных файлов или вместе с --out-dir."
        )

    cli_overrides = build_cli_overrides(args)

    if args.watch:
        if len(collected) != 1:
            parser.error("Режим --watch поддерживает только один входной Markdown-файл.")
        if args.watch_interval <= 0:
            parser.error("Значение --watch-interval должно быть положительным.")
        md_path, base_dir = collected[0]
        return watch_file(
            md_path,
            cli_overrides=cli_overrides,
            explicit_config=args.config,
            explicit_output=explicit_output,
            out_dir=args.out_dir,
            base_dir=base_dir,
            interval=args.watch_interval,
        )

    jobs: list[tuple[Path, Path, ConversionConfig]] = []
    for md_path, base_dir in collected:
        md_text = md_path.read_text(encoding="utf-8")
        metadata, _ = parse_yaml_frontmatter(md_text)
        cfg = resolve_conversion_config(
            cli_overrides=cli_overrides,
            frontmatter_raw=metadata.raw,
            doc_path=md_path,
            explicit_config=args.config,
        )
        out_path = resolve_output_path(
            md_path,
            base_dir=base_dir,
            out_dir=args.out_dir,
            explicit_output=explicit_output,
            html_only=cfg.html_only,
        )
        jobs.append((md_path, out_path, cfg))

    is_batch = len(jobs) > 1
    needs_shared_cdp = is_batch and any(
        not cfg.html_only and cfg.renderer == "cdp" for _, _, cfg in jobs
    )

    vault_indexes: dict[Path, dict[str, list[Path]]] = {}
    if is_batch:
        for _, _, cfg in jobs:
            if cfg.vault_root is not None:
                vroot = Path(cfg.vault_root).resolve()
                if vroot not in vault_indexes and vroot.is_dir():
                    vault_indexes[vroot] = build_vault_file_index(vroot)

    strict_warnings: list[tuple[Path, str]] = []
    files_with_warnings = 0
    with ExitStack() as stack:
        shared_session: BrowserCDPSession | None = None
        if needs_shared_cdp:
            shared_session = stack.enter_context(BrowserCDPSession())

        for md_path, out_path, cfg in jobs:
            job_session = (
                shared_session
                if (shared_session is not None and not cfg.html_only and cfg.renderer == "cdp")
                else None
            )
            job_vault_index = (
                vault_indexes.get(Path(cfg.vault_root).resolve())
                if cfg.vault_root is not None
                else None
            )
            warnings = _convert_single_job(
                md_path,
                out_path,
                cfg,
                cdp_session=job_session,
                vault_index=job_vault_index,
            )
            if warnings:
                files_with_warnings += 1
            if cfg.strict and warnings:
                for warning in warnings:
                    strict_warnings.append((md_path, warning))

    if is_batch:
        print(
            f"Итого: обработано файлов: {len(jobs)}, "
            f"с предупреждениями: {files_with_warnings}."
        )

    if strict_warnings:
        for md_path, warning in strict_warnings:
            print(f"[strict] {md_path}: {warning}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
