import json

import pytest

from mdslice import ParsedSection, SectionType, from_lines, from_text, parse_lines, parse_markdown_file


@pytest.mark.parametrize(
    ("source", "types"),
    [
        ("- item one\n  continued line\n- item two", ["LIST"]),
        ("a | b\n--|--\n1 | 2", ["TABLE"]),
        ("| just text |", ["PARAGRAPH"]),
        ("#hashtag is not a heading", ["PARAGRAPH"]),
        ("text\n\n***", ["PARAGRAPH", "THEMATIC_BREAK"]),
        ("para\n\n    code line", ["PARAGRAPH", "CODE"]),
        ("> [!NOTE]\nlazy line", ["QUOTE"]),
        ("<!-- hidden -->", ["COMMENT"]),
        ("title\n---\n\n---\n\nnext", ["HEADER", "THEMATIC_BREAK", "PARAGRAPH"]),
    ],
)
def test_block_classification(source, types):
    assert [section.type.name for section in from_text(source)] == types


def test_source_ranges_across_entry_points(tmp_path):
    text = "---\na: b\n---\n\nsame\n\nsame\n\nTitle\n===\n\n~~~\nx\n~~~\n"
    path = tmp_path / "ranges.md"
    path.write_text(text, encoding="utf-8")
    for doc in [from_text(text), parse_lines(iter(text.splitlines())), parse_markdown_file(path)]:
        sections = json.loads(doc.to_json())["sections"]
        assert [(s["start_line"], s["end_line"]) for s in sections] == [(1, 3), (5, 5), (7, 7), (9, 10), (12, 14)]
    from mdslice.parser import parse_lines as legacy_parse_lines

    assert legacy_parse_lines is parse_lines is from_lines
    assert ParsedSection(SectionType.PARAGRAPH, "manual").start_line is None


def test_closing_hashes_and_fence_warning():
    doc = from_text("## Title ###\n\n~~~py\n# literal")
    assert doc.sections[0].content == "Title"
    assert doc.warnings[0].line == 3


def test_frontmatter_and_commonmark_thematic_breaks_96_98():
    assert [s.type.name for s in from_text("---\nFoo\n---\nBar\n---\nBaz")] == [
        "THEMATIC_BREAK", "HEADER", "HEADER", "PARAGRAPH"
    ]
    assert [s.type.name for s in from_text("---\n---")] == ["THEMATIC_BREAK"] * 2
    assert from_text("---\n# metadata\n\ntags: [a, b]\n---").frontmatter() == {"tags": ["a", "b"]}


@pytest.mark.parametrize("html", ["<?php\n\n  echo '>';\n\n?>", "<!DOCTYPE html>", "<![CDATA[\na < b\n\n]]>"])
def test_commonmark_html_declarations_180_to_182(html):
    block, following = from_text(html + "\nokay")
    assert (block.type, block.content) == (SectionType.HTML, html)
    assert following.content == "okay"
