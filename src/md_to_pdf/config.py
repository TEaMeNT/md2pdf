from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
import os
from pathlib import Path
import tomllib
from typing import Any

AVAILABLE_THEMES: tuple[str, ...] = ("github", "academic", "compact", "dark")
AVAILABLE_PAGE_SIZES: tuple[str, ...] = ("A4", "Letter", "A5")
AVAILABLE_RENDERERS: tuple[str, ...] = ("cdp", "cli")

_PAGE_SIZE_MAP: dict[str, str] = {size.lower(): size for size in AVAILABLE_PAGE_SIZES}

_PATH_KEYS: frozenset[str] = frozenset({"custom_css_path", "vault_root", "assets_dir"})

_KEY_ALIASES: dict[str, str] = {
    "theme": "theme",
    "page_size": "page_size",
    "page-size": "page_size",
    "size": "page_size",
    "landscape": "landscape",
    "margin": "margin",
    "margins": "margin",
    "custom_css": "custom_css",
    "custom-css": "custom_css",
    "custom_css_path": "custom_css_path",
    "custom-css-path": "custom_css_path",
    "css": "custom_css_path",
    "css_path": "custom_css_path",
    "css-path": "custom_css_path",
    "renderer": "renderer",
    "offline": "offline",
    "display_header_footer": "display_header_footer",
    "display-header-footer": "display_header_footer",
    "header_footer": "display_header_footer",
    "header-footer": "display_header_footer",
    "header_title": "header_title",
    "header-title": "header_title",
    "assets_dir": "assets_dir",
    "assets-dir": "assets_dir",
    "auto_toc": "auto_toc",
    "auto-toc": "auto_toc",
    "toc": "auto_toc",
    "show_frontmatter_header": "show_frontmatter_header",
    "show-frontmatter-header": "show_frontmatter_header",
    "frontmatter_header": "show_frontmatter_header",
    "frontmatter-header": "show_frontmatter_header",
    "vault_root": "vault_root",
    "vault-root": "vault_root",
    "embed_notes": "embed_notes",
    "embed-notes": "embed_notes",
    "keep_html": "keep_html",
    "keep-html": "keep_html",
    "html_only": "html_only",
    "html-only": "html_only",
    "strict": "strict",
    "timeout": "timeout",
}

_NEGATED_HEADER_FOOTER_KEYS: frozenset[str] = frozenset(
    {"no_header_footer", "no-header-footer"}
)
_SECTION_TABLES: tuple[str, ...] = ("md2pdf", "pdf", "page", "obsidian")
_SUBSECTION_TABLES: tuple[str, ...] = ("pdf", "page", "obsidian")


@dataclass
class ConversionConfig:
    """Единая конфигурация конвертации Markdown -> HTML/PDF."""

    theme: str = "github"
    page_size: str = "A4"
    landscape: bool = False
    margin: str | None = None
    custom_css: str | None = None
    custom_css_path: Path | None = None
    renderer: str = "cdp"
    offline: bool = False
    display_header_footer: bool = True
    header_title: bool = False
    assets_dir: Path | None = None
    auto_toc: bool = False
    show_frontmatter_header: bool = False
    vault_root: Path | None = None
    embed_notes: bool = False
    keep_html: bool = False
    html_only: bool = False
    strict: bool = False
    timeout: float = 120.0


_CONFIG_FIELD_NAMES: frozenset[str] = frozenset(f.name for f in fields(ConversionConfig))


def _resolve_path_value(value: Any, base_dir: Path | None) -> Path | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    raw_path = Path(os.fspath(value)).expanduser()
    if not raw_path.is_absolute() and base_dir is not None:
        return (base_dir / raw_path).resolve()
    return raw_path.resolve() if raw_path.is_absolute() else raw_path


def _apply_normalized_entries(
    source: Mapping[str, Any],
    target: dict[str, Any],
    *,
    base_dir: Path | None,
) -> None:
    for raw_key, value in source.items():
        if value is None or isinstance(value, Mapping):
            continue
        key = str(raw_key).strip().lower()

        if key in _NEGATED_HEADER_FOOTER_KEYS:
            target["display_header_footer"] = not bool(value)
            continue

        if key == "orientation" and isinstance(value, str):
            orient = value.strip().lower()
            if orient == "landscape":
                target["landscape"] = True
            elif orient == "portrait":
                target["landscape"] = False
            continue

        canonical = _KEY_ALIASES.get(key)
        if canonical is None:
            continue

        if canonical in _PATH_KEYS:
            resolved_path = _resolve_path_value(value, base_dir)
            if resolved_path is not None:
                target[canonical] = resolved_path
        elif canonical == "margin":
            text = str(value).strip()
            target[canonical] = text or None
        elif canonical == "timeout":
            target[canonical] = float(value)
        elif canonical in {
            "landscape",
            "offline",
            "display_header_footer",
            "header_title",
            "auto_toc",
            "show_frontmatter_header",
            "embed_notes",
            "keep_html",
            "html_only",
            "strict",
        }:
            target[canonical] = bool(value)
        else:
            target[canonical] = str(value) if not isinstance(value, str) else value


def _normalize_config_mapping(
    raw: Mapping[str, Any],
    *,
    base_dir: Path | None,
    allow_subtables: bool = False,
) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    _apply_normalized_entries(raw, normalized, base_dir=base_dir)

    if allow_subtables:
        lowered_tables = {
            str(k).strip().lower(): v
            for k, v in raw.items()
            if isinstance(v, Mapping)
        }
        for table_name in _SECTION_TABLES:
            table = lowered_tables.get(table_name)
            if table is not None:
                _apply_normalized_entries(table, normalized, base_dir=base_dir)
                if table_name == "md2pdf":
                    nested_tables = {
                        str(k).strip().lower(): v
                        for k, v in table.items()
                        if isinstance(v, Mapping)
                    }
                    for sub_name in _SUBSECTION_TABLES:
                        sub_table = nested_tables.get(sub_name)
                        if sub_table is not None:
                            _apply_normalized_entries(sub_table, normalized, base_dir=base_dir)

    return normalized


def find_config_file(
    doc_dir: Path | None = None,
    *,
    cwd: Path | None = None,
    explicit_config: str | os.PathLike[str] | None = None,
) -> Path | None:
    """
    Ищет файл конфигурации md2pdf.toml / config.toml по приоритету:
    1. explicit_config (если задан, но отсутствует — FileNotFoundError)
    2. doc_dir/md2pdf.toml
    3. cwd/md2pdf.toml
    4. ~/.config/md2pdf/config.toml
    """
    effective_cwd = Path(cwd) if cwd is not None else Path.cwd()

    if explicit_config is not None:
        raw_cfg = Path(os.fspath(explicit_config)).expanduser()
        candidate = raw_cfg if raw_cfg.is_absolute() else (effective_cwd / raw_cfg)
        if not candidate.is_file():
            raise FileNotFoundError(f"Файл конфигурации не найден: {candidate}")
        return candidate.resolve()

    candidates: list[Path] = []
    if doc_dir is not None:
        candidates.append(Path(doc_dir) / "md2pdf.toml")
    candidates.append(effective_cwd / "md2pdf.toml")
    candidates.append(Path.home() / ".config" / "md2pdf" / "config.toml")

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def load_toml_config(path: Path) -> dict[str, Any]:
    """
    Читает TOML-конфигурацию через stdlib tomllib.
    Поддерживает плоские ключи и таблицы [md2pdf], [pdf], [page], [obsidian].
    Относительные пути (css, custom_css_path, vault_root, assets_dir) разрешает от path.parent.
    """
    cfg_path = Path(path)
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Файл конфигурации не найден: {cfg_path}")

    with open(cfg_path, "rb") as f:
        data = tomllib.load(f)

    if not isinstance(data, Mapping):
        return {}
    return _normalize_config_mapping(
        data,
        base_dir=cfg_path.resolve().parent,
        allow_subtables=True,
    )


def extract_frontmatter_pdf_overrides(
    metadata_raw: dict[str, Any] | None,
    *,
    doc_dir: Path | None = None,
) -> dict[str, Any]:
    """
    Извлекает переопределения настроек из секции `pdf:` YAML frontmatter.
    Относительные пути разрешает относительно doc_dir.
    """
    if not metadata_raw or not isinstance(metadata_raw, Mapping):
        return {}

    pdf_section: Any = None
    for key, val in metadata_raw.items():
        if str(key).strip().lower() == "pdf":
            pdf_section = val
            break

    if not isinstance(pdf_section, Mapping):
        return {}

    resolved_doc_dir = Path(doc_dir).resolve() if doc_dir is not None else None
    return _normalize_config_mapping(
        pdf_section,
        base_dir=resolved_doc_dir,
        allow_subtables=True,
    )


def _validate_and_normalize_fields(values: dict[str, Any]) -> ConversionConfig:
    filtered = {k: v for k, v in values.items() if k in _CONFIG_FIELD_NAMES}

    renderer = str(filtered.get("renderer", "cdp")).strip().lower()
    if renderer not in AVAILABLE_RENDERERS:
        known = ", ".join(AVAILABLE_RENDERERS)
        raise ValueError(f"Неизвестный рендерер '{renderer}'. Доступные: {known}.")
    filtered["renderer"] = renderer

    theme = str(filtered.get("theme", "github")).strip().lower()
    if theme not in AVAILABLE_THEMES:
        known = ", ".join(AVAILABLE_THEMES)
        raise ValueError(f"Неизвестная тема '{theme}'. Доступные: {known}.")
    filtered["theme"] = theme

    raw_page_size = str(filtered.get("page_size", "A4")).strip()
    page_size = _PAGE_SIZE_MAP.get(raw_page_size.lower())
    if page_size is None:
        known = ", ".join(AVAILABLE_PAGE_SIZES)
        raise ValueError(f"Неизвестный размер страницы '{raw_page_size}'. Доступные: {known}.")
    filtered["page_size"] = page_size

    if "timeout" in filtered:
        timeout = float(filtered["timeout"])
        if timeout <= 0:
            raise ValueError(f"Таймаут должен быть положительным, получено: {timeout}")
        filtered["timeout"] = timeout

    return ConversionConfig(**filtered)


def resolve_conversion_config(
    *,
    cli_overrides: dict[str, Any] | None = None,
    frontmatter_raw: dict[str, Any] | None = None,
    doc_path: Path | None = None,
    explicit_config: str | os.PathLike[str] | None = None,
    cwd: Path | None = None,
) -> ConversionConfig:
    """
    Собирает итоговый ConversionConfig по строгому приоритету:
    CLI overrides (non-None) > YAML pdf: > md2pdf.toml > defaults.
    """
    effective_cwd = Path(cwd) if cwd is not None else Path.cwd()
    doc_path_resolved = Path(doc_path).resolve() if doc_path is not None else None
    doc_dir = doc_path_resolved.parent if doc_path_resolved is not None else None

    config_file = find_config_file(
        doc_dir=doc_dir,
        cwd=effective_cwd,
        explicit_config=explicit_config,
    )
    toml_values = load_toml_config(config_file) if config_file is not None else {}
    yaml_values = extract_frontmatter_pdf_overrides(frontmatter_raw, doc_dir=doc_dir)

    cli_values: dict[str, Any] = {}
    if cli_overrides:
        non_none = {k: v for k, v in cli_overrides.items() if v is not None}
        cli_values = _normalize_config_mapping(
            non_none,
            base_dir=effective_cwd,
            allow_subtables=False,
        )

    merged: dict[str, Any] = {**toml_values, **yaml_values, **cli_values}

    css_path = merged.get("custom_css_path")
    if css_path is not None:
        css_file = Path(css_path)
        if not css_file.is_file():
            raise FileNotFoundError(f"Файл CSS не найден: {css_file}")
        file_css = css_file.read_text(encoding="utf-8")
        inline_css = merged.get("custom_css")
        if inline_css:
            merged["custom_css"] = f"{file_css}\n{inline_css}"
        else:
            merged["custom_css"] = file_css

    return _validate_and_normalize_fields(merged)
