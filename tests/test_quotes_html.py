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
    assert [(s.type, s.start_line, s.end_line) for s in doc] == [
        (SectionType.COMMENT, 1, 1),
        (SectionType.HTML, 2, 3),
        (SectionType.HTML, 5, 6),
        (SectionType.HEADER, 7, 7),
        (SectionType.CODE, 9, 11),
    ]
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


DETAILS = (
    "# Top\n\n<details>\n<summary>More</summary>\n\n## Inside\n\nUse `</details>` and [spec](#inside).\n\n"
    "- [ ] hidden task\n\n</details>\n\n[go](#inside)\n"
)


def test_markdown_inside_details_is_parsed():
    doc = from_text(DETAILS)
    assert [n.anchor for root in doc.heading_tree() for n in root.walk()] == ["top", "inside"]
    assert [link["url"] for link in doc.links()] == ["#inside", "#inside"]
    assert all(r.status.value == "ok" for r in doc.resolve_local_links())
    assert doc.tasks() == [{"checked": False, "text": "hidden task"}]
    assert [s.meta.get("tag") for s in doc if s.type == SectionType.HTML] == ["details", "details"]


def test_drop_details_omits_parsed_body_and_ignores_tags_in_code():
    doc = from_text(DETAILS, drop_details=True)
    assert [(s.type, s.start_line) for s in doc] == [(SectionType.HEADER, 1), (SectionType.PARAGRAPH, 14)]


def test_unclosed_details_is_kept():
    doc = from_text("<details>\n\ntext\n", drop_details=True)
    assert [s.type for s in doc] == [SectionType.HTML, SectionType.PARAGRAPH]


def test_drop_details_inside_quote():
    quote, = from_text("> <details>\n>\n> secret\n>\n> </details>\n> public\n", drop_details=True)
    assert [c.content for c in quote.children] == ["public"]
    assert quote.content == "> public"


@pytest.mark.parametrize(
    "line", ["<!doctype html>", "<search>", "<option value=x>", "<track/>", "<noframes>", "<param>", "<basefont>"]
)
def test_commonmark_0_31_2_html_block_starts(line):
    paragraph, html = from_text("para\n" + line + "\n")
    assert (paragraph.content, html.type) == ("para", SectionType.HTML)


def test_closing_raw_text_tag_does_not_interrupt_paragraph():
    paragraph, = from_text("para\n</pre>\n")
    assert paragraph.content == "para\n</pre>"


def test_stray_closing_details_tag_follows_commonmark():
    html, = from_text("</details>\n- [ ] t\n", drop_details=True)
    assert (html.type, html.end_line, html.meta) == (SectionType.HTML, 2, {})
