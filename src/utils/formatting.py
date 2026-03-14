"""Code formatting and syntax highlighting utilities."""

from __future__ import annotations

import re
import textwrap


def format_code(code: str, *, language: str = "python", indent: int = 0) -> str:
    """Clean up and optionally indent a code string."""
    code = textwrap.dedent(code).strip()
    if indent > 0:
        code = textwrap.indent(code, " " * indent)
    return code


def highlight_code(code: str, language: str = "python") -> str:
    """Wrap code in a Markdown fenced code block for terminal rendering."""
    return f"```{language}\n{code}\n```"


def extract_code_blocks(text: str) -> list[tuple[str, str]]:
    """Extract fenced code blocks from Markdown text.

    Returns a list of ``(language, code)`` tuples.
    """
    pattern = r"```(\w*)\n(.*?)```"
    matches = re.findall(pattern, text, re.DOTALL)
    return [(lang or "text", code.strip()) for lang, code in matches]


def truncate(text: str, max_length: int = 2000, suffix: str = "...") -> str:
    """Truncate *text* to *max_length* characters, appending *suffix* if cut."""
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix
