from pygments.formatters import HtmlFormatter

DOCUMENT_CSS_TEMPLATE = """        @page {{
            size: A4;
            margin: 20mm 15mm 20mm 15mm;
            @bottom-right {{
                content: counter(page);
            }}
        }}

        /* КАТЕГОРИЧЕСКИ ОТКЛЮЧАЕМ ПОЛОСЫ ПРОКРУТКИ В PDF */
        ::-webkit-scrollbar {{
            display: none !important;
            width: 0 !important;
            height: 0 !important;
        }}

        * {{
            scrollbar-width: none !important;
            -ms-overflow-style: none !important;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
            font-size: 11pt;
            line-height: 1.6;
            color: #24292e;
            background-color: #fff;
            margin: 0;
            padding: 0;
        }}

        h1, h2, h3, h4, h5, h6 {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
            color: #1a1f2c;
            margin-top: 24px;
            margin-bottom: 12px;
            font-weight: 600;
            page-break-after: avoid;
            break-after: avoid;
        }}

        h1 {{
            font-size: 20pt;
            border-bottom: 2px solid #eaecef;
            padding-bottom: 8px;
            margin-top: 0;
        }}

        h2 {{
            font-size: 15pt;
            border-bottom: 1px solid #eaecef;
            padding-bottom: 6px;
        }}

        h3 {{
            font-size: 13pt;
        }}

        p, ul, ol {{
            margin-top: 0;
            margin-bottom: 12px;
        }}

        li {{
            margin-bottom: 4px;
        }}

        /* Картинки: сохранение пропорций и поддержка явной ширины из Obsidian (не шире 95% листа) */
        img {{
            max-width: 95%;
            height: auto;
            display: block;
            margin: 18px auto;
            border-radius: 6px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            page-break-inside: avoid;
            break-inside: avoid;
            object-fit: contain;
        }}

        /* Таблицы: разрешаем разрыв длинных таблиц с повтором шапки и переносом длинных слов */
        table {{
            border-collapse: collapse;
            width: 100%;
            margin: 16px 0;
            font-size: 10pt;
        }}

        thead {{
            display: table-header-group;
        }}

        tr {{
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        th, td {{
            border: 1px solid #dfe2e5;
            padding: 8px 12px;
            text-align: left;
            overflow-wrap: break-word;
            word-wrap: break-word;
        }}

        th {{
            background-color: #f6f8fa;
            font-weight: 600;
        }}

        tr:nth-child(2n) {{
            background-color: #fafbfc;
        }}

        /* Умная пагинация: короткие блоки удерживаются целиком, длинные аккуратно разрываются */
        .keep-together {{
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        /* Блоки кода: автоматический перенос длинных строк без полос прокрутки */
        .codehilite, pre {{
            background-color: #f8fafc !important;
            border: 1px solid #e2e8f0 !important;
            border-radius: 6px;
            padding: 12px 14px;
            font-size: 9.5pt;
            line-height: 1.45;
            font-family: Consolas, "Fira Code", "Liberation Mono", Menlo, Courier, monospace;
            orphans: 3;
            widows: 3;
            margin: 16px 0;
            white-space: pre-wrap !important;
            word-break: break-word !important;
            overflow: visible !important;
        }}

        code {{
            background-color: rgba(27,31,35,0.05);
            padding: 0.2em 0.4em;
            border-radius: 3px;
            font-size: 90%;
            font-family: Consolas, "Fira Code", "Liberation Mono", Menlo, Courier, monospace;
        }}

        .codehilite pre {{
            background-color: transparent !important;
            border: none !important;
            padding: 0 !important;
            margin: 0 !important;
        }}

        /* Встроенные стили подсветки синтаксиса Pygments */
        {pygments_css}

        /* Дополнительные акценты для подсветки кода */
        .codehilite .k  {{ color: #0000aa; font-weight: bold; }}
        .codehilite .kn {{ color: #0000aa; font-weight: bold; }}
        .codehilite .nf {{ color: #0066bb; font-weight: bold; }}
        .codehilite .s, .codehilite .s1, .codehilite .s2 {{ color: #ba2121; }}
        .codehilite .c, .codehilite .c1 {{ color: #008800; font-style: italic; }}
        .codehilite .mi, .codehilite .mf {{ color: #009999; font-weight: bold; }}
        .codehilite .nb {{ color: #0086b3; }}
        .codehilite .o  {{ color: #666666; }}

        /* Математические формулы: автоматическое масштабирование под страницу БЕЗ скроллбаров */
        .math-display {{
            text-align: center;
            margin: 14px 0;
            max-width: 100% !important;
            overflow: visible !important;
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .math-display mjx-container[jax="SVG"] {{
            max-width: 100% !important;
            overflow: visible !important;
            margin: 8px 0 !important;
            outline: none;
        }}

        .math-display mjx-container[jax="SVG"] > svg {{
            max-width: 100% !important;
            height: auto !important;
            display: inline-block;
        }}

        .math-inline {{
            display: inline;
        }}

        .math-inline mjx-container[jax="SVG"] > svg {{
            max-width: 100% !important;
            height: auto !important;
        }}

        /* Цитаты и заметки */
        blockquote {{
            margin: 14px 0;
            padding: 4px 16px;
            color: #57606a;
            border-left: 4px solid #0969da;
            background-color: #f8fafc;
            border-radius: 0 6px 6px 0;
        }}

        blockquote p {{
            margin-top: 6px;
            margin-bottom: 6px;
        }}

        blockquote ul, blockquote ol {{
            padding-left: 22px;
            margin-top: 6px;
            margin-bottom: 8px;
        }}

        /* Obsidian Callouts / GitHub Alerts */
        .callout {{
            margin: 14px 0;
            border-radius: 6px;
            border: 1px solid #d0d7de;
            border-left-width: 4px;
            background-color: #f8fafc;
            orphans: 3;
            widows: 3;
        }}

        .callout-title {{
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 8px 14px;
            font-weight: 600;
            font-size: 10.5pt;
            line-height: 1.35;
            border-radius: 2px 5px 0 0;
            page-break-after: avoid;
            break-after: avoid;
        }}

        .callout-icon {{
            display: inline-flex;
            align-items: center;
            flex-shrink: 0;
        }}

        .callout-body {{
            padding: 6px 14px 10px 14px;
            color: #24292e;
            orphans: 3;
            widows: 3;
        }}

        .callout-body > :first-child {{
            margin-top: 2px;
        }}

        .callout-body > :last-child {{
            margin-bottom: 0;
        }}

        .callout-body > .callout {{
            margin: 10px 0;
        }}

        .callout-info      {{ border-color: #d0e1fd; border-left-color: #0969da; background-color: #f4f8ff; }}
        .callout-info      > .callout-title {{ color: #0550ae; background-color: #e8f2ff; }}

        .callout-tip       {{ border-color: #ccead4; border-left-color: #1a7f37; background-color: #f3fbf5; }}
        .callout-tip       > .callout-title {{ color: #116329; background-color: #e4f7ea; }}

        .callout-important {{ border-color: #dfd2fb; border-left-color: #8250df; background-color: #f8f5ff; }}
        .callout-important > .callout-title {{ color: #6639ba; background-color: #efe8ff; }}

        .callout-warning   {{ border-color: #f5df9c; border-left-color: #bf8700; background-color: #fffbf0; }}
        .callout-warning   > .callout-title {{ color: #9a6700; background-color: #fff3cf; }}

        .callout-danger    {{ border-color: #f7c6c9; border-left-color: #cf222e; background-color: #fff5f5; }}
        .callout-danger    > .callout-title {{ color: #a40e26; background-color: #ffe6e8; }}

        .callout-faq       {{ border-color: #c2e7f0; border-left-color: #0e7490; background-color: #f2fbfd; }}
        .callout-faq       > .callout-title {{ color: #155e75; background-color: #e1f5fa; }}

        .callout-example   {{ border-color: #d4d2fc; border-left-color: #4f46e5; background-color: #f5f5ff; }}
        .callout-example   > .callout-title {{ color: #3730a3; background-color: #eae9fe; }}

        .callout-quote     {{ border-color: #d8dee4; border-left-color: #6e7781; background-color: #f6f8fa; }}
        .callout-quote     > .callout-title {{ color: #57606a; background-color: #eaeef2; }}

        /* Подсветка Obsidian ==текст== и внешние вики-ссылки */
        mark {{
            background-color: #fff3b0;
            color: #1f2328;
            padding: 0.05em 0.25em;
            border-radius: 3px;
        }}

        .obsidian-wikilink {{
            color: #0969da;
            font-weight: 500;
        }}

        /* Диаграммы Mermaid */
        .mermaid {{
            display: flex;
            justify-content: center;
            margin: 18px 0;
            page-break-inside: avoid;
            break-inside: avoid;
        }}

        .mermaid svg {{
            max-width: 100% !important;
            max-height: 235mm !important;
            width: auto !important;
            height: auto !important;
        }}

        a {{
            color: #0969da;
            text-decoration: none;
        }}

        hr {{
            height: 1px;
            background-color: #e1e4e8;
            border: none;
            margin: 24px 0;
        }}"""


def get_pygments_css(style: str = "friendly") -> str:
    """Возвращает CSS-стили подсветки синтаксиса Pygments."""
    return HtmlFormatter(style=style).get_style_defs(".codehilite")


def get_document_css(pygments_css: str | None = None) -> str:
    """Возвращает полный блок CSS документа с встроенными стилями Pygments."""
    if pygments_css is None:
        pygments_css = get_pygments_css()
    return DOCUMENT_CSS_TEMPLATE.format(pygments_css=pygments_css)
