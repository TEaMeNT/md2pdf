from __future__ import annotations

import html as html_lib
import os
from pathlib import Path
import re
import secrets
from typing import Callable
import markdown

from md_to_pdf.pipeline.frontmatter import strip_yaml_frontmatter
from md_to_pdf.pipeline.lists import (
    _update_fence_state,
    fix_loose_lists,
    fix_nested_list_indent,
)
from md_to_pdf.pipeline.postprocess import build_vault_file_index, gfm_slugify
from md_to_pdf.pipeline.protection import (
    TokenVault,
    _DISPLAY_BRACKET_MATH_RE,
    _DISPLAY_DOLLAR_MATH_RE,
    _FENCE_OPEN_RE,
    _INLINE_CODE_RE,
    _INLINE_DOLLAR_MATH_RE,
    _INLINE_PAREN_MATH_RE,
)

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


def convert_obsidian_inline(text: str) -> str:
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

    # 2. Встроенные картинки/файлы Obsidian ![[target|meta]] и ![[target|alt|width]]
    def embed_repl(m: re.Match[str]) -> str:
        target = m.group(1).strip()
        meta = (m.group(2) or '').strip()

        def format_md_target(raw_target: str) -> str:
            if any(ch in raw_target for ch in (' ', '(', ')')):
                return f'<{raw_target}>'
            return raw_target

        if meta:
            alt_override: str | None = None
            dim_candidate = meta
            if '|' in meta:
                left, right = meta.rsplit('|', 1)
                if re.match(r'^(\d+)(?:x(\d+))?$', right.strip()):
                    alt_override = left.strip()
                    dim_candidate = right.strip()

            dim = re.match(r'^(\d+)(?:x(\d+))?$', dim_candidate)
            if dim:
                width = dim.group(1)
                height = dim.group(2)
                esc_target = html_lib.escape(target, quote=True)
                alt_source = alt_override if alt_override is not None else os.path.basename(target)
                esc_alt = html_lib.escape(alt_source, quote=True)
                style = f'width:{width}px; max-width:95%;'
                if height:
                    style += f' height:{height}px;'
                return f'<img src="{esc_target}" style="{style}" alt="{esc_alt}">'
            esc_alt_md = html_lib.escape(meta, quote=False)
            return f'![{esc_alt_md}]({format_md_target(target)})'
        alt_text = html_lib.escape(os.path.basename(target), quote=False)
        return f'![{alt_text}]({format_md_target(target)})'

    text = re.sub(r'!\[\[([^\]|\n]+?)(?:\|([^\]\n]+))?\]\]', embed_repl, text)

    # 3. Wikilinks [[...]]
    # Убираем дублирование номера в нумерованных списках вида "1. [[#1. Заголовок]]"
    def numbered_wikilink_repl(m: re.Match[str]) -> str:
        indent = m.group(1)
        num = m.group(2)
        delim = m.group(3)
        raw = m.group(4).strip()
        if '|' not in raw and raw.startswith('#'):
            heading = raw.lstrip('#').strip()
            slug = gfm_slugify(heading)
            label = re.sub(rf'^{re.escape(num)}[.)]\s+', '', heading)
            esc_label = html_lib.escape(label, quote=False)
            return f'{indent}{num}{delim} [{esc_label}](#{slug})'
        return m.group(0)

    text = re.sub(
        r'^( *)(\d+)([.)])[ \t]+\[\[([^\]\n]+)\]\]',
        numbered_wikilink_repl,
        text,
        flags=re.MULTILINE,
    )

    def wikilink_repl(m: re.Match[str]) -> str:
        raw = m.group(1).strip()
        if '|' in raw:
            target, alias = raw.split('|', 1)
            target = target.strip()
            alias = alias.strip()
        else:
            target, alias = raw, ''

        if target.startswith('#'):
            heading = target.lstrip('#').strip()
            label = html_lib.escape(alias or heading, quote=False)
            slug = gfm_slugify(heading)
            return f'[{label}](#{slug})'

        if '#' in target:
            note, heading = target.split('#', 1)
            label = alias or f'{note.strip()} › {heading.strip()}'
        else:
            label = alias or target
        return f'<span class="obsidian-wikilink">{html_lib.escape(label)}</span>'

    text = re.sub(r'\[\[([^\]\n]+)\]\]', wikilink_repl, text)

    # 4. Подсветка ==текст==
    text = re.sub(r'==(?=\S)(.+?)(?<=\S)==', r'<mark>\1</mark>', text)

    # 5. Зачёркивание ~~текст~~
    text = re.sub(
        r'(?<!~)~~(?!~)(?=\S)(.+?)(?<=\S)(?<!~)~~(?!~)',
        r'<del>\1</del>',
        text,
    )

    return text


_UNESCAPED_DISPLAY_DOLLARS_RE = re.compile(r'(?<!\\)(?:\\\\)*(?<!\$)\$\$(?!\$)')


def _count_unescaped_display_dollars(line: str) -> int:
    """Подсчитывает количество неэкранированных $$ в строке вне инлайн-кода."""
    without_code = _INLINE_CODE_RE.sub('', line)
    return len(_UNESCAPED_DISPLAY_DOLLARS_RE.findall(without_code))


def extract_obsidian_callouts(
    text: str,
    *,
    vault: TokenVault | None = None,
) -> tuple[str, dict[str, tuple[str, str, str]]]:
    """
    Извлекает Obsidian Callouts / GitHub Alerts вида:
        > [!type]+/- Заголовок
        > Текст блока...
    Обычные цитаты (> текст без [!type]) и fenced-блоки кода (``` / ~~~) НЕ затрагиваются.
    Сохраняет ведущий отступ callout (например, внутри элементов списка).
    Возвращает (text_with_tokens, callout_dict).
    """
    callout_header_re = re.compile(
        r'^([ \t]*)>[ \t]*\[!([A-Za-z0-9_-]+)\]([+-])?(?:[ \t]+(.*?))?[ \t]*$'
    )
    blockquote_line_re = re.compile(r'^[ \t]*>(?:[ \t]?(.*))?$')

    lines = text.split('\n')
    out_lines: list[str] = []
    callouts: dict[str, tuple[str, str, str]] = {}
    idx = 0
    n = len(lines)
    active_fence: tuple[str, int] | None = None
    in_display_math = False

    while idx < n:
        line = lines[idx]
        line_clean = line.rstrip('\r')

        if not in_display_math:
            is_fence, active_fence = _update_fence_state(
                line_clean, active_fence, allow_blockquote=False
            )
            if is_fence or active_fence is not None:
                out_lines.append(line)
                idx += 1
                continue

        was_in_display_math = in_display_math
        dollar_pairs = _count_unescaped_display_dollars(line_clean)
        if dollar_pairs % 2 == 1:
            in_display_math = not in_display_math

        if was_in_display_math or in_display_math:
            out_lines.append(line)
            idx += 1
            continue

        m = callout_header_re.match(line_clean)
        if not m:
            out_lines.append(line)
            idx += 1
            continue

        leading_indent = m.group(1)
        ctype = m.group(2).lower()
        raw_title = (m.group(4) or '').strip()
        idx += 1

        body_lines: list[str] = []
        inner_fence: tuple[str, int] | None = None
        while idx < n:
            cur_clean = lines[idx].rstrip('\r')
            if inner_fence is None and callout_header_re.match(cur_clean):
                break
            bm = blockquote_line_re.match(cur_clean)
            if not bm:
                break
            inner_line = bm.group(1) if bm.group(1) is not None else ''
            _, inner_fence = _update_fence_state(
                inner_line, inner_fence, allow_blockquote=False
            )
            body_lines.append(inner_line)
            idx += 1

        payload = (ctype, raw_title, '\n'.join(body_lines))
        if vault is not None:
            token = vault.register_callout(payload)
        else:
            token = f"XQCALLOUTBLOCK{len(callouts)}X"
        callouts[token] = payload
        # Окружаем токен пустыми строками, чтобы Markdown не склеил его с соседним абзацем,
        # сохраняя ведущий отступ callout (например, внутри элементов списка).
        if out_lines and out_lines[-1].strip() != '':
            out_lines.append('')
        out_lines.append(f"{leading_indent}{token}")
        out_lines.append('')

    return '\n'.join(out_lines), callouts


def render_callout(
    ctype: str,
    raw_title: str,
    body_md: str,
    *,
    restore_code: Callable[[str], str] | None = None,
    extensions: list[str],
    extension_configs: dict,
    vault: TokenVault | None = None,
    render_segment: Callable[[str], str] | None = None,
) -> str:
    """Рендерит извлечённый Obsidian Callout с сохранением Markdown, кода, Mermaid, формул и вложенных callouts."""
    theme, default_title = CALLOUT_TYPES.get(ctype, ('info', ctype.capitalize()))
    icon_svg = CALLOUT_ICONS.get(theme, CALLOUT_ICONS['info'])

    if raw_title:
        if vault is not None:
            title_src = vault.mask_text(raw_title)
            title_src = convert_obsidian_inline(title_src)
            title_src = re.sub(r'(?<!\\)((?:\\\\)*)\\\$', r'\1$', title_src)
            title_src = vault.restore_code(title_src)
        elif restore_code is not None:
            title_src = restore_code(raw_title)
        else:
            title_src = raw_title
        title_html = markdown.markdown(title_src, extensions=['extra'])
        title_html = re.sub(r'^<p>([\s\S]*)</p>$', r'\1', title_html.strip())
    else:
        title_html = html_lib.escape(default_title)

    if body_md.strip():
        if render_segment is not None:
            body_html = render_segment(body_md)
        else:
            body_norm = fix_loose_lists(fix_nested_list_indent(body_md))
            if restore_code is not None:
                body_norm = restore_code(body_norm)
            body_html = markdown.markdown(
                body_norm, extensions=extensions, extension_configs=extension_configs
            )
    else:
        body_html = ''

    return (
        f'<div class="callout callout-{theme}">'
        f'<div class="callout-title"><span class="callout-icon">{icon_svg}</span>'
        f'<span>{title_html}</span></div>'
        f'<div class="callout-body">{body_html}</div>'
        f'</div>'
    )


_NON_NOTE_EXTENSIONS = frozenset({
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.avif', '.bmp', '.ico', '.tiff', '.tif',
    '.mp4', '.webm', '.mov', '.avi', '.mkv', '.ogv',
    '.mp3', '.wav', '.ogg', '.m4a', '.flac', '.aac',
    '.pdf', '.canvas',
})
_ATX_HEADING_RE = re.compile(r'^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$')
_EMBED_SYNTAX_RE = re.compile(r'!\[\[([^\]|\n]+?)(?:\|([^\]\n]+))?\]\]')
_OBSIDIAN_COMMENT_RE = re.compile(r'%%[\s\S]*?%%')


def _mask_raw_protected_spans(md_text: str) -> tuple[str, dict[str, str], str]:
    """
    Временно заменяет fenced-блоки кода/Mermaid, инлайн-код, формулы LaTeX и комментарии %%...%%
    на уникальные токены, сохраняя исходный Markdown без искажений для последующего восстановления.
    """
    nonce = secrets.token_hex(4).upper()
    raw_map: dict[str, str] = {}
    counter = 0

    def _register(raw: str) -> str:
        nonlocal counter
        token = f'XQ{nonce}RAW{counter}X'
        counter += 1
        raw_map[token] = raw
        return token

    lines = md_text.split('\n')
    out_lines: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        m = _FENCE_OPEN_RE.match(line.rstrip('\r'))
        if not m:
            out_lines.append(line)
            i += 1
            continue
        fence, info = m.group(2), m.group(3)
        fence_char = fence[0]
        if fence_char == '`' and '`' in info:
            out_lines.append(line)
            i += 1
            continue
        close_re = re.compile(rf'^[ \t]*{re.escape(fence_char)}{{{len(fence)},}}[ \t]*$')
        close_idx: int | None = None
        for j in range(i + 1, n):
            if close_re.match(lines[j].rstrip('\r')):
                close_idx = j
                break
        if close_idx is None:
            out_lines.append(line)
            i += 1
            continue
        out_lines.append(_register('\n'.join(lines[i : close_idx + 1])))
        i = close_idx + 1

    masked = '\n'.join(out_lines)

    def _mask_prefixed(match: re.Match[str]) -> str:
        prefix = match.group('prefix')
        return prefix + _register(match.group(0)[len(prefix):])

    for pattern in (
        _INLINE_CODE_RE,
        _DISPLAY_DOLLAR_MATH_RE,
        _DISPLAY_BRACKET_MATH_RE,
        _INLINE_PAREN_MATH_RE,
        _INLINE_DOLLAR_MATH_RE,
    ):
        masked = pattern.sub(_mask_prefixed, masked)

    masked = _OBSIDIAN_COMMENT_RE.sub(lambda m: _register(m.group(0)), masked)
    return masked, raw_map, nonce


def _extract_markdown_section(md_body: str, section_name: str) -> str | None:
    """
    Извлекает заголовок #section_name и всё его содержимое до следующего заголовка
    такого же или более высокого уровня (игнорируя # внутри fenced-блоков кода).
    """
    target_cf = section_name.strip().casefold()
    target_slug = gfm_slugify(section_name.strip())

    lines = md_body.split('\n')
    active_fence: tuple[str, int] | None = None
    start_idx: int | None = None
    start_level = 0
    end_idx = len(lines)

    for idx, line in enumerate(lines):
        clean = line.rstrip('\r')
        is_fence, active_fence = _update_fence_state(clean, active_fence, allow_blockquote=False)
        if is_fence or active_fence is not None:
            continue

        hm = _ATX_HEADING_RE.match(clean)
        if not hm:
            continue

        level = len(hm.group(1))
        heading_text = hm.group(2).strip()

        if start_idx is None:
            if heading_text.casefold() == target_cf or (
                target_slug and gfm_slugify(heading_text) == target_slug
            ):
                start_idx = idx
                start_level = level
        else:
            if level <= start_level:
                end_idx = idx
                break

    if start_idx is None:
        return None
    return '\n'.join(lines[start_idx:end_idx]).strip('\r\n')


def _resolve_note_file(
    note_part: str,
    *,
    base_dir: str | os.PathLike[str] | None,
    vault_root: str | os.PathLike[str] | None,
    vault_index: dict[str, list[Path]] | None,
) -> Path | None:
    rel_target = note_part.strip().replace('\\', '/').lstrip('./')
    if not rel_target:
        return None

    if rel_target.lower().endswith('.md'):
        candidates = [rel_target]
    else:
        candidates = [f'{rel_target}.md', rel_target]

    for root in (base_dir, vault_root):
        if root is None:
            continue
        root_path = Path(os.fspath(root))
        for cand in candidates:
            candidate_path = root_path / cand
            if candidate_path.is_file():
                return candidate_path

    if vault_index:
        for cand in candidates:
            posix_cand = cand.lower()
            if '/' in posix_cand:
                for p in vault_index.get(posix_cand, []):
                    if p.is_file():
                        return p
                basename = posix_cand.rsplit('/', 1)[-1]
                suffix = '/' + posix_cand
                for p in vault_index.get(basename, []):
                    if p.as_posix().lower().endswith(suffix) and p.is_file():
                        return p
            else:
                for p in vault_index.get(posix_cand, []):
                    if p.is_file():
                        return p

    return None


def resolve_note_transclusions(
    md_text: str,
    *,
    source_path: str | os.PathLike[str] | None = None,
    base_dir: str | os.PathLike[str] | None = None,
    vault_root: str | os.PathLike[str] | None = None,
    vault_index: dict[str, list[Path]] | None = None,
    max_depth: int = 5,
    warnings: list[str] | None = None,
    _visited: frozenset[Path] | None = None,
    _depth: int = 0,
) -> str:
    """
    Рекурсивно раскрывает трансклюзии заметок Obsidian `![[Other Note]]` и `![[Other Note#Section]]`
    вне fenced/inline кода, формул LaTeX и комментариев `%%...%%`.
    Изображения и медиафайлы не затрагиваются.
    Защищает от циклов (_visited, включая source_path) и превышения глубины (max_depth),
    записывая предупреждения в warnings.
    """
    if '![[' not in md_text:
        return md_text

    if _visited is not None:
        visited = _visited
    elif source_path is not None:
        visited = frozenset({Path(os.fspath(source_path)).resolve()})
    else:
        visited = frozenset()

    effective_base_dir = (
        Path(os.fspath(source_path)).resolve().parent
        if base_dir is None and source_path is not None
        else base_dir
    )
    effective_index = vault_index
    index_built = vault_index is not None

    masked, raw_map, nonce = _mask_raw_protected_spans(md_text)

    def _replace_embed(match: re.Match[str]) -> str:
        nonlocal effective_index, index_built
        raw_target = match.group(1).strip()
        alias = (match.group(2) or '').strip()

        if '#' in raw_target:
            note_part, section_part = raw_target.split('#', 1)
            note_part = note_part.strip()
            section_part = section_part.strip()
        else:
            note_part, section_part = raw_target, None

        if not note_part:
            return match.group(0)

        ext = os.path.splitext(note_part)[1].lower()
        if ext in _NON_NOTE_EXTENSIONS:
            return match.group(0)

        label = alias or (f'{note_part} › {section_part}' if section_part else note_part)
        fallback_html = f'<span class="obsidian-wikilink">{html_lib.escape(label)}</span>'

        if _depth >= max_depth:
            if warnings is not None:
                warnings.append(
                    f'Предупреждение: превышена максимальная глубина встраивания заметок ({max_depth}): {raw_target}'
                )
            return fallback_html

        if not index_built and vault_root is not None:
            effective_index = build_vault_file_index(vault_root)
            index_built = True

        found_path = _resolve_note_file(
            note_part,
            base_dir=effective_base_dir,
            vault_root=vault_root,
            vault_index=effective_index,
        )
        if found_path is None:
            if warnings is not None:
                warnings.append(
                    f'Предупреждение: заметка для встраивания не найдена: {raw_target}'
                )
            return fallback_html

        resolved = found_path.resolve()
        if resolved in visited:
            if warnings is not None:
                warnings.append(
                    f'Предупреждение: обнаружена циклическая ссылка при встраивании заметки: {raw_target}'
                )
            return fallback_html

        note_raw = resolved.read_text(encoding='utf-8')
        note_body = strip_yaml_frontmatter(note_raw)

        if section_part:
            extracted = _extract_markdown_section(note_body, section_part)
            if extracted is None:
                if warnings is not None:
                    warnings.append(
                        f"Предупреждение: раздел '#{section_part}' не найден в заметке {note_part}"
                    )
                return fallback_html
            note_body = extracted

        return resolve_note_transclusions(
            note_body,
            base_dir=resolved.parent,
            vault_root=vault_root,
            vault_index=effective_index,
            max_depth=max_depth,
            warnings=warnings,
            _visited=visited | {resolved},
            _depth=_depth + 1,
        )

    replaced = _EMBED_SYNTAX_RE.sub(_replace_embed, masked)
    if raw_map:
        token_re = re.compile(rf'XQ{re.escape(nonce)}RAW\d+X')
        replaced = token_re.sub(lambda m: raw_map[m.group(0)], replaced)
    return replaced
