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
