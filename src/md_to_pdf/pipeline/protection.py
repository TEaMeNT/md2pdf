from dataclasses import dataclass, field
import html as html_lib
import re


@dataclass
class ProtectedBlocks:
    """Хранилище замаскированных фрагментов (Mermaid, код, формулы LaTeX)."""

    mermaid_blocks: dict[str, str] = field(default_factory=dict)
    code_blocks: dict[str, str] = field(default_factory=dict)
    math_blocks: dict[str, str] = field(default_factory=dict)


def mask_protected_blocks(md_text: str) -> tuple[str, ProtectedBlocks]:
    """
    Маскирует блоки ```mermaid, fenced/inline код и формулы LaTeX ($$...$$, $...$),
    защищая их от парсера Markdown и Obsidian-преобразований.
    Порядок маскировки и формат токенов XQ...X строго сохраняют исходное поведение.
    """
    blocks = ProtectedBlocks()
    counter = 0
    code_counter = 0
    mermaid_counter = 0

    def mermaid_mask(match):
        nonlocal mermaid_counter
        token = f"XQMERMAIDBLOCK{mermaid_counter}X"
        diagram_src = html_lib.escape(match.group(1).strip())
        blocks.mermaid_blocks[token] = f'<div class="mermaid">\n{diagram_src}\n</div>'
        mermaid_counter += 1
        return f"\n{token}\n"

    # Сначала вырезаем блоки ```mermaid (чтобы не ушли в Pygments как исходный код)
    text_masked = re.sub(r'```mermaid[ \t]*\r?\n([\s\S]*?)```', mermaid_mask, md_text)

    def code_mask(match):
        nonlocal code_counter
        token = f"XQCODEBLOCK{code_counter}X"
        blocks.code_blocks[token] = match.group(0)
        code_counter += 1
        return token

    text_masked = re.sub(r'```[\s\S]*?```', code_mask, text_masked)
    text_masked = re.sub(r'`[^`\n]+`', code_mask, text_masked)

    def display_math_mask(match):
        nonlocal counter
        token = f"XQMATHDISPLAY{counter}X"
        math_content = match.group(1).strip()
        blocks.math_blocks[token] = f'<div class="math-display">$${math_content}$$</div>'
        counter += 1
        return token

    text_masked = re.sub(r'\$\$([\s\S]*?)\$\$', display_math_mask, text_masked)

    def inline_math_mask(match):
        nonlocal counter
        token = f"XQMATHINLINE{counter}X"
        math_content = match.group(1).strip()
        blocks.math_blocks[token] = f'<span class="math-inline">${math_content}$</span>'
        counter += 1
        return token

    text_masked = re.sub(r'(?<!\$)\$(?!\$)(.+?)(?<!\$)\$(?!\$)', inline_math_mask, text_masked)

    return text_masked, blocks


def restore_code_blocks(text: str, code_blocks: dict[str, str]) -> str:
    """Восстанавливает замаскированные блоки кода обратно в Markdown."""
    for tok, orig in code_blocks.items():
        if tok in text:
            text = text.replace(tok, orig)
    return text


def restore_html_tokens(html: str, token_map: dict[str, str]) -> str:
    """Подставляет HTML-фрагменты вместо токенов (снимая обёртку <p> при наличии)."""
    for token, fragment in token_map.items():
        html = html.replace(f"<p>{token}</p>", fragment)
        html = html.replace(token, fragment)
    return html
