from __future__ import annotations

import re
import json

from dataclasses import dataclass
from enum import IntEnum, auto
from pathlib import Path
from typing import Optional, Any, List, Callable, Iterator, Union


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
        such as attributes or properties. Default is None if no
        metadata is provided.
    :type meta: Optional[dict[str, Any]]
    """

    type: SectionType
    content: str
    depth: int = 0
    meta: Optional[dict[str, Any]] = None

    def is_header(self) -> bool:
        return self.type == SectionType.HEADER

    def __str__(self) -> str:
        return f"<{self.type.name}: {self.content!r}>"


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

    def add_section(self, section: ParsedSection) -> None:
        if isinstance(section, ParsedSection):
            self.sections.append(section)

    def add_path(self, f_path: Path) -> None:
        self.path = f_path

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path) if self.path is not None else None,
            "sections": [
                {
                    "type": s.type.name,
                    "content": s.content,
                    "header_depth": s.depth,
                    **({"meta": s.meta} if s.meta is not None else {}),
                }
                for s in self.sections
            ],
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

    def of_type(self, sec_type: SectionType) -> List[ParsedSection]:
        return [sec for sec in self.sections if sec.type == sec_type]

    def search(self, pattern: str, flags: int = 0) -> List[ParsedSection]:
        compiled_pattern = re.compile(pattern, flags)
        return [sec for sec in self.sections if compiled_pattern.search(sec.content)]

    def get_header_section(self, title: str, flags: int = 0):
        compiled_pattern = re.compile(title, flags)
        start_idx = None
        start_depth = 0

        for idx, sec in enumerate(self.sections):
            if sec.type == SectionType.HEADER and compiled_pattern.search(sec.content):
                start_idx = idx
                start_depth = sec.depth
                break

        if start_idx is None:
            return MarkdownDocument()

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
        return MarkdownDocument(
            sections=[mapper(section) for section in self.sections],
            f_path=self.path
        )
    def frontmatter(self) -> Optional[dict[str, Any]]:
        if not self.sections or self.sections[0].type != SectionType.INFO:
            return None

        parsed: dict[str, Any] = {}
        for line in self.sections[0].content.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            parsed[key.strip()] = value.strip()
        return parsed
