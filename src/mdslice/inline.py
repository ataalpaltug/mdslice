"""Inline Markdown nodes and extraction using the Python standard library."""

from __future__ import annotations

import re
import string
import unicodedata
from dataclasses import dataclass, field
from enum import Enum
from html.entities import html5
from html.parser import HTMLParser
from typing import Dict, Iterator, List, Mapping, Optional, Tuple, Union
from urllib.parse import quote


class InlineKind(str, Enum):
    """Inline node kinds. Members compare equal to their string values."""

    TEXT = "text"
    CODE = "code"
    EMPHASIS = "emphasis"
    STRONG = "strong"
    STRIKETHROUGH = "strikethrough"
    LINK = "link"
    IMAGE = "image"
    HTML = "html"
    ANCHOR = "anchor"
    HARDBREAK = "hardbreak"

    def __str__(self) -> str:
        return self.value


@dataclass
class Inline:
    kind: InlineKind
    text: str = ""
    url: Optional[str] = None
    children: List[Inline] = field(default_factory=list)

    # Token offsets are parser bookkeeping, excluded from public dataclass serialization.
    _offsets = (0, 0)
    # Bracket links, unlike autolinks, cannot contain other bracket links.
    _bracket = False

    def __post_init__(self) -> None:
        self.kind = InlineKind(self.kind)

    def walk(self) -> Iterator[Inline]:
        yield self
        for child in self.children:
            yield from child.walk()


class _HTMLNodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.nodes: List[Inline] = []
        self.headings: List[Tuple[int, str, int, int, int]] = []
        self.heading_tag = ""
        self.heading_start = (0, 0)
        self.heading_parts: List[str] = []

    def handle_starttag(self, tag, attrs):
        if re.fullmatch(r"h[1-6]", tag):
            self.heading_tag = tag
            self.heading_start = self.getpos()
            self.heading_parts.clear()
        attributes = dict(attrs)
        if tag == "img" and attributes.get("src"):
            self.nodes.append(Inline(InlineKind.IMAGE, attributes.get("alt") or "", attributes["src"]))
        if tag == "a":
            identifier = attributes.get("id") or attributes.get("name")
            if identifier:
                self.nodes.append(Inline(InlineKind.ANCHOR, identifier))

    def handle_data(self, data):
        if self.heading_tag:
            self.heading_parts.append(data)

    def handle_endtag(self, tag):
        if self.heading_tag == tag:
            title = "".join(self.heading_parts).strip()
            self.headings.append((int(tag[1]), title, *self.heading_start, self.getpos()[0]))
            self.heading_tag = ""


def _html_fragment(source: str) -> _HTMLNodes:
    parser = _HTMLNodes()
    try:
        parser.feed(source)
        parser.close()
    except AssertionError:
        # HTMLParser rejects unknown marked declarations in otherwise ordinary text.
        pass
    return parser


def html_nodes(source: str) -> List[Inline]:
    return _html_fragment(source).nodes


def html_headings(source: str) -> List[Tuple[int, str, int, int, int]]:
    return _html_fragment(source).headings


_TITLE = r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\))"""
_DEFINITION = re.compile(
    r" {0,3}\[((?:\\.|[^\[\]\\]){1,999})\]:[ \t]*(?:\n[ \t]*)?"
    r"(?:<((?:\\.|[^<>\n\\])*)>|((?!<)[^ \t\n]+))"
    r"(?:[ \t\n]+(" + _TITLE + r"))?[ \t]*(?=\n|$)"
)
_RAW_INLINE = re.compile(r"<!--(?:>|->|.*?-->)|<\?.*?\?>|<!\[CDATA\[.*?\]\]>|<![A-Za-z][^>]*>", re.DOTALL)
_TAG = re.compile(r"""</?[A-Za-z][\w:-]*(?:\s+(?:[^<>"']|"[^"]*"|'[^']*')*)?\s*/?>""")
_ANGLE_EMAIL = re.compile(
    r"<([A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*)>"
)
_AUTOLINK = re.compile(r"<([a-zA-Z][a-zA-Z0-9+.-]{1,31}:[^\s<>]*)>")
_ESCAPED = re.compile(r"\\([" + re.escape(string.punctuation) + r"])")
_ENTITY = re.compile(r"&(?:#(?:[0-9]{1,7}|[xX][0-9a-fA-F]{1,6})|[A-Za-z][A-Za-z0-9]+);")


def _entity(match: re.Match) -> str:
    name = match[0][1:]
    if not name.startswith("#"):
        return html5.get(name, match[0])
    number = name[1:-1]
    value = int(number[1:], 16) if number[0] in "xX" else int(number)
    return chr(value) if 0 < value <= 0x10FFFF and not 0xD800 <= value <= 0xDFFF else "\ufffd"


_CODE_RUN = re.compile(r"`+")
_SPECIAL = re.compile(r"[\\`!\[<*_&~\n]")
_EMAIL = r"[A-Za-z0-9._+-]+@[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)+"
_BARE = re.compile(
    r"(?<![A-Za-z0-9_])(?:https?://|www\.)[^\s<>]+"
    r"|(?<![A-Za-z0-9._+-])(?:(?:mailto:|xmpp:))?" + _EMAIL,
    re.I,
)
_INLINE_START = re.compile(_BARE.pattern + "|" + _SPECIAL.pattern, re.I)


def _bare_link(text: str, match: re.Match) -> Optional[Tuple[Inline, int]]:
    value = match[0]
    lower = value.lower()
    if lower.startswith(("http://", "https://", "www.")):
        value = re.sub(r"&[a-zA-Z0-9]+;$", "", value).rstrip("?!.,:*_~")
        extra = max(0, value.count(")") - value.count("("))
        value = value[: len(value) - min(extra, len(value) - len(value.rstrip(")")))]
        host = re.split(r"[/#?:]", value.split("://", 1)[-1])[0]
        labels = host.split(".")
        if len(labels) < 2 or not all(re.fullmatch(r"[\w-]+", part) for part in labels):
            return None
        if any("_" in part for part in labels[-2:]):
            return None
        href = "http://" + value if lower.startswith("www.") else value
    else:
        if value.endswith(("-", "_")):
            return None
        if lower.startswith("xmpp:"):
            resource = re.match(r"/[A-Za-z0-9@.-]+", text[match.end() :])
            if resource:
                value += resource[0].rstrip(".")
        href = value if lower.startswith(("mailto:", "xmpp:")) else "mailto:" + value
    return Inline(InlineKind.LINK, value, _encode(href)), match.start() + len(value)


def _label(value: str) -> str:
    return " ".join(value.split()).casefold()


def _encode(value: str) -> str:
    """Percent-encode a destination like CommonMark's reference renderer, keeping valid escapes."""
    return quote(re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", value), safe=";/?:@&=+$,!*'()#%")


def _url(raw: str) -> str:
    value = re.sub(_ESCAPED.pattern + "|" + _ENTITY.pattern, lambda m: m[1] if m[1] is not None else _entity(m), raw)
    return _encode(value)


def reference_definitions(text: str) -> Iterator[Tuple[str, str, int]]:
    pos = 0
    while True:
        match = _DEFINITION.match(text, pos)
        if not match or not _label(match[1]):
            return
        raw = match[2] if match[2] is not None else match[3]
        if match[3] and _balanced("(" + raw + ")", 0, "(", ")") != len(raw) + 1:
            return
        yield _label(match[1]), _url(raw), match[0].count("\n") + 1
        pos = match.end() + 1
        if pos >= len(text):
            return


def _balanced(text: str, start: int, opening: str, closing: str) -> int:
    depth = 1
    i = start + 1
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _closers(text: str) -> Dict[int, int]:
    """Match every bracket in one pass, skipping escapes, code spans, raw HTML and autolinks."""
    result: Dict[int, int] = {}
    openers: List[int] = []
    i = 0
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == "`":
            run = _CODE_RUN.match(text, i)
            assert run
            close = next((m for m in _CODE_RUN.finditer(text, run.end()) if m[0] == run[0]), None)
            i = close.end() if close else run.end()
            continue
        if char == "<":
            tag = (
                _RAW_INLINE.match(text, i)
                or _TAG.match(text, i)
                or _AUTOLINK.match(text, i)
                or _ANGLE_EMAIL.match(text, i)
            )
            if tag:
                i = tag.end()
                continue
        if char == "[":
            openers.append(i)
        elif char == "]" and openers:
            result[openers.pop()] = i
        i += 1
    return result


def _spacing(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t\n":
        i += 1
    return i


def _inline_link(text: str, pos: int) -> Optional[Tuple[str, int]]:
    """Parse ``(destination "title")`` at ``pos`` without scanning past the destination and title."""
    i = _spacing(text, pos + 1)
    if text.startswith("<", i):
        j = i + 1
        while j < len(text) and text[j] not in "<>\n":
            j += 2 if text[j] == "\\" and j + 1 < len(text) and text[j + 1] in string.punctuation else 1
        if not text.startswith(">", j):
            return None
        raw, j = text[i + 1 : j], j + 1
    else:
        j, depth = i, 0
        while j < len(text):
            char = text[j]
            if char == "\\" and j + 1 < len(text) and text[j + 1] in string.punctuation:
                j += 2
                continue
            if char.isspace() or ord(char) < 0x20 or char == "\x7f":
                break
            if char == "(":
                depth += 1
                if depth > 32:
                    return None
            elif char == ")":
                if not depth:
                    break
                depth -= 1
            j += 1
        if depth or (j == i and not text.startswith(")", j)):
            return None
        raw = text[i:j]
    k = _spacing(text, j)
    if k > j and k < len(text) and text[k] in "\"'(":
        close = ")" if text[k] == "(" else text[k]
        m = k + 1
        while m < len(text) and text[m] != close:
            if text[k] == "(" and text[m] == "(":
                return None
            m += 2 if text[m] == "\\" else 1
        if m >= len(text):
            return None
        k = _spacing(text, m + 1)
    return (_url(raw), k + 1) if text.startswith(")", k) else None


_LABEL = re.compile(r"\[((?:\\.|[^\[\]\\]){0,999})\]", re.DOTALL)


def _target(text: str, begin: int, close: int, refs: Mapping[str, str]) -> Optional[Tuple[str, int]]:
    """Resolve the link target after the label ``text[begin:close + 1]``."""
    pos = close + 1
    if text.startswith("(", pos):
        inline = _inline_link(text, pos)
        if inline:
            return inline
    following = _LABEL.match(text, pos)
    if following and following[1]:
        # A full reference uses only its own label, without falling back to the shortcut form.
        url = refs.get(_label(following[1]))
        return (url, following.end()) if url is not None else None
    if not _LABEL.fullmatch(text, begin, close + 1):
        return None
    # A collapsed reference consumes "[]"; anything else after a shortcut reference stays text.
    url = refs.get(_label(text[begin + 1 : close]))
    return (url, following.end() if following else pos) if url is not None else None


def visible_text(nodes: List[Inline]) -> str:
    return "".join(node.text for node in nodes if node.kind not in ("anchor", "html"))


@dataclass
class _Delimiter:
    marker: str
    size: int
    open: bool
    close: bool


def _delimiter(text: str, start: int, end: int) -> _Delimiter:
    before = text[start - 1] if start else " "
    after = text[end] if end < len(text) else " "
    before_punct = before in string.punctuation or unicodedata.category(before)[0] in "PS"
    after_punct = after in string.punctuation or unicodedata.category(after)[0] in "PS"
    left = not after.isspace() and (not after_punct or before.isspace() or before_punct)
    right = not before.isspace() and (not before_punct or after.isspace() or after_punct)
    underscore = text[start] == "_"
    return _Delimiter(
        text[start],
        end - start,
        left and (not underscore or not right or before_punct),
        right and (not underscore or not left or after_punct),
    )


def _literal(token: Union[Inline, _Delimiter]) -> Inline:
    return token if isinstance(token, Inline) else Inline(InlineKind.TEXT, token.marker * token.size)


def _emphasis(tokens: List[Union[Inline, _Delimiter]]) -> List[Inline]:
    result: List[Union[Inline, _Delimiter]] = []
    for token in tokens:
        if isinstance(token, _Delimiter) and token.close:
            while token.size:
                for pos in range(len(result) - 1, -1, -1):
                    opener = result[pos]
                    if not isinstance(opener, _Delimiter) or not opener.open or opener.marker != token.marker:
                        continue
                    if token.marker == "~" and opener.size != token.size:
                        continue
                    if (
                        token.marker != "~"
                        and (opener.close or token.open)
                        and (opener.size + token.size) % 3 == 0
                        and opener.size % 3
                    ):
                        continue
                    break
                else:
                    break
                count = min(2, opener.size, token.size)
                children = [_literal(child) for child in result[pos + 1 :]]
                opener.size -= count
                token.size -= count
                del result[pos + int(bool(opener.size)) :]
                kind = (
                    InlineKind.STRIKETHROUGH if token.marker == "~"
                    else InlineKind.STRONG if count == 2 else InlineKind.EMPHASIS
                )
                result.append(Inline(kind, visible_text(children), children=children))
        if isinstance(token, Inline) or token.size:
            result.append(token)
    return [_literal(token) for token in result]


def parse_inline(text: str, refs: Mapping[str, str], depth: int = 0, *, bare_links: bool = True,
                 offset: int = 0) -> List[Inline]:
    if depth > 48:
        return [Inline(InlineKind.TEXT, text)]
    nodes: List[Union[Inline, _Delimiter]] = []
    plain: List[str] = []
    closers: Optional[Dict[int, int]] = None

    def flush() -> None:
        if plain:
            nodes.append(Inline(InlineKind.TEXT, "".join(plain)))
            plain.clear()

    i = 0
    while i < len(text):
        special = (_INLINE_START if bare_links else _SPECIAL).search(text, i)
        if not special:
            plain.append(text[i:])
            break
        if special.start() > i:
            plain.append(text[i : special.start()])
        i = special.start()
        char = text[i]
        end = i + 1
        node = None
        if special.end() > end:
            bare = _bare_link(text, special)
            if bare:
                flush()
                node, end = bare
                node._offsets = (offset + i, offset + end)
                i = end
                nodes.append(node)
            else:
                plain.append(char)
                i += 1
            continue
        if char == "&":
            entity = _ENTITY.match(text, i)
            if entity:
                plain.append(_entity(entity))
                i = entity.end()
                continue
        if char == "\\" and end < len(text) and text[end] in string.punctuation:
            plain.append(text[end])
            i += 2
            continue
        if char == "\n" or text.startswith("\\\n", i):
            escaped = char == "\\"
            if escaped:
                end += 1
            chunk = "".join(plain)
            hard = escaped or chunk.endswith("  ")
            plain[:] = [chunk.rstrip(" \t")] if chunk.rstrip(" \t") else []
            while end < len(text) and text[end] in " \t":
                end += 1
            if hard:
                node = Inline(InlineKind.HARDBREAK, "\n")
            else:
                plain.append("\n")
                i = end
                continue
        elif char == "`":
            run = _CODE_RUN.match(text, i)
            assert run
            end = run.end()
            close = next((m for m in _CODE_RUN.finditer(text, end) if len(m[0]) == len(run[0])), None)
            if close:
                content = text[end : close.start()].replace("\n", " ")
                if content.startswith(" ") and content.endswith(" ") and content.strip(" "):
                    content = content[1:-1]
                node = Inline(InlineKind.CODE, content)
                end = close.end()
        elif char == "[" or text.startswith("![", i):
            begin = i if char == "[" else i + 1
            if closers is None:
                closers = _closers(text)
            close = closers.get(begin, -1)
            if close >= 0:
                label = text[begin + 1 : close]
                target = _target(text, begin, close, refs)
                if target:
                    children = parse_inline(label, refs, depth + 1, bare_links=False, offset=offset + begin + 1)
                    nested_link = any(child.kind == "link" and child._bracket for n in children for child in n.walk())
                    if char == "[" and nested_link:
                        plain.append(char)
                        i += 1
                        continue
                    url, end = target
                    node = Inline(InlineKind.LINK if char == "[" else "image", visible_text(children), url, children)
                    node._bracket = char == "["
        elif char == "<":
            auto = _AUTOLINK.match(text, i)
            tag = _TAG.match(text, i)
            raw = _RAW_INLINE.match(text, i)
            email = _ANGLE_EMAIL.match(text, i)
            if email:
                node, end = Inline(InlineKind.LINK, email[1], _encode("mailto:" + email[1])), email.end()
            elif auto:
                node, end = Inline(InlineKind.LINK, auto[1], _encode(auto[1])), auto.end()
            elif raw:
                node, end = Inline(InlineKind.HTML, raw[0]), raw.end()
            elif tag:
                end = tag.end()
                found = html_nodes(tag[0])
                node = found[0] if found else Inline(InlineKind.HTML, tag[0])
        elif char in "*_~":
            while end < len(text) and text[end] == char:
                end += 1
            if char != "~" or end - i <= 2:
                node = _delimiter(text, i, end)
        if node is None:
            plain.append(text[i:end])
        else:
            flush()
            if isinstance(node, Inline) and node.kind in ("link", "image"):
                node._offsets = (offset + i, offset + end)
            nodes.append(node)
        i = end
    flush()
    return _emphasis(nodes)
