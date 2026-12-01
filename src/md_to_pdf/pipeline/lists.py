from __future__ import annotations

import re

_FENCE_LINE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
_BQ_FENCE_LINE_RE = re.compile(r"^[ \t]*(?:>[ \t]*)*(`{3,}|~{3,})(.*)$")


def _update_fence_state(
    line: str,
    active_fence: tuple[str, int] | None,
    *,
    allow_blockquote: bool = False,
) -> tuple[bool, tuple[str, int] | None]:
    """
    Отслеживает вход/выход из fenced-блоков (``` и ~~~ с 3+ символами).
    Возвращает (is_fence_line, new_active_fence).
    """
    clean = line.rstrip("\r")
    pattern = _BQ_FENCE_LINE_RE if allow_blockquote else _FENCE_LINE_RE

    if active_fence is None:
        m = pattern.match(clean)
        if m:
            fence, info = m.group(1), m.group(2)
            fence_char = fence[0]
            if fence_char == "`" and "`" in info:
                return False, None
            return True, (fence_char, len(fence))
        return False, None

    fence_char, fence_len = active_fence
    if allow_blockquote:
        close_re = re.compile(
            rf"^[ \t]*(?:>[ \t]*)*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
        )
    else:
        close_re = re.compile(
            rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
        )

    if close_re.match(clean):
        return True, None
    return False, active_fence


def fix_loose_lists(text: str) -> str:
    """
    Автоматически исправляет списки без предшествующей пустой строки
    как в обычном тексте, так и внутри цитат (blockquotes, начинающихся с '>').
    В Python-Markdown списки склеиваются с абзацем в сплошной текст,
    если перед ними нет разделительной пустой строки (или строки с '>' в цитатах).
    Игнорирует fenced-блоки кода (``` и ~~~).
    """
    lines = text.split("\n")
    new_lines: list[str] = []
    active_fence: tuple[str, int] | None = None

    item_pattern = re.compile(r"^([ \t]*(?:>[ \t]*)*)[ \t]*([*+-]|\d+[.)])\s+(.*)$")
    empty_line_pattern = re.compile(r"^[ \t]*(?:>[ \t]*)*$")

    for i, line in enumerate(lines):
        is_fence, active_fence = _update_fence_state(
            line, active_fence, allow_blockquote=True
        )
        if is_fence or active_fence is not None:
            new_lines.append(line)
            continue

        if i > 0:
            m = item_pattern.match(line)
            if m:
                bq_prefix = m.group(1)
                prev_line = lines[i - 1]
                prev_is_empty = empty_line_pattern.match(prev_line) is not None
                prev_is_item = item_pattern.match(prev_line) is not None

                # Проверяем, не является ли предыдущая строка продолжением элемента списка (с отступом)
                stripped_prev = prev_line
                clean_prefix = re.findall(r">[ \t]*", bq_prefix)
                prefix_str = "".join(clean_prefix)
                if prefix_str and stripped_prev.startswith(prefix_str):
                    stripped_prev = stripped_prev[len(prefix_str) :]
                prev_is_continuation = stripped_prev.startswith("  ") or stripped_prev.startswith("\t")

                if not prev_is_empty and not prev_is_item and not prev_is_continuation:
                    if clean_prefix:
                        inserted_line = prefix_str.rstrip()
                        new_lines.append(inserted_line)
                    else:
                        new_lines.append("")

        new_lines.append(line)

    return "\n".join(new_lines)


def fix_nested_list_indent(text: str) -> str:
    """
    Нормализует вложенные списки (включая 2, 3, 4+ уровни вложенности Obsidian,
    например 2/4/6 или 3/5/7 пробелов -> 4/8/12 пробелов) под требования Python-Markdown
    с помощью стека отступов.
    Не затрагивает fenced-блоки кода (``` и ~~~) и уже корректные 4-пробельные отступы.
    """
    lines = text.split("\n")
    result: list[str] = []
    active_fence: tuple[str, int] | None = None
    list_item_re = re.compile(r"^([ \t]*)([*+-]|\d+[.)])\s+")
    indent_stack: list[int] = []
    last_delta = 0

    for line in lines:
        is_fence, active_fence = _update_fence_state(
            line, active_fence, allow_blockquote=False
        )
        if is_fence or active_fence is not None:
            result.append(line)
            continue

        m = list_item_re.match(line)
        if m:
            raw_indent = m.group(1)
            indent = len(raw_indent.expandtabs(4))
            if not indent_stack:
                if indent == 0:
                    indent_stack = [0]
                    last_delta = 0
                result.append(line)
                continue

            if indent == 0:
                indent_stack = [0]
                last_delta = 0
                result.append(line)
                continue

            while len(indent_stack) > 1 and indent < indent_stack[-1]:
                indent_stack.pop()

            if indent == indent_stack[-1]:
                level = len(indent_stack) - 1
            elif indent >= indent_stack[-1] + 2:
                indent_stack.append(indent)
                level = len(indent_stack) - 1
            else:
                # Разница в 1 пробел относится к тому же уровню вложенности
                if len(indent_stack) > 1:
                    indent_stack[-1] = indent
                level = len(indent_stack) - 1

            if level == 0:
                last_delta = 0
                result.append(line)
            else:
                target_indent = 4 * level
                last_delta = target_indent - indent
                result.append((" " * target_indent) + line[len(raw_indent) :])
        else:
            if line.strip() == "":
                result.append(line)
            elif not line.startswith("  ") and not line.startswith("\t"):
                indent_stack = []
                last_delta = 0
                result.append(line)
            else:
                if indent_stack and last_delta > 0 and (line.startswith(" ") or line.startswith("\t")):
                    if "\t" in line[: len(line) - len(line.lstrip(" \t"))]:
                        leading = line[: len(line) - len(line.lstrip(" \t"))]
                        expanded = leading.expandtabs(4)
                        result.append((" " * last_delta) + expanded + line[len(leading) :])
                    else:
                        result.append((" " * last_delta) + line)
                else:
                    result.append(line)

    return "\n".join(result)
