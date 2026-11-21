from mdslice import SourceSpan, from_text


def test_identical_links_items_tasks_and_heading_owners():
    doc = from_text("## Check\n> - [ ] [x](a) [x](a)\n>   - [x] [x](a)\n\n## Check\n[x](a)")
    links = list(doc.located_links())
    assert [(link.span, link.heading) for link in links] == [
        (SourceSpan(2, 9, 2, 15), "check"),
        (SourceSpan(2, 16, 2, 22), "check"),
        (SourceSpan(3, 11, 3, 17), "check"),
        (SourceSpan(6, 1, 6, 7), "check-1"),
    ]
    assert [t.span for t in doc.located_tasks()] == [SourceSpan(2, 5, 2, 8), SourceSpan(3, 7, 3, 10)]
    assert [i.span for i in doc.located_items()] == [SourceSpan(2, 3, 3, 17), SourceSpan(3, 5, 3, 17)]


def test_table_escapes_reference_multiline_tabs_and_unicode_columns():
    lines = ["a | b", "--|--", r"α\|β | [a](x) [a](x)", "", "- item", "  \t[one", "  two][ref]", "", "[ref]: /url"]
    links = list(from_text("\r\n".join(lines)).located_links())
    assert [n.span for n in links] == [SourceSpan(3, 8, 3, 14), SourceSpan(3, 15, 3, 21), SourceSpan(6, 4, 7, 12)]
    assert links[-1].url == "/url"
