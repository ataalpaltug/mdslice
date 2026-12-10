from mdslice import ListItem, ListSection, TableSection, from_text


def test_consumer_can_export_cells_and_nested_items():
    doc = from_text("Key | Value\n:--|--:\nA\\|B | C\n\n- first\n  continued\n  1. nested\n- second")
    table, listing = doc.sections
    assert isinstance(table, TableSection)
    assert table.headers == ["Key", "Value"]
    assert table.align == ["left", "right"]
    assert table.rows == [["A|B", "C"]]
    assert isinstance(listing, ListSection)
    assert listing.items == [
        ListItem("first\ncontinued", 0, False),
        ListItem("nested", 1, True),
        ListItem("second", 0, False),
    ]
    assert doc.to_dict()["sections"][1]["items"][1] == {"text": "nested", "level": 1, "ordered": True}


def test_commonmark_empty_list_markers_279_280():
    item, = from_text("-   \n  foo")
    assert [i.text for i in item.items] == ["foo"]
    item, paragraph = from_text("-\n\n  foo")
    assert [i.text for i in item.items] == [""]
    assert paragraph.content.strip() == "foo"


def test_commonmark_lazy_nested_container_continuations_250_292():
    quote, = from_text("> > > foo\nbar")
    assert quote.children[0].children[0].children[0].content == "foo\nbar"
    quote, = from_text("> 1. > Blockquote\ncontinued here.")
    assert quote.children[0].items[0].text.endswith("continued here.")


def test_gfm_nested_tasks_280():
    tasks = from_text("- [x] foo\n  - [ ] bar\n  - [x] baz\n- [ ] bim").tasks()
    assert [(t["text"], t["checked"]) for t in tasks] == [
        ("foo", True), ("bar", False), ("baz", True), ("bim", False)
    ]


def test_commonmark_315_gfm_295_empty_item_keeps_following_sibling():
    listing, = from_text("* a\n*\n\n* c")
    assert [item.text for item in listing.items] == ["a", "", "c"]


def test_code_bodies_info_and_raw_source():
    from mdslice import CodeSection

    source = '  ~~~python title="example"\n    code\n\n  ~~~'
    fenced, indented, unclosed = from_text(source + "\n\n\tone\n    \ttwo\n\n~~~\nlast")
    assert isinstance(fenced, CodeSection)
    assert (fenced.body, fenced.language, fenced.info) == ("  code\n", "python", 'python title="example"')
    assert fenced.content == source and fenced.meta == {"lang": "python"}
    assert (indented.body, indented.language, indented.info) == ("one\n\ttwo", None, "")
    assert unclosed.to_dict()["body"] == "last"


def test_walk_preserves_parentage_and_source_order_inside_quote():
    from mdslice import SectionType

    doc = from_text("> - [ ] first [a](a)\n>   - [x] child [b](b)\n>\n>   after [c](c)")
    entries = list(doc.walk())
    quote, listing, first, para, nested, child, child_para, after = [e.node for e in entries]
    assert [e.parent for e in entries] == [None, quote, listing, first, first, nested, child, first]
    assert listing.items == [first, child]
    assert [entry.node for entry in doc.walk(recursive=False)] == [quote]
    assert doc.of_type(SectionType.LIST) == []
    assert doc.of_type(SectionType.LIST, recursive=True) == [listing, nested]
    assert [x["checked"] for x in doc.tasks()] == [False, True]
    assert [x["url"] for x in doc.links()] == ["a", "b", "c"]
    assert [p.content for p in [para, child_para, after]][-1] == "after [c](c)"


def test_gfm_table_interrupts_paragraph():
    paragraph, table = from_text("Intro:\nmore\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert (paragraph.content, paragraph.end_line) == ("Intro:\nmore", 2)
    assert isinstance(table, TableSection)
    assert (table.headers, table.rows, table.start_line) == (["a", "b"], [["1", "2"]], 3)


def test_table_ends_at_any_list_item():
    table, listing = from_text("a | b\n--|--\n1 | 2\n-\n")
    assert table.rows == [["1", "2"]]
    assert isinstance(listing, ListSection)


def test_pipe_text_without_delimiter_row_stays_paragraph():
    paragraph, = from_text("Intro\na | b\nmore")
    assert paragraph.content == "Intro\na | b\nmore"


def test_table_ends_at_indented_code():
    table, code = from_text("a | b\n--|--\n1 | 2\n    code\n")
    assert table.rows == [["1", "2"]]
    assert code.body == "code"


def test_ordered_list_start_number():
    ordered, bullets = from_text("007. a\n8. b\n\n- c\n")
    assert (ordered.start, bullets.start) == (7, None)
    assert ordered.to_dict()["start"] == 7 and "start" not in bullets.to_dict()
