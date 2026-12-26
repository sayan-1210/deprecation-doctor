"""Standard-library HTML to structured Markdown converter for official docs."""

from __future__ import annotations

import re
from html.parser import HTMLParser

_SKIP_TAGS: frozenset[str] = frozenset({"script", "style", "nav", "footer", "header", "noscript"})
_HEADING_TAGS: dict[str, str] = {
    "h1": "# ",
    "h2": "## ",
    "h3": "### ",
    "h4": "#### ",
}


class _DocHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_pre = False
        self._in_code = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t in _HEADING_TAGS:
            self._parts.append(f"\n\n{_HEADING_TAGS[t]}")
        elif t == "pre":
            self._in_pre = True
            self._parts.append("\n\n```python\n")
        elif t == "code" and not self._in_pre:
            self._in_code = True
            self._parts.append("`")
        elif t in {"p", "div", "section", "article", "tr"}:
            self._parts.append("\n\n")
        elif t == "li":
            self._parts.append("\n- ")
        elif t == "br":
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        if t in _HEADING_TAGS:
            self._parts.append("\n")
        elif t == "pre" and self._in_pre:
            self._in_pre = False
            self._parts.append("\n```\n\n")
        elif t == "code" and self._in_code:
            self._in_code = False
            self._parts.append("`")
        elif t in {"td", "th"}:
            self._parts.append(" | ")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_pre:
            self._parts.append(data)
        else:
            collapsed = re.sub(r"\s+", " ", data)
            self._parts.append(collapsed)

    def get_markdown(self) -> str:
        raw = "".join(self._parts)
        raw = raw.replace("¶", "")
        raw = re.sub(r"[ \t]+\n", "\n", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        return raw.strip()


def html_to_markdown(html: str) -> str:
    """Convert official documentation HTML into clean Markdown preserving headings and code."""
    parser = _DocHTMLParser()
    parser.feed(html)
    parser.close()
    return parser.get_markdown()
