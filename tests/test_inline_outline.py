from mdslice import from_text


def test_inline_nodes_keep_code_and_escaped_markup_literal():
    doc = from_text(r"Before *one* **two** `[fake](x)` \[escaped](y) [**real**](a_(b)) ![alt](img)")
    nodes = doc.sections[0].inlines
    assert [(n.kind, n.text) for n in nodes if n.kind != "text"] == [
        ("emphasis", "one"),
        ("strong", "two"),
        ("code", "[fake](x)"),
        ("link", "real"),
        ("image", "alt"),
    ]
    assert doc.links() == [{"text": "real", "url": "a_(b)"}]
    assert doc.images() == [{"alt": "alt", "url": "img"}]
    assert doc.to_dict()["sections"][0]["inlines"][-1]["kind"] == "image"


def test_forward_reference_and_html_anchor_and_image():
    doc = from_text('[see][id] <a id="jump"></a> <img alt="diagram" src="a.png">\n\n[id]: /docs')
    assert doc.links() == [{"text": "see", "url": "/docs"}]
    assert doc.images() == [{"alt": "diagram", "url": "a.png"}]
    assert [n.text for n in doc.sections[0].inlines if n.kind == "anchor"] == ["jump"]


def test_code_blocks_and_comments_are_excluded_in_nested_containers():
    doc = from_text("> ~~~\n> [fake](x)\n> ~~~\n\n- [yes](good)\n\n  ~~~\n  ![fake](x)\n  ~~~\n\n<!-- [no](url) -->")
    assert doc.links() == [{"text": "yes", "url": "good"}]
    assert doc.images() == []


def test_outline_handles_depth_collisions_punctuation_and_unicode():
    doc = from_text("# Héllo, *世界*!\nintro\n### Child\ninside\n# Héllo 世界\n# Héllo 世界-1")
    first, second, third = doc.heading_tree()
    assert [first.anchor, second.anchor, third.anchor] == ["héllo-世界", "héllo-世界-1", "héllo-世界-1-1"]
    assert first.sections[0].content == "intro"
    assert first.children[0].anchor == "child"
    assert first.children[0].sections[0].content == "inside"


def test_nested_emphasis_and_inline_code_delimiters():
    nodes = from_text("*outer **bold** and `*`*").sections[0].inlines
    assert len(nodes) == 1
    assert nodes[0].kind == "emphasis"
    assert [(child.kind, child.text) for child in nodes[0].children if child.kind != "text"] == [
        ("strong", "bold"), ("code", "*")
    ]


def test_raw_html_heading_anchor_matches_github_rendered_awesome_readme():
    doc = from_text(
        "<div>\n\t<h2>\n\t\t<a>Supercharge</a>\n\t\t<br>\n"
        "\t\t<sup>Elevate your Mac experience</sup>\n\t</h2>\n</div>\n\n"
        "## SuperchargeElevate your Mac experience"
    )
    raw, duplicate = doc.heading_tree()
    assert raw.anchor == "superchargeelevate-your-mac-experience"
    assert duplicate.anchor == raw.anchor + "-1"
    assert (raw.heading.depth, raw.heading.start_line, raw.heading.end_line) == (2, 2, 6)
    assert doc.sections[0].type.name == "HTML"
    assert not from_text("~~~\n<h1>literal</h1>\n~~~\n\n<!-- <h2>hidden</h2> -->").heading_tree()


def test_commonmark_hard_breaks_16_633_to_639():
    for separator in ("\\\n", "  \n"):
        nodes = from_text("*foo" + separator + "   bar*").sections[0].inlines[0].children
        assert [(node.kind, node.text) for node in nodes] == [
            ("text", "foo"), ("hardbreak", "\n"), ("text", "bar")
        ]
    assert from_text("foo  ").sections[0].inlines[0].text == "foo"


def test_commonmark_entities_and_unicode_delimiters_28_29_354():
    nodes = from_text(r"&copy &copy; \&copy; &#87654321; *£*bravo. *€*charlie.").sections[0].inlines
    assert all(node.kind == "text" for node in nodes)
    assert "".join(n.text for n in nodes) == "&copy © &copy; &#87654321; *£*bravo. *€*charlie."


def test_commonmark_reference_definitions_193_198_541():
    doc = from_text("[foo]:\n/url\n\n[Foo\n  bar]: <a b>\n  'title'\n\n[foo] [Baz][Foo bar]")
    assert doc.links() == [{"text": "foo", "url": "/url"}, {"text": "Baz", "url": "a%20b"}]
    assert [(s.start_line, s.end_line) for s in doc.sections[:2]] == [(1, 2), (4, 6)]


def test_commonmark_link_precedence_342_518_525_568():
    assert from_text("[not a `link](/foo`)").links() == []
    assert from_text("[foo`](/uri)`").links() == []
    assert from_text("[foo [bar](/uri)](/other)").links() == [{"text": "bar", "url": "/uri"}]
    assert from_text("[foo](not a link)\n\n[foo]: /ref").links() == [{"text": "foo", "url": "/ref"}]


def test_gfm_strikethrough_491_492():
    nodes = from_text("~~Hi~~ Hello, ~there~ world!").sections[0].inlines
    assert [n.text for n in nodes if n.kind == "strikethrough"] == ["Hi", "there"]
    assert all(n.kind != "strikethrough" for n in from_text("~~~no~~~ or ~~no~").sections[0].inlines)


def test_gfm_extended_autolinks_622_to_635():
    doc = from_text("(www.example.org/a_(b)). foo@bar.baz. xmpp:foo@bar.baz/txt/bin")
    assert [link["url"] for link in doc.links()] == ["http://www.example.org/a_(b)", "mailto:foo@bar.baz",
                                                      "xmpp:foo@bar.baz/txt"]
    assert from_text("`www.example.org` and foo@bar.baz_").links() == []
    assert from_text("[www.example.org](/target)").links() == [{"text": "www.example.org", "url": "/target"}]


def test_angle_email_consumes_both_delimiters():
    nodes = from_text("<foo@bar.example.com>").sections[0].inlines
    assert [(n.kind, n.url) for n in nodes] == [("link", "mailto:foo@bar.example.com")]


def test_commonmark_inline_html_626_to_629():
    for html in ("<!-->", "<!--->", "<?php echo $a; ?>", "<!ELEMENT br EMPTY>", "<![CDATA[>&<]]>"):
        nodes = from_text("foo " + html + " [after](/url)").sections[0].inlines
        assert [(n.kind, n.text) for n in nodes] == [
            ("text", "foo "), ("html", html), ("text", " "), ("link", "after")
        ]


def test_shortcut_reference_before_unclosed_or_invalid_label():
    refs = "\n\n[r]: /ref\n[a]: /a"
    assert from_text("[r][" + refs).links() == [{"text": "r", "url": "/ref"}]
    assert from_text("[r][x [y]" + refs).links() == [{"text": "r", "url": "/ref"}]
    assert from_text("[r][missing]" + refs).links() == []
    assert from_text("[r][]" + refs).links() == [{"text": "r", "url": "/ref"}]
    assert from_text("[a [b] c]" + refs).links() == []


def test_autolink_inside_link_text_keeps_outer_link():
    links = from_text("[<a@b.co> mail](u) [x [y](v)](w)").links()
    assert [link["url"] for link in links] == ["u", "mailto:a@b.co", "v"]


def test_destinations_are_encoded_like_commonmark():
    doc = from_text("[a](x[1].md) [b](<a b>) [c](%zz%41) <http://h/[x]> www.e.com/[y]")
    assert [link["url"] for link in doc.links()] == [
        "x%5B1%5D.md", "a%20b", "%25zz%41", "http://h/%5Bx%5D", "http://www.e.com/%5By%5D"
    ]


def test_headings_in_quotes_and_lists_have_anchors():
    doc = from_text("# Setup\n\n> ## Setup\n\n- ### Setup\n\n# Setup\n\n[a](#setup-1) [b](#setup-2) [c](#setup-3)\n")
    assert [root.anchor for root in doc.heading_tree()] == ["setup", "setup-3"]
    nested, = doc.heading_tree(nested=True)[:1]
    assert [n.anchor for n in nested.walk()] == ["setup", "setup-1", "setup-2"]
    assert doc.heading_by_anchor("setup-2").heading.start_line == 5
    assert [r.status.value for r in doc.resolve_local_links()] == ["ok", "ok", "ok"]
    assert doc.section_source("setup-1") is None
    assert doc.section_source("setup").startswith("# Setup\n\n> ## Setup")


def test_inline_kinds_are_typed_and_serialize_as_strings():
    from mdslice import Inline, InlineKind

    doc = from_text("*a* [b](c) `d`")
    kinds = [node.kind for node in doc.sections[0].inlines]
    assert kinds == [InlineKind.EMPHASIS, InlineKind.TEXT, InlineKind.LINK, InlineKind.TEXT, InlineKind.CODE]
    assert kinds[0] == "emphasis" and str(kinds[0]) == "emphasis"
    assert '"kind": "link"' in doc.to_json()
    assert Inline("link").kind is InlineKind.LINK
    assert next(doc.located_links()).kind is InlineKind.LINK
