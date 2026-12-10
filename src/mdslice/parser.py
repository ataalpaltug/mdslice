from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Iterable, List, Optional, Sequence, Tuple

from . import constants as syntax
from .inline import parse_inline, reference_definitions
from .models import (
    CodeSection,
    ListItem,
    ListSection,
    MarkdownDocument,
    ParsedSection,
    ParseWarning,
    QuoteSection,
    SectionType,
    TableSection,
    WarningType,
)
from .source import SourceLine as _Line
from .source import span


def _raw(lines: Sequence[_Line]) -> str:
    return "\n".join(line.text for line in lines)


def _blank(text: str) -> bool:
    return not text.strip() or text.strip() == "&nbsp;"


def _cell_sources(line: _Line) -> List[_Line]:
    """Split a table line while retaining the original columns of decoded escaped pipes."""
    cells = []
    indices: List[int] = []

    def finish(end: int) -> None:
        while indices and line.text[indices[-1]].isspace():
            indices.pop()
        first = next((i for i, pos in enumerate(indices) if not line.text[pos].isspace()), len(indices))
        kept = indices[first:]
        value = "".join(line.text[pos] for pos in kept)
        columns = tuple(line.at(pos) for pos in kept) + (line.at(kept[-1] + 1 if kept else end),)
        cells.append(_Line(line.number, value, columns[0], columns))
        indices.clear()

    escaped = False
    for pos, char in enumerate(line.text):
        if char == "|" and escaped:
            indices[-1] = pos
        elif char == "|":
            finish(pos)
        else:
            indices.append(pos)
        escaped = char == "\\" and not escaped
    finish(len(line.text))
    if line.text.lstrip().startswith("|"):
        cells.pop(0)
    if cells and not cells[-1].text and line.text.rstrip().endswith("|"):
        cells.pop()
    return cells


def _table_header(lines: Sequence[_Line], i: int) -> bool:
    if i + 1 >= len(lines) or "|" not in lines[i].text or syntax.INDENTED.match(lines[i + 1].text):
        return False
    delimiters = [cell.text for cell in _cell_sources(lines[i + 1])]
    return bool(
        delimiters
        and all(syntax.CELL_DELIMITER.fullmatch(d) for d in delimiters)
        and len(delimiters) == len(_cell_sources(lines[i]))
    )


def _interrupt(text: str) -> bool:
    item = syntax.ITEM.match(text)
    return bool(
        _blank(text)
        or syntax.ATX.match(text)
        or syntax.FENCE.match(text)
        or syntax.BREAK.match(text)
        or syntax.QUOTE.match(text)
        or syntax.COMMENT.match(text)
        or syntax.HTML_BLOCK.match(text)
        or _DECLARATIONS.match(text)
        or (item and item[4] and (not item[2][0].isdigit() or int(item[2][:-1]) == 1))
    )


def _starts_block(text: str) -> bool:
    """A line that starts a block outside an open paragraph ends lazy container continuation."""
    return _interrupt(text) or bool(syntax.ITEM.match(text))


def _leaf(text: str) -> str:
    """Strip nested quote and list markers from a container line."""
    while True:
        nested = syntax.QUOTE.match(text)
        item = syntax.ITEM.match(text)
        if nested:
            text = nested[1]
        elif item:
            text = item[4] or ""
        else:
            return text


class _OpenBlock:
    """Follow a container's lines closely enough to know whether a paragraph is open for lazy lines.

    Only a paragraph accepts lazy continuation lines. Code fences, HTML blocks, tables, indented code
    and headings do not.
    """

    def __init__(self) -> None:
        self.paragraph = False
        self.table = False
        self.fence: Optional["re.Pattern[str]"] = None
        self.html_end: Optional["re.Pattern[str]"] = None
        self.previous = ""

    def feed(self, text: str) -> None:
        leaf = _leaf(text)
        previous, self.previous = self.previous, leaf
        if self.fence is not None:
            if self.fence.fullmatch(leaf):
                self.fence = None
            return
        if self.html_end is not None:
            if self.html_end.search(leaf):
                self.html_end = None
            return
        paragraph, self.paragraph = self.paragraph, False
        if _blank(leaf):
            self.table = False
            return
        fence = syntax.FENCE.match(leaf)
        if fence:
            self.fence = _fence_close(fence[1])
            self.table = False
            return
        if self.table and not _interrupt(leaf):
            return
        self.table = False
        html_end = _html_start(leaf, paragraph)
        if html_end is not None:
            if not html_end.search(leaf):
                self.html_end = html_end
            return
        if paragraph and syntax.SETEXT.match(leaf):
            return
        if paragraph and "|" in previous and _table_header([_Line(0, previous), _Line(0, leaf)], 0):
            self.table = True
            return
        if _interrupt(leaf) or (not paragraph and syntax.INDENTED.match(leaf)):
            return
        self.paragraph = True


def _fence_close(opening: str) -> "re.Pattern[str]":
    marker = syntax.FENCE_PARTS.fullmatch(opening)
    assert marker
    return re.compile(r" {0,3}" + re.escape(marker[1][0]) + "{" + str(len(marker[1])) + r",}[ \t]*")


def _html_start(text: str, paragraph: bool) -> Optional["re.Pattern[str]"]:
    """Return the end condition of an HTML block starting on this line, or None."""
    if syntax.COMMENT.match(text):
        return re.compile("-->")
    declaration = _DECLARATIONS.match(text)
    if declaration:
        return re.compile(re.escape({"<?": "?>", "<![CDATA[": "]]>"}.get(declaration[1], ">")))
    if syntax.HTML_BLOCK.match(text) or (not paragraph and syntax.COMPLETE_TAG.fullmatch(text)):
        raw_tag = re.match(r" {0,3}<(script|style|pre|textarea)(?=[\s>]|$)", text, re.I)
        return re.compile(r"</" + raw_tag[1] + r"\s*>", re.I) if raw_tag else re.compile(r"^\s*$")
    return None


def _section(kind: SectionType, lines: Sequence[_Line], **kwargs) -> ParsedSection:
    content = kwargs.pop("content", _raw(lines))
    return ParsedSection(kind, content, start_line=lines[0].number, end_line=lines[-1].number, **kwargs)


class _DetailsTags(HTMLParser):
    def __init__(self, depth: int):
        super().__init__()
        self.depth = depth
        self.touched = False

    def handle_starttag(self, tag, attrs):
        if tag == "details":
            self.depth += 1
            self.touched = True

    def handle_endtag(self, tag):
        # A closing tag without an open <details> element is ignored.
        if tag == "details" and self.depth:
            self.depth -= 1
            self.touched = True


_DECLARATIONS = re.compile(r"^ {0,3}(<\?|<!\[CDATA\[|<![A-Za-z])")


def _html_end(lines: Sequence[_Line], start: int, details: int) -> Tuple[int, int, bool]:
    """Return the end of an HTML block, the open ``<details>`` depth after it, and whether it has details tags.

    A block that closes the outermost ``<details>`` ends on that line, so Markdown that follows the closing tag
    without a blank line is still parsed.
    """
    text = lines[start].text.lstrip()
    declaration = _DECLARATIONS.match(text)
    if declaration:
        terminator = {"<?": "?>", "<![CDATA[": "]]>"}.get(declaration[1], ">")
        i = start + 1
        while terminator not in lines[i - 1].text and i < len(lines):
            i += 1
        return i, details, False
    raw_tag = re.match(r"<(script|style|pre|textarea)(?=[\s>]|$)", text, re.I)
    i = start + 1
    if raw_tag:
        close = re.compile(r"</" + raw_tag[1] + r"\s*>", re.I)
        while not close.search(lines[i - 1].text) and i < len(lines):
            i += 1
        return i, details, False
    tags = _DetailsTags(details)
    i = start
    while i < len(lines) and (i == start or not _blank(lines[i].text)):
        tags.feed(lines[i].text + "\n")
        i += 1
        if tags.touched and tags.depth == 0 and not tags.rawdata:
            break
    return i, tags.depth, tags.touched


MAX_NESTING = 100
"""Quotes and list items nested deeper than this keep their content as one paragraph."""


class _BlockParser:
    def __init__(self, doc: MarkdownDocument, drop_comments: bool, drop_details: bool):
        self.doc = doc
        self.drop_comments = drop_comments
        self.drop_details = drop_details
        self.hidden: set[int] = set()
        self.references: dict[str, str] = {}
        self.nesting = 0

    def _visible(self, lines: Sequence[_Line]) -> str:
        return "\n".join(line.text for line in lines if line.number not in self.hidden)

    def _quote(self, lines: Sequence[_Line], start: int) -> Tuple[QuoteSection, int]:
        body: List[_Line] = []
        i = start
        state = _OpenBlock()
        while i < len(lines):
            marker = syntax.QUOTE.match(lines[i].text)
            if marker:
                state.feed(marker[1])
            elif not state.paragraph or _starts_block(lines[i].text):
                break
            body.append(lines[i].slice(marker.start(1)) if marker else lines[i])
            i += 1
        alert = re.fullmatch(r"\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]", body[0].text.strip(), re.I)
        children = self.blocks(body[1:] if alert else body)
        return QuoteSection(
            SectionType.QUOTE,
            self._visible(lines[start:i]),
            start_line=lines[start].number,
            end_line=lines[i - 1].number,
            children=children,
            kind=alert[1].upper() if alert else None,
        ), i

    def _list(self, lines: Sequence[_Line], start: int) -> Tuple[ListSection, int]:
        first = syntax.ITEM.match(lines[start].text)
        assert first
        marker = first[2][-1]
        items: List[ListItem] = []
        i = start
        while i < len(lines):
            match = syntax.ITEM.match(lines[i].text)
            if not match or match[2][-1] != marker or syntax.BREAK.match(lines[i].text):
                break
            width = len((match[1] + match[2] + (match[3] or " ")).expandtabs(4))
            spaces = width - len(match[1]) - len(match[2])
            padding = spaces if match[4] and spaces <= 4 else 1
            indent = len(match[1]) + len(match[2]) + padding
            marker_line = lines[i]
            first_body = marker_line.expand_tabs()
            body = [first_body.slice(min(indent, len(first_body.text)))]
            state = _OpenBlock()
            state.feed(body[0].text)
            i += 1
            while i < len(lines):
                expanded = lines[i].expand_tabs()
                text = expanded.text
                if _blank(text):
                    if len(body) == 1 and not body[0].text:
                        while i < len(lines) and _blank(lines[i].text):
                            i += 1
                        break
                    body.append(lines[i].slice(len(lines[i].text)))
                    state.feed("")
                elif text.startswith(" " * indent):
                    body.append(expanded.slice(indent))
                    state.feed(body[-1].text)
                elif not state.paragraph or _starts_block(text):
                    break
                else:
                    body.append(lines[i])
                i += 1
            blocks = self.blocks(body)
            own_blocks = [block for block in blocks if not isinstance(block, ListSection)]
            text = "\n\n".join(block.content for block in own_blocks)
            item = ListItem(text, 0, marker in ".)", blocks)
            last = next((line for line in reversed(body) if not _blank(line.text)), marker_line)
            item.span = span([marker_line.slice(match.start(2)), last])
            items.append(item)
            for block in blocks:
                if isinstance(block, ListSection):
                    for child in block.items:
                        child.level += 1
                    items.extend(block.items)
        end = i
        while end > start + 1 and _blank(lines[end - 1].text):
            end -= 1
        return ListSection(
            SectionType.LIST,
            self._visible(lines[start:end]),
            meta={"ordered": marker in ".)"},
            start_line=lines[start].number,
            end_line=lines[end - 1].number,
            items=items,
            start=int(first[2][:-1]) if marker in ".)" else None,
        ), i

    def blocks(self, lines: Sequence[_Line]) -> List[ParsedSection]:
        if self.nesting >= MAX_NESTING:
            content = [i for i, line in enumerate(lines) if not _blank(line.text)]
            if not content:
                return []
            kept = lines[content[0] : content[-1] + 1]
            section = _section(SectionType.PARAGRAPH, kept)
            section._inline_sources = [list(kept)]
            section._references = self.references
            return [section]
        self.nesting += 1
        try:
            return self._blocks(lines)
        finally:
            self.nesting -= 1

    def _blocks(self, lines: Sequence[_Line]) -> List[ParsedSection]:
        sections: List[ParsedSection] = []
        # Sections inside an open <details> element wait here until it closes, so drop_details can omit them.
        pending: List[ParsedSection] = []
        details = 0
        details_start: Optional[int] = None

        def keep(section: ParsedSection) -> None:
            (pending if self.drop_details and details_start is not None else sections).append(section)

        i = 0
        while i < len(lines):
            start = i
            text = lines[i].text
            i += 1
            if _blank(text):
                continue
            if re.match(r"^ {0,3}\[", text):
                end = i
                while end < len(lines) and not _blank(lines[end].text):
                    end += 1
                for label, url, count in reference_definitions(_raw(lines[start:end])):
                    self.references.setdefault(label, url)
                    keep(_section(SectionType.PARAGRAPH, lines[start:start + count],
                                  meta={"reference_definition": True}))
                    start += count
                if start > i - 1:
                    i = start
                    continue
            heading = syntax.ATX.match(text)
            fence = syntax.FENCE.match(text)
            fragments = []
            if heading:
                content = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2]).strip()
                first = heading.start(2) + len(heading[2]) - len(heading[2].lstrip())
                fragments = [[lines[start].slice(first, first + len(content))]]
                section = _section(SectionType.HEADER, lines[start:i], depth=len(heading[1]), content=content)
            elif fence:
                parts = syntax.FENCE_PARTS.fullmatch(fence[1])
                assert parts
                marker, info = parts.groups()
                close = re.compile(r"^ {0,3}" + marker[0] + "{" + str(len(marker)) + r",}[ \t]*$")
                while i < len(lines) and not close.fullmatch(lines[i].text):
                    i += 1
                indent = len(text) - len(text.lstrip(" "))
                body = "\n".join(re.sub(r"^ {0," + str(indent) + "}", "", line.text) for line in lines[start + 1:i])
                if i < len(lines):
                    i += 1
                else:
                    self.doc.warnings.append(
                        ParseWarning(WarningType.UNCLOSED_FENCE, "Missing end of Code Block", lines[start].number)
                    )
                language = info.split()[0] if info.strip() else None
                section = CodeSection(
                    SectionType.CODE, _raw(lines[start:i]), meta={"lang": language} if language else {},
                    start_line=lines[start].number, end_line=lines[i - 1].number,
                    body=body, info=info.strip(), language=language,
                )
            elif syntax.INDENTED.match(text):
                while i < len(lines) and (_blank(lines[i].text) or syntax.INDENTED.match(lines[i].text)):
                    i += 1
                end = i
                while end > start + 1 and _blank(lines[end - 1].text):
                    end -= 1
                section = CodeSection(
                    SectionType.CODE, _raw(lines[start:end]), start_line=lines[start].number,
                    end_line=lines[end - 1].number,
                    body="\n".join(syntax.INDENTED.sub("", line.text, count=1) for line in lines[start:end]),
                )
            elif syntax.BREAK.match(text):
                section = _section(SectionType.THEMATIC_BREAK, lines[start:i])
            elif syntax.QUOTE.match(text):
                section, i = self._quote(lines, start)
            elif syntax.ITEM.match(text):
                section, i = self._list(lines, start)
            elif syntax.COMMENT.match(text):
                while "-->" not in lines[i - 1].text and i < len(lines):
                    i += 1
                section = _section(SectionType.COMMENT, lines[start:i])
            elif _DECLARATIONS.match(text) or syntax.HTML_BLOCK.match(text) or syntax.COMPLETE_TAG.fullmatch(text):
                opened = details
                i, details, touched = _html_end(lines, start, details)
                if touched and not opened:
                    details_start = start
                section = _section(SectionType.HTML, lines[start:i], meta={"tag": "details"} if touched else {})
            elif _table_header(lines, start):
                header_cells = _cell_sources(lines[start])
                headers = [cell.text for cell in header_cells]
                fragments = [[cell] for cell in header_cells]
                align = []
                for cell in _cell_sources(lines[i]):
                    delimiter = cell.text
                    left, right = delimiter.startswith(":"), delimiter.endswith(":")
                    align.append("center" if left and right else "left" if left else "right" if right else None)
                i += 1
                rows = []
                while i < len(lines) and not _starts_block(lines[i].text) and not syntax.INDENTED.match(lines[i].text):
                    cells = _cell_sources(lines[i])[:len(headers)]
                    fragments.extend([cell] for cell in cells)
                    rows.append([cell.text for cell in cells] + [""] * (len(headers) - len(cells)))
                    i += 1
                section = TableSection(
                    SectionType.TABLE,
                    _raw(lines[start:i]),
                    start_line=lines[start].number,
                    end_line=lines[i - 1].number,
                    headers=headers,
                    rows=rows,
                    align=align,
                )
            else:
                while (
                    i < len(lines)
                    and not syntax.SETEXT.match(lines[i].text)
                    and not _interrupt(lines[i].text)
                    and not _table_header(lines, i)
                ):
                    i += 1
                underline = syntax.SETEXT.match(lines[i].text) if i < len(lines) else None
                fragments = [list(lines[start:i])]
                if underline:
                    content = _raw(lines[start:i]).strip()
                    i += 1
                    section = _section(
                        SectionType.HEADER, lines[start:i], depth=1 if underline[1][0] == "=" else 2, content=content
                    )
                else:
                    kind = SectionType.PARAGRAPH
                    if i == start + 1 and text.lstrip().startswith("!["):
                        nodes = parse_inline(text.strip(), self.references)
                        if len(nodes) == 1 and nodes[0].kind == "image":
                            kind = SectionType.IMAGE
                    section = _section(kind, lines[start:i])
            section._inline_sources = fragments
            section._references = self.references
            if self.drop_comments and section.type == SectionType.COMMENT:
                self.hidden.update(line.number for line in lines[start:i])
            elif section.content or section.type == SectionType.HEADER:
                keep(section)
            if details_start is not None and not details:
                if self.drop_details:
                    self.hidden.update(line.number for line in lines[details_start:i])
                    pending.clear()
                details_start = None
        # An unclosed <details> element is not omitted.
        sections.extend(pending)
        return sections


def parse_lines(lines: Iterable[str], *, drop_comments: bool = False, drop_details: bool = False) -> MarkdownDocument:
    """Parse one logical line per item with optional line endings and inclusive source ranges."""
    originals = list(lines)
    for i in range(len(originals) - 1):
        if not originals[i].endswith(("\r", "\n")):
            originals[i] += "\n"
    source = [_Line(i, text.rstrip("\r\n")) for i, text in enumerate(originals, 1)]
    doc = MarkdownDocument()
    doc._source_lines = originals
    if source and source[0].text == "---":
        close = next((i for i in range(1, len(source)) if source[i].text.strip() == "---"), None)
        metadata = next((line.text for line in source[1:close] if line.text.strip()
                         and not line.text.lstrip().startswith("#")), "")
        has_mapping = re.match(r"^[ \t]*[^\s:#][^:]*:(?:\s|$)", metadata)
        if has_mapping and close is not None:
            doc.add_section(_section(SectionType.INFO, source[: close + 1], content=_raw(source[1:close])))
            source = source[close + 1 :]
        elif has_mapping and close is None:
            doc.warnings.append(ParseWarning(WarningType.UNCLOSED_FRONTMATTER, "Missing end of Frontmatter", 1))
            doc.add_section(_section(SectionType.PARAGRAPH, source[1:]))
            return doc
    doc.sections.extend(_BlockParser(doc, drop_comments, drop_details).blocks(source))
    return doc
