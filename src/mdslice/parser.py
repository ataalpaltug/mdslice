from __future__ import annotations

import re
from typing import Iterable, List, NamedTuple, Sequence, Tuple

from . import constants as syntax
from .models import (
    ListItem,
    ListSection,
    MarkdownDocument,
    ParsedSection,
    ParseWarning,
    SectionType,
    TableSection,
    WarningType,
)


class _Line(NamedTuple):
    number: int
    text: str


def _raw(lines: Sequence[_Line]) -> str:
    return "\n".join(line.text for line in lines)


def _blank(text: str) -> bool:
    return not text.strip() or text.strip() == "&nbsp;"


def _cells(text: str) -> List[str]:
    cells = []
    buf: List[str] = []
    escaped = False
    for char in text.strip():
        if char == "|" and escaped:
            buf[-1] = "|"
        elif char == "|":
            cells.append("".join(buf).strip())
            buf.clear()
        else:
            buf.append(char)
        escaped = char == "\\" and not escaped
    cells.append("".join(buf).strip())
    if text.lstrip().startswith("|"):
        cells.pop(0)
    if not cells[-1] and text.rstrip().endswith("|"):
        cells.pop()
    return cells


def _table_header(lines: Sequence[_Line], i: int) -> bool:
    if i + 1 >= len(lines) or "|" not in lines[i].text or syntax.INDENTED.match(lines[i + 1].text):
        return False
    delimiters = _cells(lines[i + 1].text)
    return bool(
        delimiters
        and all(syntax.CELL_DELIMITER.fullmatch(d) for d in delimiters)
        and len(delimiters) == len(_cells(lines[i].text))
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
        or (item and item[4] and (not item[2][0].isdigit() or int(item[2][:-1]) == 1))
    )


def _section(kind: SectionType, lines: Sequence[_Line], **kwargs) -> ParsedSection:
    content = kwargs.pop("content", _raw(lines))
    return ParsedSection(kind, content, start_line=lines[0].number, end_line=lines[-1].number, **kwargs)


def _list(lines: Sequence[_Line], start: int, doc: MarkdownDocument) -> Tuple[ListSection, int]:
    first = syntax.ITEM.match(lines[start].text)
    assert first
    marker = first[2][-1]
    items: List[ListItem] = []
    i = start
    while i < len(lines):
        match = syntax.ITEM.match(lines[i].text)
        if not match or match[2][-1] != marker or syntax.BREAK.match(lines[i].text):
            break
        spaces = len((match[3] or " ").expandtabs(4))
        padding = spaces if spaces <= 4 else 1
        indent = len(match[1]) + len(match[2]) + padding
        body = [_Line(lines[i].number, " " * (spaces - padding) + (match[4] or ""))]
        i += 1
        while i < len(lines):
            text = lines[i].text.expandtabs(4)
            if _blank(text):
                body.append(_Line(lines[i].number, ""))
            elif text.startswith(" " * indent):
                body.append(_Line(lines[i].number, text[indent:]))
            elif syntax.ITEM.match(text) or _interrupt(text) or _blank(body[-1].text):
                break
            else:
                body.append(lines[i])
            i += 1
        blocks = _blocks(body, doc)
        parts = [block.content for block in blocks if not isinstance(block, ListSection)]
        items.append(ListItem("\n\n".join(parts), 0, marker in ".)"))
        for block in blocks:
            if isinstance(block, ListSection):
                items.extend(ListItem(child.text, child.level + 1, child.ordered) for child in block.items)
    end = i
    while end > start + 1 and _blank(lines[end - 1].text):
        end -= 1
    return ListSection(
        SectionType.LIST,
        _raw(lines[start:end]),
        meta={"ordered": marker in ".)"},
        start_line=lines[start].number,
        end_line=lines[end - 1].number,
        items=items,
    ), i


def _blocks(lines: Sequence[_Line], doc: MarkdownDocument) -> List[ParsedSection]:
    sections: List[ParsedSection] = []
    i = 0
    while i < len(lines):
        start = i
        text = lines[i].text
        i += 1
        if _blank(text):
            continue
        heading = syntax.ATX.match(text)
        fence = syntax.FENCE.match(text)
        if heading:
            content = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2]).strip()
            section = _section(SectionType.HEADER, lines[start:i], depth=len(heading[1]), content=content)
        elif fence:
            parts = syntax.FENCE_PARTS.fullmatch(fence[1])
            assert parts
            marker, info = parts.groups()
            close = re.compile(r"^ {0,3}" + marker[0] + "{" + str(len(marker)) + r",}[ \t]*$")
            while i < len(lines) and not close.fullmatch(lines[i].text):
                i += 1
            if i < len(lines):
                i += 1
            else:
                doc.warnings.append(
                    ParseWarning(WarningType.UNCLOSED_FENCE, "Missing end of Code Block", lines[start].number)
                )
            section = _section(SectionType.CODE, lines[start:i], meta={"lang": info.split()[0]} if info.strip() else {})
        elif syntax.INDENTED.match(text):
            while i < len(lines) and (_blank(lines[i].text) or syntax.INDENTED.match(lines[i].text)):
                i += 1
            end = i
            while end > start + 1 and _blank(lines[end - 1].text):
                end -= 1
            section = _section(SectionType.CODE, lines[start:end])
        elif syntax.BREAK.match(text):
            section = _section(SectionType.THEMATIC_BREAK, lines[start:i])
        elif syntax.QUOTE.match(text):
            while i < len(lines) and (syntax.QUOTE.match(lines[i].text) or not _interrupt(lines[i].text)):
                i += 1
            section = _section(SectionType.QUOTE, lines[start:i])
        elif syntax.ITEM.match(text):
            section, i = _list(lines, start, doc)
        elif syntax.COMMENT.match(text):
            while "-->" not in lines[i - 1].text and i < len(lines):
                i += 1
            section = _section(SectionType.COMMENT, lines[start:i])
        elif syntax.HTML_BLOCK.match(text) or syntax.COMPLETE_TAG.fullmatch(text):
            while i < len(lines) and not _blank(lines[i].text):
                i += 1
            section = _section(SectionType.HTML, lines[start:i])
        elif _table_header(lines, start):
            headers = _cells(text)
            align = []
            for delimiter in _cells(lines[i].text):
                left, right = delimiter.startswith(":"), delimiter.endswith(":")
                align.append("center" if left and right else "left" if left else "right" if right else None)
            i += 1
            rows = []
            while i < len(lines) and not _interrupt(lines[i].text):
                cells = _cells(lines[i].text)
                rows.append((cells + [""] * len(headers))[: len(headers)])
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
            while i < len(lines) and not syntax.SETEXT.match(lines[i].text) and not _interrupt(lines[i].text):
                i += 1
            underline = syntax.SETEXT.match(lines[i].text) if i < len(lines) else None
            if underline:
                content = _raw(lines[start:i]).strip()
                i += 1
                section = _section(
                    SectionType.HEADER, lines[start:i], depth=1 if underline[1][0] == "=" else 2, content=content
                )
            else:
                kind = (
                    SectionType.IMAGE
                    if re.fullmatch(r"!\[[^\]]*\]\(.+\)", text.strip()) and i == start + 1
                    else SectionType.PARAGRAPH
                )
                section = _section(kind, lines[start:i])
        sections.append(section)
    return sections


def parse_lines(lines: Iterable[str]) -> MarkdownDocument:
    """Parse one logical line per item with optional line endings and inclusive source ranges."""
    source = [_Line(i, text.rstrip("\r\n")) for i, text in enumerate(lines, 1)]
    doc = MarkdownDocument()
    if source and source[0].text == "---":
        close = next((i for i in range(1, len(source)) if source[i].text.strip() == "---"), None)
        if close is not None:
            doc.add_section(_section(SectionType.INFO, source[: close + 1], content=_raw(source[1:close])))
            source = source[close + 1 :]
        elif len(source) > 1 and ":" in source[1].text:
            doc.warnings.append(ParseWarning(WarningType.UNCLOSED_FRONTMATTER, "Missing end of Frontmatter", 1))
            doc.add_section(_section(SectionType.PARAGRAPH, source[1:]))
            return doc
    doc.sections.extend(_blocks(source, doc))
    return doc
