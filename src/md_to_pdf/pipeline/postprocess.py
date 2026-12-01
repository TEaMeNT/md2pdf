from __future__ import annotations

import base64
import html as html_lib
import mimetypes
import os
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


def smart_anchor_link_fix(html_content: str) -> str:
    """
    Гарантирует, что все локальные ссылки в документе (например, из Оглавления вида <a href="#...">)
    имеют точный целевой ID в HTML.
    Если автор вручную сократил ссылку (например, #8-визуализация-в-matplotlib
    вместо полного заголовка), функция находит соответствующий заголовок и добавляет в него
    дополнительный ID-якорь, делая ссылку 100% кликабельной в PDF.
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
) -> str:
    """
    Заменяет локальные пути картинок на base64 строго в значении атрибута src тега <img>,
    не затрагивая alt, data-src и остальные атрибуты (включая значения в кавычках).
    Ищет картинки в папке документа, а также в подпапке images/.
    """
    def replace_img_tag(tag_match: re.Match[str]) -> str:
        img_tag = tag_match.group(0)

        def replace_attr(attr_match: re.Match[str]) -> str:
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
