import os
import re
import markdown

from md_to_pdf.pipeline.lists import fix_loose_lists, fix_nested_list_indent
from md_to_pdf.pipeline.postprocess import gfm_slugify

# Настройки оформления Obsidian Callouts / GitHub Alerts
CALLOUT_TYPES = {
    'note':      ('info',      'Заметка'),
    'info':      ('info',      'Информация'),
    'todo':      ('info',      'Задача'),
    'abstract':  ('important', 'Кратко'),
    'summary':   ('important', 'Итог'),
    'tldr':      ('important', 'TL;DR'),
    'important': ('important', 'Важно'),
    'tip':       ('tip',       'Совет'),
    'hint':      ('tip',       'Подсказка'),
    'success':   ('tip',       'Готово'),
    'check':     ('tip',       'Проверено'),
    'done':      ('tip',       'Выполнено'),
    'question':  ('faq',       'Вопрос'),
    'help':      ('faq',       'Помощь'),
    'faq':       ('faq',       'Ответ'),
    'warning':   ('warning',   'Внимание'),
    'caution':   ('warning',   'Осторожно'),
    'attention': ('warning',   'Внимание'),
    'failure':   ('danger',    'Ошибка'),
    'fail':      ('danger',    'Ошибка'),
    'missing':   ('danger',    'Отсутствует'),
    'danger':    ('danger',    'Опасно'),
    'error':     ('danger',    'Ошибка'),
    'bug':       ('danger',    'Баг'),
    'example':   ('example',   'Пример'),
    'quote':     ('quote',     'Цитата'),
    'cite':      ('quote',     'Цитата'),
}

CALLOUT_ICONS = {
    'info':      '<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="M8 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13ZM0 8a8 8 0 1 1 16 0A8 8 0 0 1 0 8Zm6.5-.25A.75.75 0 0 1 7.25 7h1a.75.75 0 0 1 .75.75v2.75h.25a.75.75 0 0 1 0 1.5h-2a.75.75 0 0 1 0-1.5h.25v-2h-.25a.75.75 0 0 1-.75-.75ZM8 6a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/></svg>',
    'tip':       '<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="M8 1.5c-2.363 0-4 1.69-4 3.75 0 .984.424 1.625.984 2.304l.214.253c.223.264.47.556.673.848.284.411.537.896.621 1.49a.75.75 0 0 1-1.484.211c-.04-.282-.163-.547-.37-.847a8.456 8.456 0 0 0-.542-.68c-.084-.1-.173-.205-.268-.32C3.201 7.75 2.5 6.766 2.5 5.25 2.5 2.31 4.863 0 8 0s5.5 2.31 5.5 5.25c0 1.516-.701 2.5-1.328 3.259-.095.115-.184.22-.268.319-.207.245-.383.453-.541.681-.208.3-.33.565-.37.847a.751.751 0 0 1-1.485-.212c.084-.593.337-1.078.621-1.489.203-.292.45-.584.673-.848.075-.088.147-.173.213-.253.561-.679.985-1.32.985-2.304 0-2.06-1.637-3.75-4-3.75ZM5.75 12h4.5a.75.75 0 0 1 0 1.5h-4.5a.75.75 0 0 1 0-1.5ZM6 15.25a.75.75 0 0 1 .75-.75h2.5a.75.75 0 0 1 0 1.5h-2.5a.75.75 0 0 1-.75-.75Z"/></svg>',
    'important': '<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="M0 1.75C0 .784.784 0 1.75 0h12.5C15.216 0 16 .784 16 1.75v9.5A1.75 1.75 0 0 1 14.25 13H8.06l-2.573 2.573A1.458 1.458 0 0 1 3 14.543V13H1.75A1.75 1.75 0 0 1 0 11.25Zm1.75-.25a.25.25 0 0 0-.25.25v9.5c0 .138.112.25.25.25h2a.75.75 0 0 1 .75.75v2.19l2.72-2.72a.749.749 0 0 1 .53-.22h6.5a.25.25 0 0 0 .25-.25v-9.5a.25.25 0 0 0-.25-.25Zm7 2.25v2.5a.75.75 0 0 1-1.5 0v-2.5a.75.75 0 0 1 1.5 0ZM9 9a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/></svg>',
    'warning':   '<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="M6.457 1.047c.659-1.234 2.427-1.234 3.086 0l6.082 11.378A1.75 1.75 0 0 1 14.082 15H1.918a1.75 1.75 0 0 1-1.543-2.575Zm1.763.707a.25.25 0 0 0-.44 0L1.698 13.132a.25.25 0 0 0 .22.368h12.164a.25.25 0 0 0 .22-.368Zm.53 3.996v2.5a.75.75 0 0 1-1.5 0v-2.5a.75.75 0 0 1 1.5 0ZM9 11a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/></svg>',
    'danger':    '<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="M4.47.22A.749.749 0 0 1 5 0h6c.199 0 .389.079.53.22l4.25 4.25c.141.14.22.331.22.53v6a.749.749 0 0 1-.22.53l-4.25 4.25A.749.749 0 0 1 11 16H5a.749.749 0 0 1-.53-.22L.22 11.53A.749.749 0 0 1 0 11V5c0-.199.079-.389.22-.53Zm.84 1.28L1.5 5.31v5.38l3.81 3.81h5.38l3.81-3.81V5.31L10.69 1.5ZM8 4a.75.75 0 0 1 .75.75v3.5a.75.75 0 0 1-1.5 0v-3.5A.75.75 0 0 1 8 4Zm0 8a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/></svg>',
    'faq':       '<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="M0 8a8 8 0 1 1 16 0A8 8 0 0 1 0 8Zm8-6.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13ZM6.92 6.085h.001a.749.749 0 1 1-1.342-.67c.169-.339.436-.701.849-.977C6.845 4.16 7.369 4 8 4a2.756 2.756 0 0 1 1.637.525c.503.377.863.965.863 1.725 0 .448-.115.83-.329 1.15-.205.307-.47.513-.692.662-.109.072-.22.138-.313.195l-.006.004a6.24 6.24 0 0 0-.26.16.952.952 0 0 0-.276.245.75.75 0 0 1-1.248-.832c.184-.264.42-.489.692-.661.103-.067.207-.132.313-.195l.007-.004c.1-.061.182-.11.258-.161a.969.969 0 0 0 .277-.245C8.96 6.514 9 6.427 9 6.25a.612.612 0 0 0-.262-.525A1.27 1.27 0 0 0 8 5.5c-.369 0-.595.09-.74.187a1.01 1.01 0 0 0-.34.398ZM9 11a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/></svg>',
    'example':   '<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z"/></svg>',
    'quote':     '<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor"><path d="M1.75 2.5h10.5a.75.75 0 0 1 0 1.5H1.75a.75.75 0 0 1 0-1.5Zm4 5h8.5a.75.75 0 0 1 0 1.5h-8.5a.75.75 0 0 1 0-1.5Zm0 5h8.5a.75.75 0 0 1 0 1.5h-8.5a.75.75 0 0 1 0-1.5ZM2.5 7.75v6a.75.75 0 0 1-1.5 0v-6a.75.75 0 0 1 1.5 0Z"/></svg>',
}


def convert_obsidian_inline(text):
    """
    Преобразует инлайн-синтаксис Obsidian (вызывается ПОСЛЕ маскировки кода и формул):
    - Комментарии %%...%% удаляются.
    - Встраивание картинок ![[file.png]] / ![[file.png|500]] -> стандартные картинки.
    - Внутренние якоря [[#Заголовок]] / [[#Заголовок|Текст]] -> [Текст](#slug).
    - Внешние вики-ссылки [[Заметка|Текст]] / [[Заметка]] -> аккуратный текст без [[ ]].
    - Подсветка ==текст== -> <mark>текст</mark>.
    """
    # 1. Комментарии Obsidian %%...%%
    text = re.sub(r'%%[\s\S]*?%%', '', text)

    # 2. Встроенные картинки/файлы Obsidian ![[target|meta]]
    def embed_repl(m):
        target = m.group(1).strip()
        meta = (m.group(2) or '').strip()
        if meta:
            dim = re.match(r'^(\d+)(?:x(\d+))?$', meta)
            if dim:
                width = dim.group(1)
                return f'<img src="{target}" style="max-width:{width}px;" alt="{os.path.basename(target)}">'
            return f'![{meta}]({target})'
        return f'![{os.path.basename(target)}]({target})'

    text = re.sub(r'!\[\[([^\]|\n]+?)(?:\|([^\]\n]+))?\]\]', embed_repl, text)

    # 3. Wikilinks [[...]]
    # Убираем дублирование номера в нумерованных списках вида "1. [[#1. Заголовок]]"
    def numbered_wikilink_repl(m):
        indent = m.group(1)
        num = m.group(2)
        delim = m.group(3)
        raw = m.group(4).strip()
        if '|' not in raw and raw.startswith('#'):
            heading = raw.lstrip('#').strip()
            slug = gfm_slugify(heading)
            label = re.sub(rf'^{re.escape(num)}[.)]\s+', '', heading)
            return f'{indent}{num}{delim} [{label}](#{slug})'
        return m.group(0)

    text = re.sub(
        r'^( *)(\d+)([.)])[ \t]+\[\[([^\]\n]+)\]\]',
        numbered_wikilink_repl,
        text,
        flags=re.MULTILINE,
    )

    def wikilink_repl(m):
        raw = m.group(1).strip()
        if '|' in raw:
            target, alias = raw.split('|', 1)
            target = target.strip()
            alias = alias.strip()
        else:
            target, alias = raw, ''

        if target.startswith('#'):
            heading = target.lstrip('#').strip()
            label = alias or heading
            slug = gfm_slugify(heading)
            return f'[{label}](#{slug})'

        if '#' in target:
            note, heading = target.split('#', 1)
            label = alias or f'{note.strip()} › {heading.strip()}'
        else:
            label = alias or target
        return f'<span class="obsidian-wikilink">{label}</span>'

    text = re.sub(r'\[\[([^\]\n]+)\]\]', wikilink_repl, text)

    # 4. Подсветка ==текст==
    text = re.sub(r'==(?=\S)(.+?)(?<=\S)==', r'<mark>\1</mark>', text)

    return text


def extract_obsidian_callouts(text):
    """
    Извлекает Obsidian Callouts / GitHub Alerts вида:
        > [!type]+/- Заголовок
        > Текст блока...
    Обычные цитаты (> текст без [!type]) НЕ затрагиваются.
    Возвращает (text_with_tokens, callout_dict).
    """
    callout_header_re = re.compile(
        r'^[ \t]*>[ \t]*\[!([A-Za-z0-9_-]+)\]([+-])?(?:[ \t]+(.*?))?[ \t]*$'
    )
    blockquote_line_re = re.compile(r'^[ \t]*>(?:[ \t]?(.*))?$')

    lines = text.split('\n')
    out_lines = []
    callouts = {}
    idx = 0
    n = len(lines)

    while idx < n:
        m = callout_header_re.match(lines[idx])
        if not m:
            out_lines.append(lines[idx])
            idx += 1
            continue

        ctype = m.group(1).lower()
        raw_title = (m.group(3) or '').strip()
        idx += 1

        body_lines = []
        while idx < n:
            bm = blockquote_line_re.match(lines[idx])
            if not bm:
                break
            body_lines.append(bm.group(1) if bm.group(1) is not None else '')
            idx += 1

        token = f"XQCALLOUTBLOCK{len(callouts)}X"
        callouts[token] = (ctype, raw_title, '\n'.join(body_lines))
        # Окружаем токен пустыми строками, чтобы Markdown не склеил его с соседним абзацем
        if out_lines and out_lines[-1].strip() != '':
            out_lines.append('')
        out_lines.append(token)
        out_lines.append('')

    return '\n'.join(out_lines), callouts


def render_callout(ctype, raw_title, body_md, *, restore_code, extensions, extension_configs):
    """Рендерит извлечённый Obsidian Callout с сохранением Markdown, кода и формул внутри."""
    theme, default_title = CALLOUT_TYPES.get(ctype, ('info', ctype.capitalize()))
    icon_svg = CALLOUT_ICONS.get(theme, CALLOUT_ICONS['info'])

    title_src = restore_code(raw_title) if raw_title else default_title
    title_html = markdown.markdown(title_src, extensions=['extra'])
    title_html = re.sub(r'^<p>([\s\S]*)</p>$', r'\1', title_html.strip())

    body_norm = fix_loose_lists(fix_nested_list_indent(body_md))
    body_norm = restore_code(body_norm)
    body_html = markdown.markdown(
        body_norm, extensions=extensions, extension_configs=extension_configs
    ) if body_norm.strip() else ''

    return (
        f'<div class="callout callout-{theme}">'
        f'<div class="callout-title"><span class="callout-icon">{icon_svg}</span>'
        f'<span>{title_html}</span></div>'
        f'<div class="callout-body">{body_html}</div>'
        f'</div>'
    )
