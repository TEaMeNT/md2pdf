from md_to_pdf.pipeline.lists import fix_loose_lists, fix_nested_list_indent


def test_fix_loose_lists_inserts_blank_line_before_list():
    src = "Вводный абзац:\n- первый пункт\n- второй пункт"
    expected = "Вводный абзац:\n\n- первый пункт\n- второй пункт"
    assert fix_loose_lists(src) == expected


def test_fix_loose_lists_inside_blockquote():
    src = "> Текст цитаты:\n> 1. Первый\n> 2. Второй"
    expected = "> Текст цитаты:\n>\n> 1. Первый\n> 2. Второй"
    assert fix_loose_lists(src) == expected


def test_fix_loose_lists_ignores_fenced_code_blocks():
    src = "```text\nЗаголовок:\n- не список\n```"
    assert fix_loose_lists(src) == src


def test_fix_loose_lists_preserves_indented_continuation():
    src = "- первый\n  продолжение строки\n- второй"
    assert fix_loose_lists(src) == src


def test_fix_nested_list_indent_normalizes_two_and_three_spaces():
    src = "1. Родитель\n  * вложенный 2 пробела\n   - вложенный 3 пробела\n    + уже 4 пробела"
    expected = "1. Родитель\n    * вложенный 2 пробела\n    - вложенный 3 пробела\n    + уже 4 пробела"
    assert fix_nested_list_indent(src) == expected


def test_fix_nested_list_indent_ignores_code_blocks():
    src = "1. Список\n```yaml\n  - a\n```\n  * пункт"
    expected = "1. Список\n```yaml\n  - a\n```\n    * пункт"
    assert fix_nested_list_indent(src) == expected
