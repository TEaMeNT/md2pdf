from md_to_pdf.pipeline.lists import fix_loose_lists, fix_nested_list_indent
from md_to_pdf.pipeline.render_html import protect_math_and_render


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


def test_fix_loose_lists_ignores_tilde_fenced_code_blocks():
    src = "~~~text\nЗаголовок:\n- не список\n~~~\n\n> ~~~text\n> Заголовок:\n> - не список\n> ~~~"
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


def test_fix_nested_list_indent_ignores_tilde_code_blocks():
    src = "1. Список\n~~~yaml\n  - a\n    - b\n~~~\n  * пункт"
    expected = "1. Список\n~~~yaml\n  - a\n    - b\n~~~\n    * пункт"
    assert fix_nested_list_indent(src) == expected


def test_fix_nested_list_indent_scales_deep_obsidian_levels():
    src = (
        "- Уровень 1\n"
        "  - Уровень 2\n"
        "    - Уровень 3\n"
        "      - Уровень 4\n"
        "    - Назад к 3\n"
        "  - Назад к 2\n"
        "- Назад к 1"
    )
    expected = (
        "- Уровень 1\n"
        "    - Уровень 2\n"
        "        - Уровень 3\n"
        "            - Уровень 4\n"
        "        - Назад к 3\n"
        "    - Назад к 2\n"
        "- Назад к 1"
    )
    assert fix_nested_list_indent(src) == expected

    html, _ = protect_math_and_render(src)
    assert html.count("<ul>") == 4


def test_fix_nested_list_indent_handles_three_space_ordered_and_preserves_four_space():
    ordered_src = (
        "1. Один\n"
        "   - Два\n"
        "     - Три\n"
        "       - Четыре"
    )
    ordered_expected = (
        "1. Один\n"
        "    - Два\n"
        "        - Три\n"
        "            - Четыре"
    )
    assert fix_nested_list_indent(ordered_src) == ordered_expected

    four_space = (
        "- L1\n"
        "    - L2\n"
        "        - L3\n"
        "            - L4"
    )
    assert fix_nested_list_indent(four_space) == four_space


def test_fix_nested_list_indent_handles_tabs_and_mixed_tabs_spaces():
    src = "- L1\n\t- L2\n\t  - L3\n\t    - L4"
    expected = "- L1\n    - L2\n        - L3\n            - L4"
    assert fix_nested_list_indent(src) == expected
