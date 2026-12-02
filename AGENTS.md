# AGENTS.md — Контекст проекта `md_to_pdf`

Самостоятельный офлайн-конвертер Markdown (включая синтаксис Obsidian, формулы MathJax 3, диаграммы Mermaid 11 и подсветку кода Pygments) в PDF через headless Chromium/Edge по Chrome DevTools Protocol (CDP) с fallback на CLI.

## Карта модулей

```text
md_to_pdf/
├── pyproject.toml                       # Зависимости (markdown, pygments, pypdf, pyyaml, websockets; dev: pytest, pypdfium2, pillow), CLI `md2pdf`
├── README.md                            # Подробная документация пользователя (CLI, конфиги, темы, синтаксис, архитектура)
├── md_to_pdf.py                         # Тонкая обёртка обратной совместимости (`python md_to_pdf.py ...`)
├── src/md_to_pdf/
│   ├── __init__.py                      # Публичный API: convert_md_to_pdf, render_markdown_document, ConversionConfig, BrowserCDPSession, get_theme_css и др.
│   ├── assets.py                        # Менеджер офлайн-ассетов (MathJax 3.2.2, Mermaid 11.17.2): кеш ~/.cache/md2pdf/assets + SHA-256
│   ├── config.py                        # ConversionConfig, поиск/загрузка md2pdf.toml и YAML pdf: (CLI > YAML pdf: > md2pdf.toml > defaults)
│   ├── cli.py                           # CLI `md2pdf` (одиночный/пакетный режим, --recursive, --out-dir, --watch, --theme, --toc, --strict и др.)
│   ├── converter.py                     # Оркестратор конвертации, `RenderedDocument` и `ConversionResult`
│   ├── pipeline/
│   │   ├── frontmatter.py               # DocumentMetadata (+date), parse_yaml_frontmatter, render_frontmatter_header, resolve_document_title
│   │   ├── protection.py                # TokenVault (уникальный nonce на запуск): маскировка Mermaid, кода и LaTeX-формул ($/$$/\(/\[) + восстановление
│   │   ├── obsidian.py                  # CALLOUT_TYPES/ICONS, convert_obsidian_inline (вкл. ~~del~~), extract_obsidian_callouts, resolve_note_transclusions
│   │   ├── lists.py                     # fix_nested_list_indent, fix_loose_lists
│   │   ├── postprocess.py               # gfm_slugify, convert_task_lists, build_vault_file_index, insert_auto_toc, smart_anchor_link_fix, embed_images_as_base64
│   │   └── render_html.py               # RenderedHtml, render_markdown_body, protect_math_and_render, build_full_html (window.__MD2PDF_READY__)
│   ├── styles/
│   │   ├── default.py                   # Базовый Print-CSS (`github`, A4) и Pygments (`friendly`)
│   │   └── themes.py                    # Модульные CSS-темы (`github`, `academic`, `compact`, `dark`), параметры `@page`, стили GFM/TOC/шапки/сносок
│   └── renderers/
│       ├── browser_cdp.py               # BrowserCDPSession (переиспользуемый Chromium через websockets CDP), PdfRenderOptions, колонтитулы, PDF Outline, строгий офлайн
│       ├── browser_cli.py               # Кроссплатформенный get_browser_path (MD2PDF_BROWSER, PATH, Win/macOS/Linux) и fallback render_html_to_pdf
│       └── pdf_postprocess.py           # Запись PDF Info-метаданных (/Title, /Author, /Subject, /Keywords) через pypdf с сохранением Outline и ссылок
└── tests/
    ├── unit/                            # Юнит-тесты пайплайна, тем, конфига/CLI, ассетов, CDP, браузера и PDF-метаданных
    └── regression/
        ├── baseline.json                # Зафиксированные эталонные метрики (HTML + PDF, schema_version=2)
        ├── pdf_metrics.py               # Извлечение HTML/PDF-метрик (ссылки, Outline, метаданные, колонтитулы) через pypdf
        ├── test_offline_cdp.py          # Интеграционные тесты строгого офлайн-режима CDP, переиспользования сессии и CLI-fallback
        ├── test_reference_docs.py       # Быстрые HTML-инварианты и `@pytest.mark.pdf` офлайн-регрессия по эталонам
        ├── test_stage3_integration.py   # E2E-тесты Stage 3: приоритет конфигов, batch-режим с одной CDP-сессией, темы, Obsidian/GFM и --strict
        └── visual_diff.py               # Утилита визуального сравнения PDF / baseline PNG (pypdfium2 + pillow)
```

## Порядок стадий пайплайна (Этапы 1–3)

Порядок критичен — изменение последовательности может сломать защиту формул/кода, вложенные callouts или определение `has_math` / `has_mermaid`:

1. `parse_yaml_frontmatter` — извлечение `DocumentMetadata` (`title`, `author`, `subject`/`description`, `tags`/`keywords`, `date`, `raw`) и удаление YAML-шапки в начале файла.
2. (Опционально, `embed_notes=True`) `resolve_note_transclusions` — подстановка `![[Note]]` / `![[Note#Section]]` с защитой от циклов и лимитом глубины (до маскировки, вне кода и формул).
3. `render_segment` (рекурсивно для корня и вложенных callouts с общим `TokenVault`):
   - `extract_obsidian_callouts` — извлечение `> [!type]` (с учётом fenced-кода и `$$...$$` на текущем уровне) до маскировки, чтобы снять префиксы `> ` перед разбором содержимого.
   - `vault.mask_text` — маскировка в строгом порядке:
     - ` ```mermaid ` → `XQ<nonce>MERMAIDBLOCK{n}X`
     - fenced (`` ``` `` / `~~~`) и inline (`` `...` ``) код → `XQ<nonce>CODEBLOCK{n}X`
     - display math (`$$...$$`, `\[...\]`) → `XQ<nonce>MATHDISPLAY{n}X`
     - inline math (`$...$`, `\(...\)`) → `XQ<nonce>MATHINLINE{n}X`
   - `convert_obsidian_inline` + `_unescape_prose_dollars` — удаление `%%...%%`, преобразование `![[...]]`, `[[...]]`, `==...==`, `~~...~~` (`<del>`), снятие `\$` только вне кода и формул.
   - `fix_nested_list_indent` → `fix_loose_lists` — нормализация списков под Python-Markdown.
   - `vault.restore_code` — возврат блоков кода обратно в Markdown для `fenced_code` / `codehilite`.
   - `markdown.markdown(...)` — рендер с расширениями `extra` (вкл. сноски `[^1]`), `tables`, `fenced_code`, `codehilite`, `toc` (`slugify=gfm_slugify`), `sane_lists`.
   - Рекурсивный рендер фактически оставшихся callouts (callouts внутри удалённых `%%...%%` пропускаются) и подстановка HTML-токенов callouts.
4. Определение фактического присутствия `has_mermaid` и `has_math` (по оставшимся в HTML токенам), `convert_task_lists` (GFM `- [ ]` / `- [x]` в inline-SVG чекбоксы до восстановления math/mermaid), подстановка HTML-токенов `mermaid` → `math`, проверка `vault.assert_no_leaked_tokens(html)`.
5. HTML-постобработка: `unescape_table_code_pipes` → `unquote_internal_links` → `smart_anchor_link_fix` (с предупреждениями о битых якорях) → опционально `insert_auto_toc` и `render_frontmatter_header` → `embed_images_as_base64` (с опциональным поиском по `vault_root` / `vault_index`).
6. Определение итогового заголовка `resolve_document_title`: `YAML title` → первый `<h1>` → имя файла без расширения.
7. Резолв локальных офлайн-ассетов (`ensure_asset` с проверкой SHA-256) **только** для фактически используемых библиотек (`has_math` → `mathjax@3.2.2/tex-svg.js`, `has_mermaid` → `mermaid@11.17.2/mermaid.min.js`).
8. `build_full_html` — сборка автономного HTML с `<meta>`-тегами, локальными `file:///`-скриптами, CSS из выбранной темы (`get_theme_css` — для дефолтного `github` без расширенной разметки байт-в-байт совместимо со Stage 2) и детерминированным хуком `window.__MD2PDF_READY__` (`load` → `document.fonts.ready` → `MathJax.startup.promise` → `mermaid.run()` → `applySmartPagination()` → 2 `requestAnimationFrame`).
9. Вывод результата:
   - При `html_only=True`: запись автономного HTML без запуска браузера.
   - По умолчанию (`renderer="cdp"`): `BrowserCDPSession` запускает/переиспользует headless Edge/Chrome (в batch/`--watch` одна сессия на весь запуск), при `offline=True` блокирует внешнюю сеть (`Network.emulateNetworkConditions(offline=True)` + `Fetch.enable` на `http(s)://*`), ждёт `window.__MD2PDF_READY__`, вызывает `Page.printToPDF` (`displayHeaderFooter`, нижний колонтитул `X / Y`, опциональный верхний заголовок, `generateDocumentOutline=True`, `generateTaggedPDF=True`) и записывает PDF-метаданные через `apply_pdf_metadata_bytes`.
   - Fallback (`renderer="cli"`): `render_html_to_pdf` (`--print-to-pdf` в изолированной `TemporaryDirectory`) + `apply_pdf_metadata_file`.
   - При `keep_html=True`: сохранение sidecar `.html` рядом с PDF.

## Конфигурация и темы (Этап 3)

- **Приоритет настроек:** `CLI-флаги > YAML pdf: > md2pdf.toml > defaults`.
- **Поиск TOML:** `--config <path>` → `doc_dir/md2pdf.toml` → `cwd/md2pdf.toml` → `~/.config/md2pdf/config.toml` (плоские ключи или секции `[md2pdf]`, `[pdf]`, `[page]`, `[obsidian]`).
- **Темы:** `github` (по умолчанию), `academic`, `compact`, `dark`.
- **Страница:** `--page-size A4|Letter|A5`, `--landscape`, `--margin "..."`, `--css custom.css`.

## Офлайн-ассеты

- Директория кеша: `~/.cache/md2pdf/assets` (переопределяется переменной `MD2PDF_ASSETS_DIR` или флагом `--assets-dir`).
- Зафиксированные версии и контрольные суммы (SHA-256) описаны в `src/md_to_pdf/assets.py`:
  - `mathjax@3.2.2` (`tex-svg.js`)
  - `mermaid@11.17.2` (`mermaid.min.js`)
- При первом запуске (без `--offline`) недостающие ассеты автоматически скачиваются и проверяются по SHA-256; прогреть кеш заранее можно командой `uv run md2pdf --download-assets`.

## Команды запуска

```powershell
# Синхронизация окружения (uv + .venv)
uv sync --extra dev

# Прогрев локального кеша офлайн-ассетов (MathJax + Mermaid)
uv run md2pdf --download-assets

# Быстрые тесты (unit + HTML-инварианты без запуска браузера)
uv run pytest -m "not pdf" -v

# Полная регрессия (включая строгий офлайн-тест CDP и эталонные PDF)
uv run pytest -v

# Только PDF-регрессия
uv run pytest -m pdf -v

# Визуальное попиксельное сравнение двух PDF (или PDF с .artifacts/visual_baseline/)
uv run python -m tests.regression.visual_diff ref.pdf candidate.pdf --out-dir .artifacts/visual_diff/

# Конвертация через CLI пакета или обёртку обратной совместимости
uv run md2pdf input.md [output.pdf]
uv run md2pdf input.md output.pdf --offline --header-title --theme academic
uv run md2pdf docs/ --recursive --out-dir out/ --toc --frontmatter-header --strict
uv run md2pdf notes.md --watch --theme dark
uv run md2pdf input.md output.pdf --renderer cli
uv run python md_to_pdf.py input.md [output.pdf]
```

## Эталонные файлы (нельзя ломать)

1. `theory_8` — `c:\Users\teament\Desktop\xlam\LLC learning\8\theory 8.md`
   - Обычный технический Markdown: display-формула, таблицы, 7 локальных картинок.
   - Baseline (Stage 2): 34 страницы, 9 внутренних ссылок-аннотаций, 36 заголовков, 36 закладок в PDF Outline, нумерация страниц `1 / 34`..`34 / 34`, `has_math=true`, `has_mermaid=false`, 0 предупреждений, 0 внешних CDN-ссылок.
2. `rag_study_guide` — `C:\Users\teament\Desktop\rag_study_guide.md`
   - Сложный Obsidian Markdown: 39 callouts, wikilinks в содержании, 1 Mermaid, 4 display + 48 inline формул, таблицы с `\|`.
   - Baseline (Stage 2): 29 страниц, 13 внутренних ссылок-аннотаций, 55 заголовков, 55 закладок в PDF Outline, нумерация страниц `1 / 29`..`29 / 29`, `has_math=true`, `has_mermaid=true`, 0 предупреждений, 0 внешних CDN-ссылок.

Если эталонных файлов нет на другой машине, регрессионные тесты автоматически пропускаются через `pytest.mark.skipif`.

## Строгие инварианты

- **Обратная совместимость CLI и API:** `python md_to_pdf.py input.md [output.pdf]`, `md2pdf input.md [output.pdf]`, `protect_math_and_render()` и `render_markdown_file_to_html()` сохраняют прежние сигнатуры и поведение.
- **Полная автономность (офлайн):** итоговый HTML не ссылается на `cdn.jsdelivr.net`; рендеринг формул и Mermaid должен проходить при заблокированной сети (`--offline`).
- **Нет утечки токенов маскировки:** в итоговом HTML и тексте PDF не должно быть нераскрытых `XQ[A-Za-z0-9]*(MERMAIDBLOCK|CODEBLOCK|MATHDISPLAY|MATHINLINE|CALLOUTBLOCK)\d+X`.
- **Формулы и Mermaid отрендерены:** в извлечённом тексте PDF нет «сырых» `$$` и исходников Mermaid (`graph TD`, `flowchart TD` и т.п.).
- **Целостность структуры, закладок и медиа:** все заголовки документа присутствуют в тексте PDF и дереве закладок (Outline), внутренние ссылки-аннотации (`/Link` с `/Dest`/`/GoTo`) работают, метаданные (`/Title` и др.) записаны, предупреждений о ненайденных локальных картинках — 0.
- **Чистота рабочего дерева:** временные HTML и профили браузера всегда удаляются; тестовые PDF пишутся только в `tmp_path` или игнорируемую `.artifacts/`.
- **Обновление baseline:** при осознанном изменении HTML/CSS или рендерера обновляйте `tests/regression/baseline.json` только после визуальной и метрической проверки обоих эталонов.
