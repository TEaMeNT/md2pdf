import re


def fix_loose_lists(text):
    """
    Автоматически исправляет списки без предшествующей пустой строки
    как в обычном тексте, так и внутри цитат (blockquotes, начинающихся с '>').
    В Python-Markdown списки склеиваются с абзацем в сплошной текст,
    если перед ними нет разделительной пустой строки (или строки с '>' в цитатах).
    """
    lines = text.split('\n')
    new_lines = []
    in_code_block = False

    item_pattern = re.compile(r'^([ \t]*(?:>[ \t]*)*)[ \t]*([*+-]|\d+[.)])\s+(.*)$')
    empty_line_pattern = re.compile(r'^[ \t]*(?:>[ \t]*)*$')

    for i, line in enumerate(lines):
        if line.strip().startswith('```'):
            in_code_block = not in_code_block
            new_lines.append(line)
            continue

        if not in_code_block and i > 0:
            m = item_pattern.match(line)
            if m:
                bq_prefix = m.group(1)
                prev_line = lines[i - 1]
                prev_is_empty = empty_line_pattern.match(prev_line) is not None
                prev_is_item = item_pattern.match(prev_line) is not None

                # Проверяем, не является ли предыдущая строка продолжением элемента списка (с отступом)
                stripped_prev = prev_line
                clean_prefix = re.findall(r'>[ \t]*', bq_prefix)
                prefix_str = "".join(clean_prefix)
                if prefix_str and stripped_prev.startswith(prefix_str):
                    stripped_prev = stripped_prev[len(prefix_str):]
                prev_is_continuation = stripped_prev.startswith('  ') or stripped_prev.startswith('\t')

                if not prev_is_empty and not prev_is_item and not prev_is_continuation:
                    if clean_prefix:
                        inserted_line = prefix_str.rstrip()
                        new_lines.append(inserted_line)
                    else:
                        new_lines.append('')

        new_lines.append(line)

    return '\n'.join(new_lines)


def fix_nested_list_indent(text):
    """
    Приводит вложенные списки с отступом 2–3 пробела (стандарт Obsidian/CommonMark,
    например '   * ' под '1. ') к 4 пробелам, которых требует Python-Markdown.
    Не затрагивает блоки кода и уже корректные 4-пробельные отступы.
    """
    lines = text.split('\n')
    result = []
    in_code_block = False
    list_item_re = re.compile(r'^( *)([*+-]|\d+[.)])\s+')
    in_list = False

    for line in lines:
        if line.strip().startswith('```'):
            in_code_block = not in_code_block
            result.append(line)
            continue
        if in_code_block:
            result.append(line)
            continue

        m = list_item_re.match(line)
        if m:
            indent = len(m.group(1))
            if indent == 0:
                in_list = True
                result.append(line)
            elif in_list and 2 <= indent <= 3:
                result.append('    ' + line[indent:])
            else:
                result.append(line)
        else:
            if line.strip() == '':
                result.append(line)
            elif not line.startswith('  '):
                in_list = False
                result.append(line)
            else:
                result.append(line)

    return '\n'.join(result)
