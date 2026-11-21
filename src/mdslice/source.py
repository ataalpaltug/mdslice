"""Original-source coordinates. Lines and columns are one-based; ends are exclusive."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class SourceSpan:
    start_line: int
    start_column: int
    end_line: int
    end_column: int


@dataclass(frozen=True)
class SourceLine:
    number: int
    text: str
    column: int = 1
    columns: Optional[Tuple[int, ...]] = None

    def at(self, index: int) -> int:
        return self.column + index if self.columns is None else self.columns[index]

    def slice(self, start: int, end: Optional[int] = None) -> SourceLine:
        end = len(self.text) if end is None else end
        columns = self.columns[start : end + 1] if self.columns is not None else None
        return SourceLine(self.number, self.text[start:end], self.at(start), columns)

    def expand_tabs(self) -> SourceLine:
        if "\t" not in self.text:
            return self
        columns: List[int] = []
        for i, char in enumerate(self.text):
            width = 4 - len(columns) % 4 if char == "\t" else 1
            columns.extend([self.at(i)] * width)
        columns.append(self.at(len(self.text)))
        return SourceLine(self.number, self.text.expandtabs(4), self.column, tuple(columns))


def span(lines: Sequence[SourceLine]) -> SourceSpan:
    return SourceSpan(lines[0].number, lines[0].at(0), lines[-1].number, lines[-1].at(len(lines[-1].text)))


class InlineSource:
    def __init__(self, lines: Sequence[SourceLine]):
        self.lines = lines
        self.text = "\n".join(line.text for line in lines)
        self.starts = []
        offset = 0
        for line in lines:
            self.starts.append(offset)
            offset += len(line.text) + 1

    def position(self, offset: int) -> Tuple[int, int]:
        index = bisect_right(self.starts, offset) - 1
        line = self.lines[index]
        return line.number, line.at(offset - self.starts[index])

    def span(self, start: int, end: int) -> SourceSpan:
        return SourceSpan(*self.position(start), *self.position(end))
