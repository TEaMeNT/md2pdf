import base64
import os
import re
import unicodedata
import urllib.parse


def gfm_slugify(text, separator='-'):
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


def unescape_table_code_pipes(html_content):
    """
    В таблицах Obsidian/GFM вертикальную черту внутри inline-кода экранируют как \\|
    (например, `<\\|im_start\\|>`). В готовом HTML внутри <td>/<th> убираем лишний слэш.
    """
    def fix_cell(cell_match):
        cell_html = cell_match.group(0)
        return re.sub(
            r'(<code[^>]*>)([\s\S]*?)(</code>)',
            lambda cm: cm.group(1) + cm.group(2).replace(r'\|', '|') + cm.group(3),
            cell_html,
        )

    return re.sub(r'<t[dh]\b[^>]*>[\s\S]*?</t[dh]>', fix_cell, html_content, flags=re.IGNORECASE)


def unquote_internal_links(html_content):
    """Декодирует URL-encoded локальные ссылки (%D0%B8... -> ин...)."""
    def repl(m):
        prefix = m.group(1)
        target = urllib.parse.unquote(m.group(2))
        suffix = m.group(3)
        return f'<a {prefix}href="#{target}"{suffix}>'
    return re.sub(r'<a\s+([^>]*?)href=["\']#([^"\']+)["\']([^>]*)>', repl, html_content)


def smart_anchor_link_fix(html_content):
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
    missing_targets = set()
    for match in link_pattern.finditer(html_content):
        target = match.group(1)
        if target not in existing_ids:
            missing_targets.add(target)

    if not missing_targets:
        return html_content

    added_anchors = {}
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
        anchor_tags = "".join(f'<span id="{alias}"></span>' for alias in aliases)
        target_re = re.compile(r'(<h[1-6][^>]*id=["\']' + re.escape(hid) + r'["\'][^>]*>)', re.IGNORECASE)
        html_content = target_re.sub(r'\1' + anchor_tags, html_content, count=1)

    return html_content


def embed_images_as_base64(html_content, base_dir, warnings=None):
    """
    Заменяет локальные пути картинок на base64 прямо в HTML.
    Ищет картинки в папке документа, а также в подпапке images/.
    """
    def replacer(match):
        img_tag = match.group(0)
        src = match.group(1)
        if src.startswith(('http://', 'https://', 'data:')):
            return img_tag

        clean_src = src.split('?')[0].split('#')[0]
        candidate_paths = [
            os.path.normpath(os.path.join(base_dir, clean_src)),
            os.path.normpath(os.path.join(base_dir, 'images', os.path.basename(clean_src))),
            os.path.normpath(clean_src)
        ]

        found_path = None
        for cp in candidate_paths:
            if os.path.isfile(cp):
                found_path = cp
                break

        if found_path:
            ext = os.path.splitext(found_path)[1].lower().replace('.', '')
            if ext == 'jpg':
                ext = 'jpeg'
            elif ext == 'svg':
                ext = 'svg+xml'
            try:
                with open(found_path, 'rb') as f:
                    encoded = base64.b64encode(f.read()).decode('utf-8')
                return img_tag.replace(src, f'data:image/{ext};base64,{encoded}')
            except Exception as e:
                msg = f"Предупреждение: не удалось прочитать картинку {found_path}: {e}"
                if warnings is not None:
                    warnings.append(msg)
                print(msg)
        else:
            msg = f"Предупреждение: файл картинки не найден: {clean_src}"
            if warnings is not None:
                warnings.append(msg)
            print(msg)
        return img_tag

    return re.sub(r'<img[^>]+src=["\']([^"\']+)["\']', replacer, html_content)
