from __future__ import annotations

import re
from html import unescape

from bs4 import BeautifulSoup

WHITESPACE_RE = re.compile(r"\s+")


def normalize_spaces(value: str | None) -> str:
    if not value:
        return ""
    return WHITESPACE_RE.sub(" ", value).strip()


def html_to_text(html: str | None) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return normalize_spaces(unescape(soup.get_text(" ")))


def redact_receipt_text(value: str, max_chars: int = 240) -> str:
    text = normalize_spaces(value)
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars].rstrip()}..."
