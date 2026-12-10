from mdslice import LinkStatus, from_text, parse_markdown_file


def test_resolve_cross_document_links(tmp_path):
    folder = tmp_path / "requirements"
    folder.mkdir()
    target = tmp_path / "my interfaces.md"
    target.write_text("# Reset\n# Reset\n\n<a id='pin'></a>", encoding="utf-8")
    (tmp_path / "image.png").touch()
    source = folder / "index.md"
    source.write_text(
        "# Inputs\n[local](#inputs) [peer](../my%20interfaces.md#reset-1) "
        "[explicit](/my%20interfaces.md#pin) [missing](no.md) [typo](../my%20interfaces.md#bad) "
        "[asset](../image.png#view) [external](https://example.org/page) [mail](mailto:a@b.com)",
        encoding="utf-8",
    )
    results = list(parse_markdown_file(source).resolve_local_links(root=tmp_path))
    assert [r.status for r in results] == [
        LinkStatus.OK,
        LinkStatus.OK,
        LinkStatus.OK,
        LinkStatus.MISSING_FILE,
        LinkStatus.MISSING_ANCHOR,
        LinkStatus.UNCHECKED_FRAGMENT,
    ]
    assert results[1].path == target and results[1].fragment == "reset-1"
    assert results[1].link.span.start_line == 2 and results[1].link.heading == "inputs"


def test_memory_document_and_explicit_base(tmp_path):
    doc = from_text("# A\n[self](#a) [relative](file.md) [root](/file.md) [remote](//host/share)")
    assert [r.status for r in doc.resolve_local_links()] == [
        LinkStatus.OK,
        LinkStatus.NEEDS_BASE,
        LinkStatus.NEEDS_ROOT,
    ]
    (tmp_path / "file.md").touch()
    assert all(r.status == LinkStatus.OK for r in doc.resolve_local_links(base_dir=tmp_path, root=tmp_path))


def test_fragment_in_non_utf8_markdown_reports_unreadable(tmp_path):
    (tmp_path / "bad.md").write_bytes(b"\xff")
    doc = from_text("[bad](bad.md#target)")
    result, = doc.resolve_local_links(base_dir=tmp_path)
    assert result.status is LinkStatus.UNREADABLE


def test_local_images_are_checked_in_source_order(tmp_path):
    (tmp_path / "ok.png").touch()
    doc = from_text("[![badge](missing.png)](ok.png) ![x](ok.png) ![remote](https://e.org/a.png)")
    results = list(doc.resolve_local_links(base_dir=tmp_path))
    assert [(r.link.kind, r.link.url, r.status) for r in results] == [
        ("link", "ok.png", LinkStatus.OK),
        ("image", "missing.png", LinkStatus.MISSING_FILE),
        ("image", "ok.png", LinkStatus.OK),
    ]
    assert results[1].link.span.start_column == 2
    assert [r.link.kind for r in doc.resolve_local_links(base_dir=tmp_path, images=False)] == ["link"]
    assert [i.url for i in doc.located_images()] == ["missing.png", "ok.png", "https://e.org/a.png"]
