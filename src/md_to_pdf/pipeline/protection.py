from __future__ import annotations

from dataclasses import dataclass, field
import html as html_lib
import re
import secrets
from typing import Any


_FENCE_OPEN_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$")
_INLINE_CODE_RE = re.compile(
    r"(?<!\\)(?P<prefix>(?:\\\\)*)(?<!`)(`+)(?!`)[^\r\n]+?(?<!`)\2(?!`)"
)
_DISPLAY_DOLLAR_MATH_RE = re.compile(
    r"(?<!\\)(?P<prefix>(?:\\\\)*)(?<!\$)\$\$(?P<content>(?:\\[\s\S]|(?!\$\$)[\s\S])+?)\$\$(?!\$)"
)
_DISPLAY_BRACKET_MATH_RE = re.compile(
    r"(?<!\\)(?P<prefix>(?:\\\\)*)\\\[(?P<content>(?:\\[\s\S]|(?!\\\])[\s\S])+?)\\\]"
)
_INLINE_PAREN_MATH_RE = re.compile(
    r"(?<!\\)(?P<prefix>(?:\\\\)*)\\\((?P<content>(?:\\[^\r\n]|(?!\\\))[^\r\n])+?)\\\)"
)
_INLINE_DOLLAR_MATH_RE = re.compile(
    r"(?<!\\)(?P<prefix>(?:\\\\)*)(?<!\$)\$(?!\$)(?!\s)"
    r"(?P<content>(?:\\[^\r\n]|[^$\\\r\n])+?)"
    r"(?<!\s)\$(?!\$)(?!\d)"
)


@dataclass
class ProtectedBlocks:
    """Хранилище замаскированных фрагментов (Mermaid, код, формулы LaTeX)."""

    mermaid_blocks: dict[str, str] = field(default_factory=dict)
    code_blocks: dict[str, str] = field(default_factory=dict)
    math_blocks: dict[str, str] = field(default_factory=dict)


class TokenVault:
    """
    Изолированное хранилище токенов маскировки с уникальным nonce-префиксом на запуск.
    Исключает коллизии с пользовательским текстом и проверяет отсутствие утечек токенов.
    """

    def __init__(self, nonce: str | None = None) -> None:
        self.nonce: str = secrets.token_hex(4).upper() if nonce is None else nonce
        self.mermaid_blocks: dict[str, str] = {}
        self.code_blocks: dict[str, str] = {}
        self.math_blocks: dict[str, str] = {}
        self.callout_blocks: dict[str, Any] = {}
        self._mermaid_counter = 0
        self._code_counter = 0
        self._math_counter = 0
        self._callout_counter = 0
        self._token_re = re.compile(
            rf"XQ{re.escape(self.nonce)}"
            r"(?:MERMAIDBLOCK|CODEBLOCK|MATHDISPLAY|MATHINLINE|CALLOUTBLOCK)\d+X"
        )

    def _make_token(self, kind: str, index: int) -> str:
        return f"XQ{self.nonce}{kind}{index}X"

    def register_mermaid(self, diagram_src: str) -> str:
        token = self._make_token("MERMAIDBLOCK", self._mermaid_counter)
        self._mermaid_counter += 1
        escaped = html_lib.escape(diagram_src.strip())
        self.mermaid_blocks[token] = f'<div class="mermaid">\n{escaped}\n</div>'
        return token

    def register_code(self, raw_code: str) -> str:
        token = self._make_token("CODEBLOCK", self._code_counter)
        self._code_counter += 1
        self.code_blocks[token] = raw_code
        return token

    def register_display_math(
        self,
        math_content: str,
        *,
        open_delim: str = "$$",
        close_delim: str = "$$",
    ) -> str:
        token = self._make_token("MATHDISPLAY", self._math_counter)
        self._math_counter += 1
        escaped = html_lib.escape(math_content.strip(), quote=False)
        self.math_blocks[token] = (
            f'<div class="math-display">{open_delim}{escaped}{close_delim}</div>'
        )
        return token

    def register_inline_math(
        self,
        math_content: str,
        *,
        open_delim: str = "$",
        close_delim: str = "$",
    ) -> str:
        token = self._make_token("MATHINLINE", self._math_counter)
        self._math_counter += 1
        escaped = html_lib.escape(math_content.strip(), quote=False)
        self.math_blocks[token] = (
            f'<span class="math-inline">{open_delim}{escaped}{close_delim}</span>'
        )
        return token

    def register_callout(self, payload: Any) -> str:
        token = self._make_token("CALLOUTBLOCK", self._callout_counter)
        self._callout_counter += 1
        self.callout_blocks[token] = payload
        return token

    def mask_fenced_blocks(self, md_text: str) -> str:
        """
        Маскирует fenced-блоки (3+ бэктиков, 3+ тильд) и ```mermaid за один проход.
        Блок ```mermaid внутри внешнего ограждения (например, ````markdown) остаётся кодом.
        """
        lines = md_text.split("\n")
        out_lines: list[str] = []
        i = 0
        n = len(lines)

        while i < n:
            line = lines[i]
            line_clean = line.rstrip("\r")
            m = _FENCE_OPEN_RE.match(line_clean)
            if not m:
                out_lines.append(line)
                i += 1
                continue

            indent, fence, info = m.group(1), m.group(2), m.group(3)
            fence_char = fence[0]
            fence_len = len(fence)

            # Для бэктик-ограждений info-строка не может содержать бэктики (это инлайн-код вида ```x```)
            if fence_char == "`" and "`" in info:
                out_lines.append(line)
                i += 1
                continue

            close_re = re.compile(
                rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            )
            close_idx: int | None = None
            for j in range(i + 1, n):
                if close_re.match(lines[j].rstrip("\r")):
                    close_idx = j
                    break

            if close_idx is None:
                out_lines.append(line)
                i += 1
                continue

            if info.strip().lower() == "mermaid":
                diagram_src = "\n".join(
                    l.rstrip("\r") for l in lines[i + 1 : close_idx]
                )
                token = self.register_mermaid(diagram_src)
                if out_lines and out_lines[-1].strip() != "":
                    out_lines.append("")
                out_lines.append(f"{indent}{token}")
                out_lines.append("")
            else:
                if indent:
                    dedented_lines = [
                        l[len(indent) :] if l.startswith(indent) else l
                        for l in lines[i : close_idx + 1]
                    ]
                    raw_block = "\n".join(dedented_lines)
                    token = self.register_code(raw_block)
                    out_lines.append(f"{indent}{token}")
                else:
                    raw_block = "\n".join(lines[i : close_idx + 1])
                    token = self.register_code(raw_block)
                    out_lines.append(token)

            i = close_idx + 1

        return "\n".join(out_lines)

    @staticmethod
    def _strip_blockquote_prefix_in_math(
        source_text: str, match_start: int, content: str
    ) -> str:
        """
        Если многострочная формула ($$...$$ или \\[...\\]) начинается внутри обычной цитаты (> ),
        снимает ведущие префиксы цитирования '>' со строк тела формулы.
        """
        if "\n" not in content:
            return content
        line_start = source_text.rfind("\n", 0, match_start) + 1
        line_prefix = source_text[line_start:match_start]
        if not re.match(r"^[ \t]*(?:>[ \t]*)+$", line_prefix):
            return content
        quote_depth = line_prefix.count(">")
        strip_re = re.compile(rf"^[ \t]*(?:>[ \t]?){{1,{quote_depth}}}")
        parts = content.split("\n")
        cleaned = [parts[0]]
        for part in parts[1:]:
            cleaned.append(strip_re.sub("", part, count=1))
        return "\n".join(cleaned)

    def mask_text(self, md_text: str) -> str:
        """
        Маскирует блоки ```mermaid, fenced/inline код и формулы LaTeX
        ($$...$$, \\[...\\], \\(...\\), $...$) в строгом порядке.
        """
        text_masked = self.mask_fenced_blocks(md_text)

        def inline_code_mask(match: re.Match[str]) -> str:
            prefix = match.group("prefix")
            raw_span = match.group(0)[len(prefix) :]
            return prefix + self.register_code(raw_span)

        text_masked = _INLINE_CODE_RE.sub(inline_code_mask, text_masked)

        def display_dollar_mask(match: re.Match[str]) -> str:
            content = self._strip_blockquote_prefix_in_math(
                text_masked,
                match.start() + len(match.group("prefix")),
                match.group("content"),
            )
            if not content.strip():
                return match.group(0)
            return match.group("prefix") + self.register_display_math(
                content, open_delim="$$", close_delim="$$"
            )

        text_masked = _DISPLAY_DOLLAR_MATH_RE.sub(display_dollar_mask, text_masked)

        def display_bracket_mask(match: re.Match[str]) -> str:
            content = self._strip_blockquote_prefix_in_math(
                text_masked,
                match.start() + len(match.group("prefix")),
                match.group("content"),
            )
            if not content.strip():
                return match.group(0)
            return match.group("prefix") + self.register_display_math(
                content, open_delim=r"\[", close_delim=r"\]"
            )

        text_masked = _DISPLAY_BRACKET_MATH_RE.sub(display_bracket_mask, text_masked)

        def inline_paren_mask(match: re.Match[str]) -> str:
            content = match.group("content")
            if not content.strip():
                return match.group(0)
            return match.group("prefix") + self.register_inline_math(
                content, open_delim=r"\(", close_delim=r"\)"
            )

        text_masked = _INLINE_PAREN_MATH_RE.sub(inline_paren_mask, text_masked)

        def inline_dollar_mask(match: re.Match[str]) -> str:
            content = match.group("content")
            if not content.strip():
                return match.group(0)
            return match.group("prefix") + self.register_inline_math(
                content, open_delim="$", close_delim="$"
            )

        text_masked = _INLINE_DOLLAR_MATH_RE.sub(inline_dollar_mask, text_masked)

        return text_masked

    def restore_code(self, text: str) -> str:
        """Восстанавливает замаскированные блоки кода обратно в Markdown."""
        return restore_code_blocks(text, self.code_blocks)

    def restore_html(self, html: str, token_map: dict[str, str]) -> str:
        """Подставляет HTML-фрагменты вместо токенов."""
        return restore_html_tokens(html, token_map)

    def find_leaked_tokens(self, text: str) -> list[str]:
        """Возвращает список нераскрытых токенов этого экземпляра TokenVault в тексте."""
        return self._token_re.findall(text)

    def assert_no_leaked_tokens(self, text: str) -> None:
        """Выбрасывает RuntimeError, если в тексте остались нераскрытые токены."""
        leaked = self.find_leaked_tokens(text)
        if leaked:
            raise RuntimeError(
                f"Обнаружены нераскрытые токены маскировки в итоговом HTML: {leaked}"
            )

    def to_protected_blocks(self) -> ProtectedBlocks:
        return ProtectedBlocks(
            mermaid_blocks=self.mermaid_blocks,
            code_blocks=self.code_blocks,
            math_blocks=self.math_blocks,
        )


def mask_protected_blocks(
    md_text: str,
    *,
    vault: TokenVault | None = None,
) -> tuple[str, ProtectedBlocks]:
    """
    Маскирует блоки ```mermaid, fenced/inline код и формулы LaTeX ($$...$$, \\[...\\], \\(...\\), $...$),
    защищая их от парсера Markdown и Obsidian-преобразований.
    """
    active_vault = vault if vault is not None else TokenVault()
    text_masked = active_vault.mask_text(md_text)
    return text_masked, active_vault.to_protected_blocks()


def restore_code_blocks(text: str, code_blocks: dict[str, str]) -> str:
    """Восстанавливает замаскированные блоки кода обратно в Markdown (с сохранением отступа)."""
    for tok, orig in code_blocks.items():
        if tok not in text:
            continue
        if "\n" in orig:
            indented_re = re.compile(rf"^([ \t]+){re.escape(tok)}$", flags=re.MULTILINE)

            def _reindent(m: re.Match[str], block: str = orig) -> str:
                pad = m.group(1)
                return "\n".join(
                    (pad + line) if line else line for line in block.split("\n")
                )

            text = indented_re.sub(_reindent, text)
        if tok in text:
            text = text.replace(tok, orig)
    return text


def restore_html_tokens(html: str, token_map: dict[str, str]) -> str:
    """Подставляет HTML-фрагменты вместо токенов (снимая обёртку <p> при наличии)."""
    for token, fragment in token_map.items():
        html = html.replace(f"<p>{token}</p>", fragment)
        html = html.replace(token, fragment)
    return html
