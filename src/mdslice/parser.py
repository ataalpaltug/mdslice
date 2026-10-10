from __future__ import annotations

from typing import Any, Iterable, List, Optional

from .constants import (
    _FENCE_CLOSE_RE,
    _FENCE_OPEN_RE,
    _HEADER_RE,
    _ORDERED_LIST_RE,
    _SETEXT_H1_RE,
    _SETEXT_H2_RE,
    PATTERNS,
)
from .models import MarkdownDocument, ParsedSection, ParseWarning, SectionType, WarningType


def _flush(
    buffer: List[str],
    md: MarkdownDocument,
    sec_type: SectionType,
    header_depth: int = 0,
    meta: Optional[dict[str, Any]] = None,
) -> None:
    """
    Flushes the provided buffer content into a MarkdownDocument section and clears the buffer.

    This function processes the accumulated text content in the buffer and appends it as a
    section to the specified MarkdownDocument instance. It is primarily responsible for creating
    a section with the given type, content, header depth, and optional metadata. Once the section
    is added, the buffer is cleared to allow for subsequent content accumulation.

    :param buffer: A list of strings representing the accumulated content to process and add
        to the MarkdownDocument. If empty, no operation will be performed.
    :param md: The MarkdownDocument instance to which the new section will be added.
    :param sec_type: The SectionType defining the type of section to be created.
    :param header_depth: The depth of the section's header, often based on its hierarchical
        level. Default is 0.
    :param meta: An optional dictionary containing metadata associated with the section.

    :return: None
    """
    if not buffer:
        return
    content = "".join(buffer).rstrip("\n")
    md.add_section(
        ParsedSection(type=sec_type, content=content, depth=header_depth, meta=meta)
    )
    buffer.clear()


def parse_lines(lines: Iterable[str]) -> MarkdownDocument:
    """
    Parses an iterable of strings into a structured Markdown document.

    This function processes lines of text and constructs a `MarkdownDocument` object by
    interpreting various Markdown elements such as headers, code blocks, lists, tables,
    and paragraphs. It handles both fenced and indented code blocks, Setext-style headers,
    and other Markdown-specific features. The function ensures each recognized Markdown
    section is appropriately parsed and added to the hierarchical structure of the output.

    :param lines: An iterable of strings representing lines of a Markdown document.
        Each string should represent a single line, and newlines should already be stripped.
    :return: A `MarkdownDocument` instance containing the structured representation of
        the parsed Markdown input.
    :rtype: MarkdownDocument
    """
    md = MarkdownDocument()
    current_buffer: List[str] = []
    current_type: SectionType = SectionType.NONE
    current_header_depth = 0

    in_code_block = False
    fence_char: str = ""
    fence_len: int = 0
    code_lang: Optional[str] = None
    current_list_ordered: Optional[bool] = None

    in_frontmatter = False
    frontmatter_buffer: List[str] = []
    frontmatter_start_line = 0
    line_count = 0

    def flush_current():
        nonlocal md, current_type, current_header_depth, code_lang, current_list_ordered
        if current_type == SectionType.NONE:
            return

        if current_type == SectionType.CODE:
            meta: Optional[dict[str, Any]] = {"lang": code_lang} if code_lang else None
        elif current_type == SectionType.LIST:
            meta = {"ordered": current_list_ordered} if current_list_ordered is not None else None
        else:
            meta = None

        _flush(current_buffer, md, current_type, current_header_depth, meta=meta)
        current_type = SectionType.NONE
        current_header_depth = 0
        code_lang = None
        current_list_ordered = None

    for raw_line in lines:
        line = raw_line.rstrip("\n")
        stripped = line.strip()

        # YAML Frontmatter
        line_count += 1
        if line_count == 1 and stripped.startswith("---"):
            in_frontmatter = True
            frontmatter_start_line = line_count
            continue
        if in_frontmatter:
            if stripped == "---":
                in_frontmatter = False
                _flush(frontmatter_buffer, md, SectionType.INFO)
                continue
            else:
                frontmatter_buffer.append(raw_line)
                continue

        if in_code_block:
            current_buffer.append(raw_line)
            m_close = _FENCE_CLOSE_RE.match(stripped)
            if (
                m_close
                and fence_char
                and m_close.group(1)[0] == fence_char
                and len(m_close.group(1)) >= fence_len
            ):
                flush_current()
                in_code_block = False
                fence_char = ""
                fence_len = 0
            continue

        # Blank line flushes
        if stripped == "" or stripped == "&nbsp;":
            flush_current()
            continue

        m_open = _FENCE_OPEN_RE.match(stripped)
        if m_open:
            flush_current()
            fence = m_open.group(1)
            rest = (m_open.group(2) or "").strip()
            code_lang = rest.split()[0] if rest else None
            in_code_block = True
            current_type = SectionType.CODE
            fence_char = fence[0]
            fence_len = len(fence)
            current_buffer.append(raw_line)
            continue

        # Header
        m_header = _HEADER_RE.match(stripped)
        if m_header:
            flush_current()
            hashes, content = m_header.groups()
            md.add_section(
                ParsedSection(SectionType.HEADER, content.strip(), depth=len(hashes))
            )
            continue

        # Setext Header
        m1 = _SETEXT_H1_RE.match(stripped)
        m2 = _SETEXT_H2_RE.match(stripped)
        if (m1 or m2) and current_type == SectionType.PARAGRAPH:
            # Re-interpret previous paragraph as header
            content = "".join(current_buffer).strip()
            current_buffer.clear()
            current_type = SectionType.NONE
            depth = 1 if m1 else 2
            md.add_section(ParsedSection(SectionType.HEADER, content, depth=depth))
            continue

        # Pattern search for list, table, etc.
        matched = False
        for regex, sec_type in PATTERNS:
            if regex.match(stripped):
                if sec_type == SectionType.IMAGE:
                    flush_current()
                    md.add_section(ParsedSection(sec_type, stripped))
                else:
                    line_ordered = bool(_ORDERED_LIST_RE.match(stripped)) if sec_type == SectionType.LIST else None
                    if current_type not in (SectionType.NONE, sec_type) or (
                        sec_type == SectionType.LIST
                        and current_type == SectionType.LIST
                        and line_ordered != current_list_ordered
                    ):
                        flush_current()
                    if sec_type == SectionType.LIST and current_type != SectionType.LIST:
                        current_list_ordered = line_ordered
                    current_type = sec_type
                    current_buffer.append(raw_line)
                matched = True
                break

        # Flush last section
        if not matched:
            if current_type not in (SectionType.NONE, SectionType.PARAGRAPH):
                flush_current()
            current_type = SectionType.PARAGRAPH
            current_buffer.append(raw_line)

    if in_frontmatter:
        md.warnings.append(
            ParseWarning(
                type=WarningType.UNCLOSED_FRONTMATTER,
                message="Missing end of Frontmatter",
                line=frontmatter_start_line,
            )
        )
        current_type = SectionType.PARAGRAPH
        current_buffer.extend(frontmatter_buffer)

    if in_code_block:
        md.warnings.append(
            ParseWarning(
                type=WarningType.UNCLOSED_FENCE,
                message="Missing end of Code Block",
                line=None,
            )
        )

    flush_current()
    return md
