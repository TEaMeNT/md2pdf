from __future__ import annotations

import base64
import html as html_lib
import mimetypes
import os
from pathlib import Path
import re
import unicodedata
import urllib.parse

_IMAGE_MIME_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".avif": "image/avif",
    ".bmp": "image/bmp",
    ".ico": "image/x-icon",
}


def _detect_image_mime(file_path: str) -> str:
    """Определяет MIME-тип локальной картинки через mimetypes с надёжным fallback."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext in _IMAGE_MIME_TYPES:
        return _IMAGE_MIME_TYPES[ext]
    guessed, _ = mimetypes.guess_type(file_path)
    if guessed:
        return guessed
    if ext:
        return f"image/{ext.lstrip('.')}"
    return "application/octet-stream"


def gfm_slugify(text: str, separator: str = '-') -> str:
    """
    Генерирует Unicode/GitHub-совместимые якоря (slugs) для заголовков.
    Поддерживает кириллицу, латиницу, цифры и дефисы, удаляя спецсимволы и знаки препинания.
    Именно этот формат используется ссылками в оглавлении Markdown.
    """
    text = text.strip().lower()
    chars = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat.startswith(('P', 'S')):
            if ch in ('-', '_'):
                chars.append(ch)
        else:
            chars.append(ch)
    cleaned = "".join(chars)
    return re.sub(r'\s', separator, cleaned)


def unescape_table_code_pipes(html_content: str) -> str:
    """
    В таблицах Obsidian/GFM вертикальную черту внутри inline-кода экранируют как \\|
    (например, `<\\|im_start\\|>`). В готовом HTML внутри <td>/<th> убираем лишний слэш.
    """
    def fix_cell(cell_match: re.Match[str]) -> str:
        cell_html = cell_match.group(0)
        return re.sub(
            r'(<code[^>]*>)([\s\S]*?)(</code>)',
            lambda cm: cm.group(1) + cm.group(2).replace(r'\|', '|') + cm.group(3),
            cell_html,
        )

    return re.sub(r'<t[dh]\b[^>]*>[\s\S]*?</t[dh]>', fix_cell, html_content, flags=re.IGNORECASE)


def unquote_internal_links(html_content: str) -> str:
    """Декодирует URL-encoded локальные ссылки (%D0%B8... -> ин...) с безопасным экранированием."""
    def repl(m: re.Match[str]) -> str:
        prefix = m.group(1)
        target = html_lib.escape(urllib.parse.unquote(m.group(2)), quote=True)
        suffix = m.group(3)
        return f'<a {prefix}href="#{target}"{suffix}>'
    return re.sub(r'<a\s+([^>]*?)href=["\']#([^"\']+)["\']([^>]*)>', repl, html_content)


def smart_anchor_link_fix(
    html_content: str,
    *,
    warnings: list[str] | None = None,
) -> str:
    """
    Гарантирует, что все локальные ссылки в документе (например, из Оглавления вида <a href="#...">)
    имеют точный целевой ID в HTML.
    Если автор вручную сократил ссылку (например, #8-визуализация-в-matplotlib
    вместо полного заголовка), функция находит соответствующий заголовок и добавляет в него
    дополнительный ID-якорь, делая ссылку 100% кликабельной в PDF.
    Если целевой якорь не найден и не сопоставлен ни с одним заголовком, добавляет предупреждение в warnings.
    """
    existing_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', html_content))

    header_pattern = re.compile(r'(<h([1-6])[^>]*id=["\']([^"\']+)["\'][^>]*>([\s\S]*?)</h\2>)', re.IGNORECASE)
    headers = []
    for match in header_pattern.finditer(html_content):
        headers.append({
            'full': match.group(1),
            'tag': match.group(2),
            'id': match.group(3),
            'text': re.sub(r'<[^>]+>', '', match.group(4)).strip(),
        })

    link_pattern = re.compile(r'<a\s+[^>]*?href=["\']#([^"\']+)["\']', re.IGNORECASE)
    missing_targets: list[str] = []
    seen_targets: set[str] = set()
    for match in link_pattern.finditer(html_content):
        target = match.group(1)
        if target not in existing_ids and target not in seen_targets:
            seen_targets.add(target)
            missing_targets.append(target)

    if not missing_targets:
        return html_content

    added_anchors: dict[str, list[str]] = {}
    for target in missing_targets:
        target_tokens = [t for t in target.split('-') if t]
        best_header = None
        best_score = 0

        for h in headers:
            hid = h['id']
            if hid.startswith(target) or target.startswith(hid):
                score = 100 + len(set(target_tokens) & set(hid.split('-')))
            else:
                h_tokens = set(hid.split('-'))
                common = set(target_tokens) & h_tokens
                num_match = (target_tokens[0] == hid.split('-')[0]) if target_tokens and hid.split('-') else False
                score = len(common) + (10 if num_match else 0)

            if score > best_score and score >= 2:
                best_score = score
                best_header = hid

        if best_header:
            added_anchors.setdefault(best_header, []).append(target)
        elif warnings is not None:
            warnings.append(f"Предупреждение: битая внутренняя ссылка-якорь: #{target}")

    for hid, aliases in added_anchors.items():
        anchor_tags = "".join(
            f'<span id="{html_lib.escape(alias, quote=True)}"></span>'
            for alias in aliases
        )
        target_re = re.compile(
            r'(<h[1-6][^>]*id=["\']' + re.escape(hid) + r'["\'][^>]*>)',
            re.IGNORECASE,
        )
        html_content = target_re.sub(
            lambda m, tags=anchor_tags: m.group(1) + tags,
            html_content,
            count=1,
        )

    return html_content


_TASK_CHECKBOX_UNCHECKED_SVG = (
    '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" '
    'stroke="currentColor" stroke-width="1.5">'
    '<rect x="1.75" y="1.75" width="12.5" height="12.5" rx="2.5"/></svg>'
)
_TASK_CHECKBOX_CHECKED_SVG = (
    '<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor">'
    '<path d="M3.5 1h9A2.5 2.5 0 0 1 15 3.5v9a2.5 2.5 0 0 1-2.5 2.5h-9A2.5 2.5 0 0 1 1 12.5v-9A2.5 2.5 0 0 1 3.5 1Z'
    'm8.28 4.22a.75.75 0 0 0-1.06 0L6.75 9.19 5.28 7.72a.75.75 0 0 0-1.06 1.06l2 2a.75.75 0 0 0 1.06 0l4.5-4.5a.75.75 0 0 0 0-1.06Z"/>'
    '</svg>'
)
_LIST_OR_PROTECTED_TAG_RE = re.compile(
    r'<(/?)(ul|ol|li|pre|code)\b([^>]*)>',
    flags=re.IGNORECASE,
)
_TASK_MARKER_RE = re.compile(
    r'(\s*(?:<p\b[^>]*>\s*)?)\[([ xX])\](?:([ \t]+)|(?=\s*(?:</p>|</li>|<ul\b|<ol\b|$)))'
)
_CLASS_ATTR_RE = re.compile(r'(\bclass\s*=\s*)(["\'])([^"\']*)\2', flags=re.IGNORECASE)


def _add_html_classes(attrs: str, classes_to_add: list[str]) -> str:
    """Добавляет CSS-классы в строку атрибутов HTML-тега, сохраняя существующие."""
    match = _CLASS_ATTR_RE.search(attrs)
    if match:
        existing = match.group(3).split()
        merged = list(existing)
        for cls in classes_to_add:
            if cls not in merged:
                merged.append(cls)
        new_class_attr = f'{match.group(1)}{match.group(2)}{" ".join(merged)}{match.group(2)}'
        return attrs[:match.start()] + new_class_attr + attrs[match.end():]
    added = " ".join(classes_to_add)
    return f'{attrs} class="{added}"'


def convert_task_lists(html_content: str) -> str:
    """
    Преобразует GFM-списки задач (`- [ ]`, `- [x]`, `- [X]`) в HTML:
    добавляет class="task-list-item" (и "task-list-item-checked") к <li>,
    class="task-list" к содержащему их <ul> и заменяет маркер на SVG-чекбокс.
    Не затрагивает обычные <li> и содержимое <pre>/<code>.
    """
    if "[ ]" not in html_content and "[x]" not in html_content and "[X]" not in html_content:
        return html_content

    edits: list[tuple[int, int, str]] = []
    # Элементы стека: [tag_name, start_pos, end_pos, attrs, has_task_item]
    list_stack: list[list[object]] = []
    protected_depth = 0

    for match in _LIST_OR_PROTECTED_TAG_RE.finditer(html_content):
        is_close = bool(match.group(1))
        tag = match.group(2).lower()
        attrs = match.group(3)

        if tag in ("pre", "code"):
            if is_close:
                if protected_depth > 0:
                    protected_depth -= 1
            elif not attrs.rstrip().endswith("/"):
                protected_depth += 1
            continue

        if protected_depth > 0:
            continue

        if tag in ("ul", "ol"):
            if not is_close:
                list_stack.append([tag, match.start(), match.end(), attrs, False])
            else:
                for idx in range(len(list_stack) - 1, -1, -1):
                    if list_stack[idx][0] == tag:
                        entry = list_stack.pop(idx)
                        if tag == "ul" and entry[4]:
                            ul_start = int(entry[1])  # type: ignore[arg-type]
                            ul_end = int(entry[2])  # type: ignore[arg-type]
                            ul_attrs = str(entry[3])
                            new_ul = f"<ul{_add_html_classes(ul_attrs, ['task-list'])}>"
                            edits.append((ul_start, ul_end, new_ul))
                        break
            continue

        # tag == "li"
        if is_close:
            continue

        marker_match = _TASK_MARKER_RE.match(html_content, match.end())
        if not marker_match:
            continue

        prefix = marker_match.group(1)
        state = marker_match.group(2)
        trailing_ws = marker_match.group(3)
        checked = state.lower() == "x"

        li_classes = ["task-list-item"]
        if checked:
            li_classes.append("task-list-item-checked")
        new_li = f"<li{_add_html_classes(attrs, li_classes)}>"
        edits.append((match.start(), match.end(), new_li))

        svg = _TASK_CHECKBOX_CHECKED_SVG if checked else _TASK_CHECKBOX_UNCHECKED_SVG
        checkbox_html = f'<span class="task-checkbox" aria-hidden="true">{svg}</span>'
        if trailing_ws:
            checkbox_html += " "

        marker_start = match.end() + len(prefix)
        edits.append((marker_start, marker_match.end(), checkbox_html))

        if list_stack:
            list_stack[-1][4] = True

    if not edits:
        return html_content

    edits.sort(key=lambda item: item[0])
    chunks: list[str] = []
    cursor = 0
    for start, end, replacement in edits:
        if start < cursor:
            continue
        chunks.append(html_content[cursor:start])
        chunks.append(replacement)
        cursor = end
    chunks.append(html_content[cursor:])
    return "".join(chunks)


_VAULT_SKIP_DIRS = frozenset({".git", ".obsidian", ".trash", ".venv", "node_modules"})
_PREFERRED_ASSET_DIRS = ("attachments", "assets", "images")


def build_vault_file_index(vault_root: str | os.PathLike[str]) -> dict[str, list[Path]]:
    """
    Строит детерминированный индекс файлов хранилища Obsidian (vault).
    Пропускает служебные директории (.git, .obsidian, .trash, .venv, node_modules).
    Индексирует файлы по имени в нижнем регистре и по относительному POSIX-пути,
    сортируя кандидатов с приоритетом attachments/ -> assets/ -> images/ -> более короткий путь.
    """
    root_path = Path(os.fspath(vault_root))
    if not root_path.is_dir():
        return {}

    index: dict[str, list[Path]] = {}
    for dirpath, dirnames, filenames in os.walk(root_path):
        dirnames[:] = sorted(d for d in dirnames if d not in _VAULT_SKIP_DIRS)
        current_dir = Path(dirpath)
        for fname in sorted(filenames):
            file_path = current_dir / fname
            rel = file_path.relative_to(root_path)
            rel_posix = rel.as_posix().lower()
            name_key = fname.lower()
            index.setdefault(name_key, []).append(file_path)
            if rel_posix != name_key:
                index.setdefault(rel_posix, []).append(file_path)

    def _sort_key(path: Path) -> tuple[int, int, str]:
        rel = path.relative_to(root_path)
        parts_lower = [part.lower() for part in rel.parts[:-1]]
        dir_rank = len(_PREFERRED_ASSET_DIRS)
        for idx, preferred in enumerate(_PREFERRED_ASSET_DIRS):
            if preferred in parts_lower:
                dir_rank = idx
                break
        return (dir_rank, len(rel.parts), rel.as_posix().lower())

    for key in index:
        index[key].sort(key=_sort_key)

    return index


def _find_in_vault_index(
    name: str,
    vault_index: dict[str, list[Path]],
) -> str | None:
    posix_name = name.replace("\\", "/").lstrip("./").lower()
    if not posix_name:
        return None

    if "/" in posix_name:
        direct_matches = vault_index.get(posix_name, [])
        for candidate in direct_matches:
            if candidate.is_file():
                return str(candidate)

        basename = posix_name.rsplit("/", 1)[-1]
        by_name = vault_index.get(basename, [])
        suffix = "/" + posix_name
        for candidate in by_name:
            if candidate.as_posix().lower().endswith(suffix) and candidate.is_file():
                return str(candidate)

    basename = posix_name.rsplit("/", 1)[-1]
    for candidate in vault_index.get(basename, []):
        if candidate.is_file():
            return str(candidate)

    return None


_IMG_TAG_RE = re.compile(
    r'<img\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',
    flags=re.IGNORECASE,
)
_HTML_ATTR_RE = re.compile(
    r'(\s+)([A-Za-z_:][\w:.-]*)(\s*=\s*)(?:"([^"]*)"|\'([^\']*)\')',
)


def embed_images_as_base64(
    html_content: str,
    base_dir: str,
    warnings: list[str] | None = None,
    *,
    vault_root: str | os.PathLike[str] | None = None,
    vault_index: dict[str, list[Path]] | None = None,
) -> str:
    """
    Заменяет локальные пути картинок на base64 строго в значении атрибута src тега <img>,
    не затрагивая alt, data-src и остальные атрибуты (включая значения в кавычках).
    Ищет картинки в папке документа, подпапке images/, а затем при наличии vault_root / vault_index —
    в хранилище Obsidian (attachments/, assets/, images/ и индексе vault).
    """
    resolved_vault_root = os.fspath(vault_root) if vault_root is not None else None
    cached_index: dict[str, list[Path]] | None = vault_index
    index_built = vault_index is not None

    def replace_img_tag(tag_match: re.Match[str]) -> str:
        img_tag = tag_match.group(0)

        def replace_attr(attr_match: re.Match[str]) -> str:
            nonlocal cached_index, index_built
            ws = attr_match.group(1)
            attr_name = attr_match.group(2)
            eq = attr_match.group(3)
            if attr_name.lower() != 'src':
                return attr_match.group(0)

            if attr_match.group(4) is not None:
                quote = '"'
                src = attr_match.group(4)
            else:
                quote = "'"
                src = attr_match.group(5) or ''

            if src.startswith(('http://', 'https://', 'data:')):
                return attr_match.group(0)

            unescaped = html_lib.unescape(src)
            stripped = unescaped.split('?')[0].split('#')[0]

            # Сначала пробуем буквальное имя (поддержка файлов с '#' или '?' в имени),
            # затем вариант со снятыми ?query/#fragment (как в URL-ссылках).
            candidate_names: list[str] = []
            for raw_name in (
                urllib.parse.unquote(unescaped),
                unescaped,
                urllib.parse.unquote(stripped),
                stripped,
            ):
                if raw_name and raw_name not in candidate_names:
                    candidate_names.append(raw_name)

            candidate_paths: list[str] = []
            for name in candidate_names:
                candidate_paths.extend([
                    os.path.normpath(os.path.join(base_dir, name)),
                    os.path.normpath(os.path.join(base_dir, 'images', os.path.basename(name))),
                    os.path.normpath(name),
                ])

            found_path = None
            for cp in candidate_paths:
                if os.path.isfile(cp):
                    found_path = cp
                    break

            if found_path is None and resolved_vault_root is not None:
                vault_direct_paths: list[str] = []
                for name in candidate_names:
                    basename = os.path.basename(name)
                    vault_direct_paths.extend([
                        os.path.normpath(os.path.join(resolved_vault_root, name)),
                        os.path.normpath(os.path.join(resolved_vault_root, 'attachments', basename)),
                        os.path.normpath(os.path.join(resolved_vault_root, 'assets', basename)),
                        os.path.normpath(os.path.join(resolved_vault_root, 'images', basename)),
                    ])
                for cp in vault_direct_paths:
                    if os.path.isfile(cp):
                        found_path = cp
                        break

            if found_path is None and (resolved_vault_root is not None or cached_index is not None):
                if not index_built and resolved_vault_root is not None:
                    cached_index = build_vault_file_index(resolved_vault_root)
                    index_built = True
                if cached_index:
                    for name in candidate_names:
                        found_path = _find_in_vault_index(name, cached_index)
                        if found_path:
                            break

            if found_path:
                mime_type = _detect_image_mime(found_path)
                try:
                    with open(found_path, 'rb') as f:
                        encoded = base64.b64encode(f.read()).decode('utf-8')
                    return f"{ws}{attr_name}{eq}{quote}data:{mime_type};base64,{encoded}{quote}"
                except Exception as e:
                    msg = f"Предупреждение: не удалось прочитать картинку {found_path}: {e}"
                    if warnings is not None:
                        warnings.append(msg)
                    print(msg)
            else:
                display_name = urllib.parse.unquote(stripped) or unescaped
                msg = f"Предупреждение: файл картинки не найден: {display_name}"
                if warnings is not None:
                    warnings.append(msg)
                print(msg)
            return attr_match.group(0)

        return _HTML_ATTR_RE.sub(replace_attr, img_tag)

    return _IMG_TAG_RE.sub(replace_img_tag, html_content)


_HEADING_WITH_ID_RE = re.compile(
    r'<h([1-6])\b[^>]*\bid=["\']([^"\']+)["\'][^>]*>([\s\S]*?)</h\1>',
    flags=re.IGNORECASE,
)


_MATH_INLINE_SPAN_RE = re.compile(
    r'(<span\b[^>]*class=["\'][^"\']*\bmath-inline\b[^"\']*["\'][^>]*>[\s\S]*?</span>)',
    flags=re.IGNORECASE,
)


def _format_toc_heading_html(raw_heading_html: str) -> tuple[str, str]:
    """Сохраняет inline-формулы <span class="math-inline"> при очистке тегов заголовка для авто-оглавления."""
    parts = _MATH_INLINE_SPAN_RE.split(raw_heading_html)
    html_parts: list[str] = []
    plain_parts: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            html_parts.append(part)
            plain_parts.append(html_lib.unescape(re.sub(r'<[^>]+>', '', part)))
        else:
            stripped = html_lib.unescape(re.sub(r'<[^>]+>', '', part))
            if stripped:
                html_parts.append(html_lib.escape(stripped))
                plain_parts.append(stripped)
    rendered_html = re.sub(r'\s+', ' ', ''.join(html_parts)).strip()
    plain_text = re.sub(r'\s+', ' ', ''.join(plain_parts)).strip()
    return rendered_html, plain_text


def insert_auto_toc(
    html_body: str,
    *,
    title: str = "Содержание",
    min_level: int = 2,
    max_level: int = 3,
) -> str:
    """
    Собирает заголовки H{min_level}..H{max_level} с атрибутом id и вставляет
    <nav class="auto-toc"> сразу после первого </h1> (или в начало документа).
    Возвращает html_body без изменений, если подходящих заголовков нет.
    """
    items: list[tuple[int, str, str]] = []
    for match in _HEADING_WITH_ID_RE.finditer(html_body):
        level = int(match.group(1))
        if level < min_level or level > max_level:
            continue
        heading_id = match.group(2)
        rendered_text, plain_text = _format_toc_heading_html(match.group(3))
        if not plain_text:
            continue
        items.append((level, heading_id, rendered_text))

    if not items:
        return html_body

    lines: list[str] = [
        '<nav class="auto-toc">',
        f'<div class="auto-toc-title">{html_lib.escape(title)}</div>',
        '<ul>',
    ]
    open_parent_li = False
    open_sublist = False

    for level, heading_id, heading_html in items:
        esc_id = html_lib.escape(heading_id, quote=True)
        link = f'<a href="#{esc_id}">{heading_html}</a>'

        if level <= min_level:
            if open_sublist:
                lines.append('</ul>')
                open_sublist = False
            if open_parent_li:
                lines.append('</li>')
            lines.append(f'<li>{link}')
            open_parent_li = True
        else:
            if open_parent_li:
                if not open_sublist:
                    lines.append('<ul>')
                    open_sublist = True
                lines.append(f'<li>{link}</li>')
            else:
                lines.append(f'<li>{link}</li>')

    if open_sublist:
        lines.append('</ul>')
    if open_parent_li:
        lines.append('</li>')
    lines.append('</ul>')
    lines.append('</nav>')
    toc_html = '\n'.join(lines)

    h1_close = re.search(r'</h1>', html_body, flags=re.IGNORECASE)
    if h1_close:
        idx = h1_close.end()
        return f'{html_body[:idx]}\n{toc_html}{html_body[idx:]}'
    return f'{toc_html}\n{html_body}'
