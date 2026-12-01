# AGENTS.md — Контекст проекта `md_to_pdf`

Самостоятельный конвертер Markdown (включая синтаксис Obsidian, формулы MathJax, диаграммы Mermaid и подсветку кода Pygments) в PDF через headless Chromium/Edge.

## Карта модулей

```text
md_to_pdf/
├── pyproject.toml                       # Зависимости (markdown, pygments; dev: pytest, pypdf), CLI `md2pdf`
├── md_to_pdf.py                         # Тонкая обёртка обратной совместимости (`python md_to_pdf.py ...`)
├── src/md_to_pdf/
│   ├── __init__.py                      # Публичный API: convert_md_to_pdf, ConversionResult, render_markdown_file_to_html
│   ├── cli.py                           # CLI-точка входа `md2pdf input.md [output.pdf]`
│   ├── converter.py                     # Оркестратор конвертации и dataclass `ConversionResult`
│   ├── pipeline/
│   │   ├── frontmatter.py               # strip_yaml_frontmatter
│   │   ├── protection.py                # Маскировка Mermaid, кода и LaTeX-формул токенами `XQ...X` + восстановление
│   │   ├── obsidian.py                  # CALLOUT_TYPES/ICONS, convert_obsidian_inline, extract_obsidian_callouts, render_callout
│   │   ├── lists.py                     # fix_nested_list_indent, fix_loose_lists
│   │   ├── postprocess.py               # gfm_slugify, unescape_table_code_pipes, unquote_internal_links, smart_anchor_link_fix, embed_images_as_base64
│   │   └── render_html.py               # protect_math_and_render, build_full_html, MARKDOWN_EXTENSIONS
│   ├── styles/
│   │   └── default.py                   # Базовый print-CSS документа и Pygments-акценты (`friendly`)
│   └── renderers/
│       └── browser_cli.py               # get_browser_path (Edge/Chrome) и render_html_to_pdf (`--print-to-pdf`)
└── tests/
    ├── unit/                            # Юнит-тесты по каждому модулю пайплайна
    └── regression/
        ├── baseline.json                # Зафиксированные эталонные метрики (HTML + PDF)
        ├── pdf_metrics.py               # Извлечение метрик PDF через pypdf
        └── test_reference_docs.py       # Быстрые HTML-инварианты и `@pytest.mark.pdf` регрессия
```

## Порядок стадий пайплайна

Порядок критичен — изменение последовательности может сломать защиту формул/кода или рендеринг callouts:

1. `strip_yaml_frontmatter` — удаление YAML-шапки в начале файла.
2. `mask_protected_blocks` — маскировка в строгом порядке:
   - ` ```mermaid ` → `XQMERMAIDBLOCK{n}X`
   - fenced ` ```...``` ` и inline `` `...` `` → `XQCODEBLOCK{n}X`
   - display math `$$...$$` → `XQMATHDISPLAY{n}X`
   - inline math `$...$` → `XQMATHINLINE{n}X`
3. `convert_obsidian_inline` — удаление `%%...%%`, преобразование `![[...]]`, `[[...]]`, `==...==` (выполняется только вне замаскированного кода и формул).
4. `extract_obsidian_callouts` — извлечение `> [!type]` в токены `XQCALLOUTBLOCK{n}X` (обычные `>` цитаты не трогаются).
5. `fix_nested_list_indent` → `fix_loose_lists` — нормализация списков под Python-Markdown.
6. `restore_code_blocks` — возврат блоков кода обратно в Markdown для обработки `fenced_code` / `codehilite`.
7. `markdown.markdown(...)` — рендер с расширениями `extra`, `tables`, `fenced_code`, `codehilite`, `toc` (`slugify=gfm_slugify`), `sane_lists`.
8. Рендер `callout_blocks` (внутри callout повторно применяются `fix_nested_list_indent`, `fix_loose_lists`, `restore_code_blocks` и `markdown.markdown`) и последовательная подстановка HTML-токенов: callouts → mermaid → math.
9. HTML-постобработка: `unescape_table_code_pipes` → `unquote_internal_links` → `smart_anchor_link_fix` → `embed_images_as_base64`.
10. `build_full_html` (MathJax 3 SVG, опциональный Mermaid 11, CSS из `styles/default.py`) → `render_html_to_pdf` (headless Edge/Chrome `--print-to-pdf`, удаление `*_temp_export.html` в `finally`).

## Команды запуска

```powershell
# Синхронизация окружения (uv + .venv)
uv sync --extra dev

# Быстрые тесты (unit + HTML-инварианты без запуска браузера)
uv run pytest -m "not pdf" -v

# Полная регрессия (включая реальную генерацию PDF и сверку с baseline.json)
uv run pytest -v

# Только PDF-регрессия
uv run pytest -m pdf -v

# Конвертация через CLI пакета или обёртку обратной совместимости
uv run md2pdf input.md [output.pdf]
uv run python md_to_pdf.py input.md [output.pdf]
```

## Эталонные файлы (нельзя ломать)

1. `theory_8` — `c:\Users\teament\Desktop\xlam\LLC learning\8\theory 8.md`
   - Обычный технический Markdown: формулы, таблицы, 7 локальных картинок.
   - Baseline: 34 страницы, 9 внутренних ссылок-аннотаций, 36 заголовков, 0 предупреждений.
2. `rag_study_guide` — `C:\Users\teament\Desktop\rag_study_guide.md`
   - Сложный Obsidian Markdown: YAML frontmatter, 39 callouts, wikilinks в содержании, 1 Mermaid, 4 display + 48 inline формул, таблицы с `\|`.
   - Baseline: 30 страниц, 13 внутренних ссылок-аннотаций, 55 заголовков, 0 предупреждений.

Если эталонных файлов нет на другой машине, регрессионные тесты автоматически пропускаются через `pytest.mark.skipif`.

## Строгие инварианты

- **Обратная совместимость CLI:** `python md_to_pdf.py input.md [output.pdf]` и `md2pdf input.md [output.pdf]` должны работать одинаково.
- **Нет утечки токенов маскировки:** в итоговом HTML и тексте PDF не должно быть нераскрытых `XQ(MERMAIDBLOCK|CODEBLOCK|MATHDISPLAY|MATHINLINE|CALLOUTBLOCK)\d+X`.
- **Формулы и Mermaid отрендерены:** в извлечённом тексте PDF нет «сырых» `$$` и исходников Mermaid (`graph TD`, `flowchart TD` и т.п.).
- **Целостность структуры и медиа:** все заголовки документа присутствуют в PDF, внутренние ссылки-аннотации (`/Link` с `/Dest`/`/GoTo`) работают, предупреждений о ненайденных локальных картинках — 0.
- **Чистота рабочего дерева:** временные `*_temp_export.html` всегда удаляются; тестовые PDF пишутся только в `tmp_path` или игнорируемую `.artifacts/`.
- **Примечание для Этапа 1+:** при осознанном изменении HTML/CSS или исправлении багов рендеринга обновляйте соответствующие поля в `tests/regression/baseline.json` (в частности `html_sha256` и при необходимости метрики страниц) после визуальной и метрической проверки обоих эталонов.
