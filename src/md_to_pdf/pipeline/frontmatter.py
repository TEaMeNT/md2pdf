import re


def strip_yaml_frontmatter(md_text):
    """Удаляет YAML frontmatter (--- ... ---) в самом начале файла Obsidian."""
    m = re.match(r'\A(?:\ufeff)?---[ \t]*\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|\Z)', md_text)
    if not m:
        return md_text
    body = m.group(1)
    # Убеждаемся, что блок действительно похож на YAML (есть key: и нет заголовков #)
    if re.search(r'^[A-Za-zА-Яа-я0-9_-]+[ \t]*:', body, re.MULTILINE) and not re.search(r'^#[ \t]+', body, re.MULTILINE):
        return md_text[m.end():]
    return md_text
