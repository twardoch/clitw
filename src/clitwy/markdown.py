# this_file: src/clitwy/markdown.py
"""Format offline CLI listings as Markdown sections."""

import re
from collections.abc import Iterable
from html import escape
from urllib.parse import quote


def text(value: str) -> str:
    """Render metadata as literal inline text, including names from local group files."""
    line = escape(" ".join(value.split()), quote=False)
    return re.sub(r"([\\`*_{}\[\]#|~])", r"\\\1", line)


def section(title: str, body: str) -> str:
    return f"## {text(title)}\n\n{body}"


def link(label: str, url: str) -> str:
    """Link the catalogue's validated HTTP URLs, including paths with Markdown delimiters."""
    destination = quote(url, safe=":/?&=%#+@!$,;~[]")
    return f"[{text(label)}]({destination})"


def listing(sections: Iterable[str], empty: str) -> None:
    print("\n\n".join(sections) or empty)
