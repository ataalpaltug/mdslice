from __future__ import annotations

import json
import re
import unicodedata
from bisect import bisect_right
from dataclasses import asdict, dataclass, field
from enum import IntEnum, auto
from pathlib import Path
from typing import Any, Callable, Iterator, List, Optional, Union

from .inline import Inline, InlineKind, html_headings, html_nodes, parse_inline, visible_text
from .resolver import ResolvedLink, resolve_local_links
from .source import InlineSource, SourceLine, SourceSpan

_TASK_ITEM_RE = re.compile(r"^[-*+]\s+\[([ xX])\]\s+(.*)", re.MULTILINE)


class SectionType(IntEnum):
    """
    Represents different types of sections used within a document or content structure.

    This enumeration provides constants to identify and differentiate sections.
    """

    NONE = auto()
    HEADER = auto()
    INFO = auto()
    PARAGRAPH = auto()
    LIST = auto()
    CODE = auto()
    TABLE = auto()
    IMAGE = auto()
    QUOTE = auto()
    THEMATIC_BREAK = auto()
    HTML = auto()
    COMMENT = auto()

class WarningType(IntEnum):
    UNCLOSED_FRONTMATTER = auto()
    UNCLOSED_FENCE = auto()

@dataclass
class ParseWarning:
    type: WarningType
    message: str
    line: Optional[int] = None


@dataclass
class ParsedSection:
    """
    Represents a parsed section of a document.

    This class is used to model a section of a document that has been parsed.
    It holds details about the section's type, content, depth in the document
    hierarchy, and any associated metadata. This is useful for organizing and
    processing structured documents.

    :ivar type: The type of the section, typically indicating
        its role (e.g., HEADER, PARAGRAPH, etc.).
    :type type: SectionType
    :ivar content: The textual content of the section.
    :type content: str
    :ivar depth: The hierarchical depth of the section within the
        document, defaulting to 0 if not specified.
    :type depth: int
    :ivar meta: Additional metadata associated with the section,
        such as attributes or properties. Defaults to an empty dict
        if no metadata is provided.
    :type meta: dict[str, Any]
    """

    type: SectionType
    content: str
    depth: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    start_line: Optional[int] = None
    end_line: Optional[int] = None

    _inline_sources: List[List[SourceLine]] = field(default_factory=list, init=False, repr=False, compare=False)
    _heading_offset: int = field(default=0, init=False, repr=False, compare=False)
    _references: dict[str, str] = field(default_factory=dict, init=False, repr=False, compare=False)

    @property
    def inlines(self) -> List[Inline]:
        if self.type == SectionType.HTML:
            return html_nodes(self.content)
        if self.type in (SectionType.CODE, SectionType.COMMENT, SectionType.INFO, SectionType.THEMATIC_BREAK):
            return []
        if self.meta.get("reference_definition"):
            return []
        return parse_inline(self.content.strip(" \t"), self._references)

    def _link_spans(self, kinds: tuple[str, ...] = ("link",)) -> Iterator[tuple[Inline, SourceSpan]]:
        for fragment in self._inline_sources:
            source = InlineSource(fragment)
            text = source.text.strip(" \t")
            offset = len(source.text) - len(source.text.lstrip(" \t"))
            for inline in parse_inline(text, self._references, offset=offset):
                for node in inline.walk():
                    if node.kind in kinds:
                        yield node, source.span(*node._offsets)

    def __post_init__(self) -> None:
        # Callers may still pass meta=None explicitly; normalise to a dict so
        # `section.meta.get(...)` is always safe.
        if self.meta is None:
            self.meta = {}

    def is_header(self) -> bool:
        return self.type == SectionType.HEADER

    def __str__(self) -> str:
        return f"<{self.type.name}: {self.content!r}>"


    def to_dict(self) -> dict[str, Any]:
        inlines = self.inlines
        return {
            **({"inlines": [asdict(node) for node in inlines]} if inlines else {}),
            "type": self.type.name,
            "content": self.content,
            "header_depth": self.depth,
            **({"start_line": self.start_line} if self.start_line is not None else {}),
            **({"end_line": self.end_line} if self.end_line is not None else {}),
            **({"meta": self.meta} if self.meta else {}),
        }


@dataclass
class CodeSection(ParsedSection):
    body: str = ""
    info: str = ""
    language: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return dict(super().to_dict(), body=self.body, info=self.info, language=self.language)


@dataclass
class TableSection(ParsedSection):
    headers: List[str] = field(default_factory=list)
    rows: List[List[str]] = field(default_factory=list)
    align: List[Optional[str]] = field(default_factory=list)

    @property
    def inlines(self) -> List[Inline]:
        return [
            node for row in [self.headers, *self.rows]
            for cell in row for node in parse_inline(cell, self._references)
        ]

    def to_dict(self) -> dict[str, Any]:
        return dict(super().to_dict(), headers=self.headers, rows=self.rows, align=self.align)


@dataclass
class QuoteSection(ParsedSection):
    children: List[ParsedSection] = field(default_factory=list)
    kind: Optional[str] = None

    @property
    def inlines(self) -> List[Inline]:
        return [node for child in self.children for node in child.inlines]

    def to_dict(self) -> dict[str, Any]:
        return dict(super().to_dict(), kind=self.kind, children=[child.to_dict() for child in self.children])


@dataclass
class ListItem:
    text: str
    level: int
    ordered: bool
    span: Optional[SourceSpan] = field(default=None, init=False, compare=False)
    _blocks: List[ParsedSection] = field(default_factory=list, repr=False, compare=False)

    @property
    def blocks(self) -> List[ParsedSection]:
        return self._blocks

    def task(self) -> Optional[dict[str, Any]]:
        if self.blocks and self.blocks[0].type != SectionType.PARAGRAPH:
            return None
        match = re.match(r"^\[([ xX])\](?:\s+|$)(.*)", self.text, re.DOTALL)
        return {"checked": match[1].lower() == "x", "text": match[2].strip()} if match else None


@dataclass
class ListSection(ParsedSection):
    items: List[ListItem] = field(default_factory=list)
    start: Optional[int] = None
    """The number of the first item of an ordered list; None for bullet lists."""

    @property
    def direct_items(self) -> List[ListItem]:
        return [item for item in self.items if item.level == self.items[0].level]

    @property
    def inlines(self) -> List[Inline]:
        nodes = []
        for item in self.direct_items:
            if item._blocks:
                nodes.extend(node for block in item._blocks for node in block.inlines)
            else:
                nodes.extend(parse_inline(item.text, self._references))
        return nodes

    def to_dict(self) -> dict[str, Any]:
        items = [dict(text=i.text, ordered=i.ordered, level=i.level) for i in self.items]
        return dict(super().to_dict(), items=items, **({"start": self.start} if self.start is not None else {}))


@dataclass
class WalkEntry:
    node: Union[ParsedSection, ListItem]
    parent: Optional[Union[ParsedSection, ListItem]]

    def descendants(self) -> Iterator[WalkEntry]:
        children: Union[List[ListItem], List[ParsedSection]]
        if isinstance(self.node, ListSection):
            children = self.node.direct_items
        elif isinstance(self.node, ListItem):
            children = self.node.blocks
        elif isinstance(self.node, QuoteSection):
            children = self.node.children
        else:
            return
        for child in children:
            entry = WalkEntry(child, self.node)
            yield entry
            yield from entry.descendants()


@dataclass(frozen=True)
class LocatedLink:
    """A link or image with its source span; ``kind`` is ``"link"`` or ``"image"``."""

    text: str
    url: str
    span: SourceSpan
    heading: Optional[str]
    kind: InlineKind = InlineKind.LINK


@dataclass(frozen=True)
class LocatedItem:
    item: ListItem
    span: SourceSpan
    heading: Optional[str]


@dataclass(frozen=True)
class LocatedTask:
    text: str
    checked: bool
    span: SourceSpan
    heading: Optional[str]


class MarkdownDocument:
    """
    Represents a markdown document composed of parsed sections and an optional file path.

    This class provides functionality to manage the structure of a markdown document,
    including adding sections, associating a file path, and converting the document
    into a dictionary format. It also supports filtering and searching operations
    on the document's headers or sections.

    :ivar sections: A list of parsed sections that compose the markdown document.
    :type sections: List[ParsedSection]
    :ivar path: An optional file path associated with the markdown document.
    :type path: Optional[Path]
    """

    def __init__(
        self,
        sections: Optional[List[ParsedSection]] = None,
        f_path: Optional[Path] = None,
    ) -> None:
        self.path = f_path
        if sections is None:
            self.sections: List[ParsedSection] = []
        else:
            self.sections = sections
        self.warnings = []
        self._source_lines: Optional[List[str]] = None

    def add_section(self, section: ParsedSection) -> None:
        if not isinstance(section, ParsedSection):
            raise TypeError(
                f"Expected ParsedSection, got {type(section).__name__}"
            )
        self.sections.append(section)

    def add_path(self, f_path: Path) -> None:
        self.path = f_path

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path) if self.path is not None else None,
            "sections": [section.to_dict() for section in self.sections],
            "warnings": [
                {
                    "type": warn.type.name,
                    "message": warn.message,
                    **({"line": warn.line} if warn.line is not None else {}),
                }
                for warn in self.warnings
            ]
        }

    def to_json(self, indent: int = 2):
        return json.dumps(self.to_dict(), ensure_ascii=True, indent=indent)

    def headers(
        self, min_depth: Optional[int] = None, max_depth: Optional[int] = None
    ) -> List[ParsedSection]:
        result = [s for s in self.sections if s.type == SectionType.HEADER]
        if min_depth is not None:
            result = [s for s in result if s.depth >= min_depth]
        if max_depth is not None:
            result = [s for s in result if s.depth <= max_depth]
        return result

    def find(
        self, predicate: Callable[[ParsedSection], bool]
    ) -> Optional[ParsedSection]:
        return next((s for s in self.sections if predicate(s)), None)

    def filter(
        self, predicate: Callable[[ParsedSection], bool]
    ) -> List[ParsedSection]:
        return [s for s in self.sections if predicate(s)]

    @property
    def path(self):
        return self._path

    @path.setter
    def path(self, f_path: Optional[Path]) -> None:
        if isinstance(f_path, str):
            self._path = Path(f_path)
        else:
            self._path = f_path

    def __len__(self) -> int:
        return len(self.sections)

    def __iter__(self) -> Iterator[ParsedSection]:
        return iter(self.sections)

    def __getitem__(
            self,
            key: Union[int, slice, SectionType]
    ) -> Union[ParsedSection, List[ParsedSection]]:
        if isinstance(key, SectionType):
            return self.of_type(key)
        if isinstance(key, (int, slice)):
            return self.sections[key]
        raise TypeError(f"Invalid key type: {type(key)}")

    def __repr__(self) -> str:
        return f"MarkdownDocument({len(self.sections)} sections)"

    def walk(self, *, recursive: bool = True) -> Iterator[WalkEntry]:
        """Visit containers before their contents, in source order."""
        for section in self.sections:
            entry = WalkEntry(section, None)
            yield entry
            if recursive:
                yield from entry.descendants()

    def of_type(self, sec_type: SectionType, *, recursive: bool = False) -> List[ParsedSection]:
        if recursive:
            return [e.node for e in self.walk() if isinstance(e.node, ParsedSection) and e.node.type == sec_type]
        return [sec for sec in self.sections if sec.type == sec_type]

    def search(
        self, pattern: str, flags: int = 0, literal: bool = False
    ) -> List[ParsedSection]:
        """
        Return all sections whose content matches ``pattern``.

        :param pattern: A regular expression, or a literal string when
            ``literal=True``.
        :param flags: Optional ``re`` flags passed to :func:`re.compile`.
        :param literal: When True, ``pattern`` is matched as literal text
            (via :func:`re.escape`) rather than as a regex — use this for
            input that may contain regex metacharacters (e.g. ``C++``).
        """
        if literal:
            pattern = re.escape(pattern)
        compiled_pattern = re.compile(pattern, flags)
        return [sec for sec in self.sections if compiled_pattern.search(sec.content)]

    def get_header_section(
        self, title: str, flags: int = 0, literal: bool = False
    ) -> Optional["MarkdownDocument"]:
        """
        Return a sub-document spanning the first header matching ``title``
        through to the next same-or-higher-level header.

        :param title: A regular expression, or a literal string when
            ``literal=True``.
        :param flags: Optional ``re`` flags passed to :func:`re.compile`.
        :param literal: When True, ``title`` is matched as literal text
            (via :func:`re.escape`) rather than as a regex — use this for
            titles that may contain regex metacharacters (e.g. ``C++``).
        """
        if literal:
            title = re.escape(title)
        compiled_pattern = re.compile(title, flags)
        start_idx = None
        start_depth = 0

        for idx, sec in enumerate(self.sections):
            if sec.type == SectionType.HEADER and compiled_pattern.search(sec.content):
                start_idx = idx
                start_depth = sec.depth
                break

        if start_idx is None:
            return None

        result = [self.sections[start_idx]]
        for section in self.sections[start_idx+1:]:
            if section.type == SectionType.HEADER and section.depth <= start_depth:
                break
            result.append(section)

        return MarkdownDocument(result, self.path)

    def plain_markdown(self):
        parts: List[str] = []
        for section in self.sections:
            if section.type == SectionType.HEADER:
                parts.append(f"{'#' * section.depth} {section.content}")
            elif section.type == SectionType.INFO:
                parts.append(f"---\n{section.content}\n---")
            else:
                parts.append(section.content)
        return "\n\n".join(parts) + "\n"

    def map_sections(self, mapper: Callable[["ParsedSection"], "ParsedSection"]):
        mapped = MarkdownDocument(
            sections=[mapper(section) for section in self.sections],
            f_path=self.path
        )
        mapped.warnings = list(self.warnings)
        return mapped
    def frontmatter(self) -> Optional[dict[str, Any]]:
        """
        Parse the leading YAML frontmatter (``INFO``) section into a dict.

        Returns ``None`` when the document has no frontmatter. Supports
        ``key: value`` pairs, inline lists (``key: [a, b]``), and block
        sequences (``- item`` lines under a key).

        .. note::
            This is a minimal, zero-dependency parser: every scalar value is
            returned as a ``str``. There is no type coercion, so ``count: 3``
            yields ``"3"`` (not ``3``) and ``enabled: true`` yields ``"true"``
            (not ``True``). Nested mappings are not supported. Pass the values
            through your own conversion, or use a full YAML library, if you need
            typed output.
        """
        if not self.sections or self.sections[0].type != SectionType.INFO:
            return None

        parsed: dict[str, Any] = {}
        last_key: Optional[str] = None

        for line in self.sections[0].content.splitlines():
            stripped = line.strip()

            # Block sequence item under the previous key (  - value)
            if stripped.startswith("- ") and last_key is not None:
                item = stripped[2:].strip()
                if isinstance(parsed.get(last_key), list):
                    parsed[last_key].append(item)
                else:
                    parsed[last_key] = [item]
                continue

            if ":" not in stripped:
                continue

            key, value = stripped.split(":", 1)
            key = key.strip()
            value = value.strip()
            last_key = key

            # Inline list: key: [a, b, c]
            if value.startswith("[") and value.endswith("]"):
                items = [v.strip().strip("\"'") for v in value[1:-1].split(",")]
                parsed[key] = [item for item in items if item]
            elif value == "":
                # Empty value — expect block sequence items on following lines
                parsed[key] = []
            else:
                parsed[key] = value

        return parsed

    def tasks(self) -> List[dict[str, Any]]:
        result: List[dict[str, Any]] = []
        for entry in self.walk():
            sec = entry.node
            if isinstance(sec, ListItem):
                task = sec.task()
                if task:
                    result.append(task)
            elif sec.type == SectionType.LIST and not isinstance(sec, ListSection):
                for m in _TASK_ITEM_RE.finditer(sec.content):
                    result.append({
                        "checked": m.group(1).lower() == "x",
                        "text": m.group(2).strip(),
                    })
        return result

    def _heading_lookup(self) -> Callable[[SourceSpan], Optional[str]]:
        positions = []
        anchors = []
        for root in self.heading_tree():
            for entry in root.walk():
                if entry.heading.start_line is not None:
                    positions.append((entry.heading.start_line, entry.heading._heading_offset + 1))
                    anchors.append(entry.anchor)

        def lookup(span: SourceSpan) -> Optional[str]:
            index = bisect_right(positions, (span.start_line, span.start_column))
            return anchors[index - 1] if index else None

        return lookup

    def located_links(self) -> Iterator[LocatedLink]:
        return self._located(("link",))

    def located_images(self) -> Iterator[LocatedLink]:
        """Yield Markdown images with source spans. HTML ``<img>`` tags have no span and are not included."""
        return self._located(("image",))

    def _located(self, kinds: tuple[str, ...]) -> Iterator[LocatedLink]:
        heading = self._heading_lookup()
        for entry in self.walk():
            if isinstance(entry.node, ParsedSection):
                for link, span in entry.node._link_spans(kinds):
                    yield LocatedLink(link.text, link.url or "", span, heading(span), link.kind)

    def resolve_local_links(self, *, base_dir: Optional[Path] = None, root: Optional[Path] = None,
                            images: bool = True) -> Iterator[ResolvedLink]:
        """Check local link and image paths and Markdown fragments relative to this file or ``base_dir``."""
        return resolve_local_links(self, base_dir=base_dir, root=root, images=images)

    def located_items(self) -> Iterator[LocatedItem]:
        heading = self._heading_lookup()
        for entry in self.walk():
            if isinstance(entry.node, ListItem) and entry.node.span:
                yield LocatedItem(entry.node, entry.node.span, heading(entry.node.span))

    def located_tasks(self) -> Iterator[LocatedTask]:
        for located in self.located_items():
            task = located.item.task()
            if task and located.item.blocks:
                first = located.item.blocks[0]._inline_sources[0][0]
                yield LocatedTask(task["text"], task["checked"],
                                  SourceSpan(first.number, first.at(0), first.number, first.at(3)), located.heading)

    def links(self) -> List[dict[str, str]]:
        return [{"text": node.text, "url": node.url or ""} for node in self._inline_nodes("link")]

    def images(self) -> List[dict[str, str]]:
        return [{"alt": node.text, "url": node.url or ""} for node in self._inline_nodes("image")]

    def _inline_nodes(self, kind: str) -> Iterator[Inline]:
        for section in self.sections:
            for inline in section.inlines:
                yield from (child for child in inline.walk() if child.kind == kind)

    def heading_by_anchor(self, anchor: str) -> Optional[HeadingNode]:
        """Find a heading by anchor, including headings inside quotes and list items."""
        for root in self.heading_tree(nested=True):
            for node in root.walk():
                if node.anchor == anchor:
                    return node
        return None

    def section_source(self, anchor: str) -> Optional[str]:
        """Return original Markdown through the next peer heading, including intervening whitespace.

        Only outline headings, those outside quotes and list items, start a section. Other anchors return None.
        """
        lines = self._source_lines
        if lines is None:
            raise ValueError("Original source is only available on a parsed document")
        heading = None
        for root in self.heading_tree():
            for node in root.walk():
                if heading is None:
                    if node.anchor == anchor:
                        heading = node.heading
                elif node.heading.depth <= heading.depth:
                    return self._source_between(heading, node.heading)
        return self._source_between(heading, None) if heading else None

    def _source_between(self, first: ParsedSection, stop: Optional[ParsedSection]) -> str:
        lines = self._source_lines
        assert lines is not None and first.start_line is not None
        start = first.start_line - 1
        end = stop.start_line - 1 if stop and stop.start_line else len(lines)
        piece = "".join(lines[start:end])
        if stop:
            piece += lines[end][:stop._heading_offset]
        return piece[first._heading_offset:]

    def _outline_entries(self) -> Iterator[tuple[ParsedSection, Optional[str], bool]]:
        """Yield sections in source order with their heading title, if any, and whether they are top level."""
        for entry in self.walk():
            section = entry.node
            if not isinstance(section, ParsedSection):
                continue
            top = entry.parent is None
            if section.is_header():
                yield section, visible_text(section.inlines), top
                continue
            if top:
                yield section, None, True
            if section.type == SectionType.HTML:
                for depth, title, first, column, last in html_headings(section.content):
                    start = section.start_line
                    heading = ParsedSection(
                        SectionType.HEADER, title, depth,
                        start_line=start + first - 1 if start is not None else None,
                        end_line=start + last - 1 if start is not None else None,
                    )
                    if top and self._source_lines and heading.start_line:
                        prefix = self._source_lines[heading.start_line - 1][:column]
                        heading._heading_offset = column if prefix.strip() else 0
                    yield heading, title, top

    def heading_tree(self, *, nested: bool = False) -> List[HeadingNode]:
        """Build the heading outline with GitHub-compatible anchors.

        Headings inside quotes and list items always count for anchor numbering. They become tree nodes only
        with ``nested=True``.
        """
        roots: List[HeadingNode] = []
        stack: List[HeadingNode] = []
        used: set[str] = set()
        counts: dict[str, int] = {}
        for section, title, top in self._outline_entries():
            if title is None:
                if stack:
                    stack[-1].sections.append(section)
                continue
            title = title.lower()
            base = "".join(char for char in title if char in " -_" or unicodedata.category(char)[0] in "LMN")
            base = base.replace(" ", "-")
            anchor = base
            while anchor in used:
                counts[base] = counts.get(base, 0) + 1
                anchor = f"{base}-{counts[base]}"
            used.add(anchor)
            if not top and not nested:
                continue
            node = HeadingNode(section, anchor)
            while stack and stack[-1].heading.depth >= section.depth:
                stack.pop()
            (stack[-1].children if stack else roots).append(node)
            stack.append(node)
        return roots


@dataclass
class HeadingNode:
    heading: ParsedSection
    anchor: str
    sections: List[ParsedSection] = field(default_factory=list)
    children: List[HeadingNode] = field(default_factory=list)

    def walk(self) -> Iterator[HeadingNode]:
        yield self
        for child in self.children:
            yield from child.walk()
