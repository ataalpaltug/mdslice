import json

import pytest

from mdslice import QuoteSection, SectionType, from_text
from mdslice.main import main


@pytest.mark.parametrize("kind", ["NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION"])
def test_alert_and_nested_quote_keep_absolute_lines(kind):
    doc = from_text(f"# Title\n\n> [!{kind}]\nlazy continuation\n> > nested\n\nnext")
    quote = doc.sections[1]
    assert isinstance(quote, QuoteSection)
    assert (quote.kind, quote.start_line, quote.end_line) == (kind, 3, 5)
    first, nested = quote.children
    assert (first.content, first.start_line) == ("lazy continuation", 4)
    assert nested.children[0].content == "nested"
    assert doc.to_dict()["sections"][1]["children"][1]["children"][0]["start_line"] == 5


def test_html_filters_preserve_code_and_following_requirement(tmp_path, capsys):
    text = (
        "<!-- comment -->\n<details open>\n<summary>A</summary>\n\n<details>B</details>\n</details>"
        "\n# Next\n\n~~~\n<!-- literal -->\n~~~"
    )
    doc = from_text(text)
    assert [s.type for s in doc] == [SectionType.COMMENT, SectionType.HTML, SectionType.HEADER, SectionType.CODE]
    assert doc.sections[1].end_line == 6
    path = tmp_path / "input.md"
    path.write_text(text, encoding="utf-8")
    main([str(path), "--drop-comments", "--drop-details", "--json"])
    sections = json.loads(capsys.readouterr().out)["sections"]
    assert [(s["type"], s["start_line"]) for s in sections] == [("HEADER", 7), ("CODE", 9)]
    assert "<!-- literal -->" in sections[-1]["content"]


def test_comment_inside_quote_is_removed_from_children_and_parent():
    quote = from_text("> <!-- private -->\n> public", drop_comments=True).sections[0]
    assert quote.content == "> public"
    assert [child.content for child in quote.children] == ["public"]


@pytest.mark.parametrize("marker", ["3. Step three", "-", "1."])
def test_list_start_after_quote_is_not_lazy_continuation(marker):
    quote, listing = from_text(f"> [!NOTE]\n> Something\n{marker}\n")
    assert (quote.type, quote.end_line) == (SectionType.QUOTE, 2)
    assert (listing.type, listing.start_line) == (SectionType.LIST, 3)


@pytest.mark.parametrize(
    "text",
    [
        "> ```\n> code\nnext line\n",
        "> <div>\n> x\nnext line\n",
        "> a | b\n> --|--\n> 1 | 2\nnext line\n",
    ],
)
def test_lazy_line_needs_open_paragraph_in_quote(text):
    quote, paragraph = from_text(text)
    assert (quote.type, quote.end_line) == (SectionType.QUOTE, text.count("\n") - 1)
    assert (paragraph.type, paragraph.content) == (SectionType.PARAGRAPH, "next line")


@pytest.mark.parametrize("text", ["* c\n   ```\nnext line\n", "- a\n\n      code\nnext line\n"])
def test_lazy_line_needs_open_paragraph_in_list_item(text):
    listing, paragraph = from_text(text)
    assert listing.type == SectionType.LIST
    assert (paragraph.type, paragraph.content) == (SectionType.PARAGRAPH, "next line")


def test_lazy_paragraph_lines_still_continue_quotes_and_items():
    quote, = from_text("> foo\n    - bar\n")
    assert quote.children[0].content == "foo\n    - bar"
    listing, = from_text("- a\n  b\nlazy\n")
    assert listing.items[0].text == "a\nb\nlazy"
