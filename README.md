# md_to_pdf (`md2pdf`)

Самостоятельный офлайн-конвертер **Markdown** (включая расширенный синтаксис **Obsidian** и **GFM**) в **PDF** и автономный **HTML** через headless Chromium/Edge по протоколу **Chrome DevTools Protocol (CDP)** с fallback на CLI-печать браузера.

---

## Возможности

- **Полный научный и технический стек:** формулы LaTeX (`$...$`, `$$...$$`, `\(...\)`, `\[...\]`) через **MathJax 3.2.2** (SVG), диаграммы через **Mermaid 11.17.2**, подсветка синтаксиса через **Pygments**.
- **Поддержка Obsidian и GFM:** Callouts (`> [!note]`, вкл. вложенные), wikilinks `[[Note|Alias]]`, встраивание изображений `![[img.png|400]]` с поиском по `--vault-root`, трансклюзии заметок `![[Note#Section]]` (`--embed-notes`), чек-листы `- [ ]` / `- [x]`, `==выделение==`, `~~зачёркивание~~`, сноски `[^1]`, скрытие комментариев `%%...%%`.
- **Строгий офлайн-режим (`--offline`):** ассеты MathJax и Mermaid кешируются локально (`~/.cache/md2pdf/assets`) с проверкой **SHA-256** и подключаются в HTML только при наличии формул/диаграмм в документе; при печати в CDP блокируются любые внешние `http(s)://` запросы.
- **Качественный PDF через CDP:** одна сессия браузера на весь пакет или `--watch`, встроенные локальные картинки (base64), рабочие внутренние ссылки-аннотации, дерево закладок (**PDF Outline**), метаданные PDF (`/Title`, `/Author`, `/Subject`, `/Keywords`), нижний колонтитул `X / Y` и опциональный верхний заголовок (`--header-title`).
- **Гибкое оформление и конфигурация:** 4 встроенные темы (`github`, `academic`, `compact`, `dark`), настройка размера страницы (`A4`, `Letter`, `A5`), ориентации (`--landscape`), полей (`--margin`) и пользовательского `--css`; иерархия настроек `CLI > YAML pdf: > md2pdf.toml > defaults`.
- **Пакетная работа и автоматизация:** рекурсивный обход директорий (`--recursive`), glob-паттерны, сохранение структуры подпапок (`--out-dir`), режим наблюдения (`--watch`), строгая проверка предупреждений (`--strict`), экспорт только в HTML (`--html-only`) или сохранение sidecar HTML (`--keep-html`).

---

## Установка и быстрый старт

### Требования

- **Git**, **Python** `>= 3.11` и менеджер окружений [**uv**](https://docs.astral.sh/uv/)
- Установленный **Microsoft Edge** или **Google Chrome** (находится автоматически на Windows/macOS/Linux, либо задаётся через переменную окружения `MD2PDF_BROWSER`)

### Первичная настройка (клонирование, зависимости и офлайн-ассеты)

```powershell
# 1. Клонировать репозиторий и перейти в папку проекта
git clone https://github.com/TEaMeNT/md2pdf.git
cd md2pdf

# 2. Установить зависимости в локальное окружение проекта
uv sync

# (Для разработки и тестов: pytest, pypdfium2, pillow)
uv sync --extra dev

# 3. Скачать и проверить по SHA-256 локальные офлайн-ассеты (MathJax + Mermaid)
uv run md2pdf --download-assets

# 4. (Опционально) Установить CLI глобально, чтобы запускать `md2pdf` из любой папки без `uv run`
uv tool install .
```

### Базовые примеры запуска

```powershell
# Обычная конвертация одного файла (создаст notes.pdf рядом с notes.md)
uv run md2pdf notes.md

# Обычная конвертация папки файлов (создаст .pdf рядом с каждым .md; --recursive включает подпапки)
uv run md2pdf docs/
uv run md2pdf docs/ --recursive --out-dir dist/

# Явный выходной путь, тема academic и строгий офлайн-режим с заголовком в колонтитуле
uv run md2pdf notes.md out/report.pdf --offline --theme academic --header-title

# Пакетная конвертация папки с оглавлением, шапкой frontmatter и проверкой предупреждений
uv run md2pdf docs/ --recursive --out-dir dist/ --toc --frontmatter-header --strict

# Режим автоматической пересборки при изменении файла, конфига или CSS
uv run md2pdf notes.md --watch --theme dark

# Экспорт только автономного HTML без запуска браузера
uv run md2pdf notes.md --html-only

# Совместимость со скриптом в корне репозитория
uv run python md_to_pdf.py notes.md output.pdf
```

---

## Шпаргалка по CLI-флагам

| Флаг / Аргумент | Описание |
| --- | --- |
| `inputs` | Входные `.md`-файлы, директории или glob-паттерны (по умолчанию `theory 5.md`), либо пара `input.md output.pdf`. |
| `-o`, `--output <path>` | Явный путь к выходному `.pdf` (или `.html` при `--html-only`) для одного файла. |
| `--out-dir <dir>` | Корневая директория для результатов с сохранением относительной структуры подпапок. |
| `-r`, `--recursive` | Рекурсивный поиск `*.md` внутри переданных директорий. |
| `--config <path>` | Явный путь к TOML-файлу конфигурации. |
| `--renderer {cdp,cli}` | Движок печати PDF: `cdp` (по умолчанию) или `cli` (fallback через `--print-to-pdf`). |
| `--offline` | Строгий офлайн-режим: запрещает скачивание ассетов и блокирует внешнюю сеть в CDP. |
| `--no-header-footer` | Отключает колонтитулы и нумерацию страниц `X / Y`. |
| `--header-title` | Выводит название документа в верхнем колонтитуле. |
| `--download-assets` | Скачивает и проверяет по SHA-256 ассеты MathJax и Mermaid, после чего завершает работу. |
| `--assets-dir <dir>` | Переопределяет директорию кеша ассетов (также поддерживается `MD2PDF_ASSETS_DIR`). |
| `--theme {github,academic,compact,dark}` | Тема оформления (по умолчанию `github`). |
| `--css <file>` | Подключает пользовательский CSS-файл поверх выбранной темы. |
| `--page-size {A4,Letter,A5}` | Размер страницы CSS `@page` (по умолчанию `A4`). |
| `--landscape` | Альбомная ориентация страницы. |
| `--margin "<css>"` | Поля страницы `@page` (например, `'15mm 20mm'`). |
| `--toc` | Автоматически вставляет оглавление по заголовкам `h2..h3`. |
| `--frontmatter-header` | Рендерит карточку метаданных из YAML frontmatter в начале документа. |
| `--vault-root <dir>` | Корневая директория Obsidian vault для поиска изображений и заметок. |
| `--embed-notes` | Разворачивает трансклюзии заметок `![[Note]]` и `![[Note#Section]]`. |
| `--keep-html` | Сохраняет промежуточный автономный `.html` рядом с итоговым PDF. |
| `--html-only` | Генерирует только автономный `.html` без запуска браузера и создания PDF. |
| `--strict` | Завершается с кодом возврата `2` при наличии любых предупреждений (битые картинки, якоря, циклы). |
| `-w`, `--watch` | Наблюдает за изменениями `.md`, конфига и `--css`, пересобирая PDF в одной CDP-сессии. |
| `--watch-interval <sec>` | Интервал опроса файлов в режиме `--watch` (по умолчанию `0.5` сек). |

---

## Конфигурация: `md2pdf.toml` и YAML frontmatter

### Приоритет настроек

Настройки объединяются по строгому приоритету (от высшего к низшему):

1. **CLI-флаги** (`--theme`, `--margin`, `--offline`, ...)
2. **YAML frontmatter** секция `pdf:` внутри самого Markdown-файла
3. **TOML-конфиг** (`md2pdf.toml` / `config.toml`)
4. **Значения по умолчанию** (`ConversionConfig`)

### Порядок поиска TOML-файла

Если не передан `--config <path>`, конфигурация ищется в следующем порядке:

1. `<директория документа>/md2pdf.toml`
2. `<текущая рабочая директория>/md2pdf.toml`
3. `~/.config/md2pdf/config.toml`

### Пример `md2pdf.toml`

Поддерживаются как плоские ключи, так и таблицы `[md2pdf]`, `[pdf]`, `[page]`, `[obsidian]`. Относительные пути (`css`, `vault_root`, `assets_dir`) разрешаются относительно расположения самого TOML-файла.

```toml
[md2pdf]
theme = "academic"
offline = true
strict = false
toc = true
frontmatter_header = true
header_title = true
keep_html = false

[page]
page_size = "A4"
landscape = false
margin = "20mm 18mm"
css = "styles/custom.css"

[obsidian]
vault_root = "../obsidian-vault"
embed_notes = true
```

### Пример YAML frontmatter и метаданных PDF

Стандартные поля YAML автоматически записываются в Info-словарь PDF (`/Title`, `/Author`, `/Subject`, `/Keywords`) и при включённом `--frontmatter-header` отображаются в шапке документа. Секция `pdf:` позволяет переопределить настройки для конкретной заметки:

```markdown
---
title: Архитектура поискового пайплайна
author: Мария Иванова
date: 2026-12-02
description: Конспект и спецификация RAG-системы
tags: [rag, qdrant, architecture]
pdf:
  theme: compact
  page_size: A4
  landscape: true
  toc: true
  frontmatter_header: true
  embed_notes: true
---
```

> При отсутствии поля `title` в YAML итоговый заголовок определяется по первому `<h1>` документа, а при его отсутствии — по имени файла без расширения.

---

## Темы оформления и кастомный CSS

| Тема | Характер | Дефолтные поля | Особенности |
| --- | --- | --- | --- |
| `github` | Универсальная техническая (по умолчанию) | `20mm 15mm` | Системный sans-serif шрифт, светлая подсветка кода `friendly`, чистые таблицы и callouts. |
| `academic` | Статьи, отчёты, курсовые | `22mm 20mm` | Антиква (Georgia / serif), увеличенные поля, строгая типографика заголовков и таблиц. |
| `compact` | Шпаргалки и справочники | `12mm 10mm` | Уменьшенный кегль (`9.5pt`) и плотные отступы — вмещает максимум текста на лист. |
| `dark` | Тёмное оформление | `20mm 15mm` | Фон `#0d1117`, светлый текст `#e6edf3`, адаптированные цвета Pygments (`github-dark` / `monokai`), MathJax SVG и callouts. |

Свой CSS-файл (`--css custom.css`) добавляется в конец таблицы стилей и может переопределять любые правила темы и `@page`.

---

## Поддерживаемый синтаксис Obsidian и GFM

- **Callouts и GitHub Alerts:** блоки `> [!note]`, `> [!tip]`, `> [!warning]`, `> [!danger]`, `> [!info]`, `> [!example]`, `> [!quote]`, `> [!question]`, `> [!success]`, `> [!bug]` и др., включая вложенные callouts, код и формулы внутри них.
- **Wikilinks:** `[[Page]]` и `[[Page|Псевдоним]]` преобразуются в стилизованные ссылки; внутренние анкеры `[[#Раздел]]` и `[Текст](#раздел)` автоматически сопоставляются с GFM-якорями (`smart_anchor_link_fix`).
- **Медиа и Obsidian Vault (`--vault-root`):** `![[diagram.png]]`, `![[diagram.png|450]]` и стандартные `![alt](path/to/img.png)` поддерживают указание ширины и автоматически встраиваются в HTML/PDF как `data:image/...;base64,...` (подробнее о поиске файлов ниже).
- **Трансклюзии заметок (`--embed-notes`):** `![[Other Note]]` и `![[Other Note#Section]]` рекурсивно подставляют содержимое целевой заметки или конкретного раздела до маскировки, игнорируя код, формулы и `%%...%%`, с защитой от циклов (`source_path` + `_visited`) и ограничением глубины (`max_depth=5`).
- **GFM и разметка текста:** чек-листы `- [ ]` / `- [x]` (рендерятся как чёткие inline-SVG чекбоксы), зачёркивание `~~текст~~`, выделение `==текст==`, сноски `[^1]` (работают в том числе внутри callouts), комментарии Obsidian `%%скрыто%%`, экранированные пайпы `\|` внутри inline-кода в таблицах и экранированный символ доллара `\$` в тексте (например, цены `$100` не путаются с формулами).

### Где должны лежать картинки

Локальные изображения ищутся автоматически в следующем порядке (первое совпадение побеждает):

1. **Рядом с `.md`-файлом или по относительному пути от него** — например, `diagram.png` в той же папке или `pics/diagram.png` в подпапке документа.
2. **В подпапке `images/` рядом с `.md`-файлом** — например, `<папка_документа>/images/diagram.png` (найдётся, даже если в Markdown написано просто `![[diagram.png]]` или `![](diagram.png)`).
3. **По явному пути** — если в Markdown указан абсолютный путь или путь от текущей рабочей директории.
4. **Внутри Obsidian Vault (если задан `--vault-root <dir>` или `vault_root` в конфиге):**
   - `<vault_root>/<путь_из_markdown>`;
   - `<vault_root>/attachments/<имя_файла>`;
   - `<vault_root>/assets/<имя_файла>`;
   - `<vault_root>/images/<имя_файла>`;
   - любая другая подпапка внутри `<vault_root>` по индексу хранилища (с приоритетом `attachments/` → `assets/` → `images/` → самый короткий путь; служебные `.git`, `.obsidian`, `.trash`, `.venv`, `node_modules` пропускаются).

> Поддерживаются `.png`, `.jpg`/`.jpeg`, `.gif`, `.webp`, `.svg`, `.avif`, `.bmp`, `.ico`, а также пробелы (`%20`), кириллица и символ `#` в именах файлов. Если файл не найден, выводится предупреждение (а с флагом `--strict` команда завершится с кодом `2`). Внешние `http(s)://` ссылки не скачиваются и при `--offline` блокируются.

---

## Архитектура пайплайна

Преобразование документа проходит строго упорядоченный конвейер стадий в [`src/md_to_pdf/converter.py`](src/md_to_pdf/converter.py) и [`src/md_to_pdf/pipeline/`](src/md_to_pdf/pipeline/):

```mermaid
flowchart TD
    In(["📄 Входной Markdown"]) --> FM["1. parse_yaml_frontmatter<br/>YAML-шапка и DocumentMetadata"]
    FM --> Tr{"--embed-notes?"}
    Tr -->|Да| Emb["2. resolve_note_transclusions<br/>Подстановка ![[Note]] и защита от циклов"]
    Tr -->|Нет| Seg
    Emb --> Seg

    subgraph Seg ["3. Рекурсивный render_segment с общим TokenVault"]
        direction TB
        C1["extract_obsidian_callouts<br/>Извлечение > [!type]"] --> C2["vault.mask_text<br/>Маскировка Mermaid → код → display/inline LaTeX"]
        C2 --> C3["convert_obsidian_inline + списки<br/>%%...%%, [[...]], ==...==, ~~...~~, $"]
        C3 --> C4["vault.restore_code → markdown.markdown<br/>extra, tables, codehilite, toc"]
        C4 --> C5["Рекурсивный рендер callouts + сноски"]
    end

    Seg --> Post["4. Post-processing HTML<br/>has_math/has_mermaid, чекбоксы SVG, якоря, TOC, шапка, base64"]
    Post --> Assets["5. ensure_asset с SHA-256<br/>Локальные MathJax 3.2.2 и Mermaid 11.17.2 при необходимости"]
    Assets --> Build["6. build_full_html<br/>Тема CSS + хук window.__MD2PDF_READY__"]
    Build --> Mode{"Режим вывода"}
    Mode -->|--html-only| HtmlOut(["🌐 Автономный .html"])
    Mode -->|CDP по умолчанию| CDP["7a. BrowserCDPSession<br/>Строгий офлайн, Page.printToPDF, Outline, колонтитулы"]
    Mode -->|--renderer cli| CLI["7b. Browser CLI fallback<br/>--print-to-pdf во временной папке"]
    CDP --> Meta["8. apply_pdf_metadata<br/>Запись /Title, /Author, /Subject, /Keywords"]
    CLI --> Meta
    Meta --> PdfOut(["📑 Готовый PDF + опциональный .html"])

    classDef io fill:#e0f2fe,stroke:#0369a1,stroke-width:2px,color:#0c4a6e
    classDef stage fill:#f0fdf4,stroke:#15803d,stroke-width:1.5px,color:#14532d
    classDef decision fill:#fef3c7,stroke:#b45309,stroke-width:1.5px,color:#78350f

    class In,HtmlOut,PdfOut io
    class FM,Emb,C1,C2,C3,C4,C5,Post,Assets,Build,CDP,CLI,Meta stage
    class Tr,Mode decision
```

---

## Тестирование и визуальная регрессия

### Запуск тестов

```powershell
# Быстрые тесты (unit-тесты и HTML-инварианты без запуска браузера)
uv run pytest -m "not pdf" -v

# Полная регрессия (включая строгий офлайн-CDP и эталонные PDF)
uv run pytest -v

# Только E2E-тесты генерации PDF
uv run pytest -m pdf -v
```

### Утилита визуального сравнения PDF (`visual_diff`)

Модуль [`tests/regression/visual_diff.py`](tests/regression/visual_diff.py) рендерит страницы PDF через `pypdfium2`, рассчитывает попиксельные метрики (`changed_percent` и `MAE` через `Pillow`) и сохраняет наглядные 3-панельные изображения (`Эталон | Подсветка отличий | Кандидат`) и `report.json` в `.artifacts/visual_diff/`:

```powershell
# Сравнение двух PDF-файлов
uv run python -m tests.regression.visual_diff ref.pdf candidate.pdf --out-dir .artifacts/visual_diff/

# Выгрузить эталонные страницы PDF в PNG (.artifacts/visual_baseline/)
uv run python -m tests.regression.visual_diff ref.pdf --export-baseline .artifacts/visual_baseline/doc/

# Сравнить новый PDF с сохранённым набором PNG и упасть с кодом 1 при отличиях > 0.5%
uv run python -m tests.regression.visual_diff .artifacts/visual_baseline/doc/ candidate.pdf --max-diff-percent 0.5
```
