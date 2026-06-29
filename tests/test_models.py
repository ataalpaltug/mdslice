from __future__ import annotations

import json
import unittest

from mdslice import ParsedSection, SectionType, WarningType, from_text


class TestModels(unittest.TestCase):
    def test_section_type_membership(self):
        names = {e.name for e in SectionType}
        self.assertTrue(
            {
                "NONE",
                "HEADER",
                "INFO",
                "PARAGRAPH",
                "LIST",
                "CODE",
                "TABLE",
                "IMAGE",
                "QUOTE",
            }.issubset(names)
        )

    def test_parsed_section_is_header_and_defaults(self):
        # Non-header defaults to header_depth 0
        paragraph = ParsedSection(type=SectionType.PARAGRAPH, content="Hello")
        self.assertFalse(paragraph.is_header())
        self.assertEqual(paragraph.depth, 0)

        # Header marks is_header True and has explicit depth
        header = ParsedSection(type=SectionType.HEADER, content="Title", depth=2)
        self.assertTrue(header.is_header())
        self.assertEqual(header.depth, 2)

    def test_parsed_section_str_formats(self):
        header = ParsedSection(type=SectionType.HEADER, content="Title", depth=3)
        self.assertEqual(str(header), "<HEADER: 'Title'>")

        p = ParsedSection(type=SectionType.PARAGRAPH, content="Some text")
        self.assertEqual(str(p), "<PARAGRAPH: 'Some text'>")


class TestMarkdownDocument(unittest.TestCase):
    # --- container protocol ---

    def test_len(self):
        doc = from_text("# H1\n\nPara\n")
        self.assertEqual(len(doc), 2)

    def test_iter(self):
        doc = from_text("# H1\n\nPara\n")
        self.assertEqual(len(list(doc)), 2)

    def test_repr(self):
        doc = from_text("# H1\n\nPara\n")
        self.assertEqual(repr(doc), "MarkdownDocument(2 sections)")

    def test_getitem_int(self):
        doc = from_text("# H1\n\nPara\n")
        self.assertEqual(doc[0].type, SectionType.HEADER)
        self.assertEqual(doc[1].type, SectionType.PARAGRAPH)

    def test_getitem_slice(self):
        doc = from_text("# H1\n\nPara\n\n## H2\n")
        sliced = doc[0:2]
        self.assertIsInstance(sliced, list)
        self.assertEqual(len(sliced), 2)

    def test_getitem_section_type(self):
        doc = from_text("# H1\n\nPara\n\n## H2\n")
        headers = doc[SectionType.HEADER]
        self.assertIsInstance(headers, list)
        self.assertEqual(len(headers), 2)
        self.assertTrue(all(s.type == SectionType.HEADER for s in headers))

    def test_getitem_invalid_raises(self):
        doc = from_text("# H1\n")
        with self.assertRaises(TypeError):
            _ = doc["bad"]

    # --- query methods ---

    def test_find_match(self):
        doc = from_text("# H1\n\nParagraph text\n")
        found = doc.find(lambda s: s.type == SectionType.PARAGRAPH)
        self.assertIsNotNone(found)
        self.assertEqual(found.content, "Paragraph text")

    def test_find_no_match(self):
        doc = from_text("# H1\n\nPara\n")
        self.assertIsNone(doc.find(lambda s: s.type == SectionType.CODE))

    def test_of_type(self):
        doc = from_text("# H1\n\nPara\n\n## H2\n")
        headers = doc.of_type(SectionType.HEADER)
        self.assertEqual(len(headers), 2)
        self.assertTrue(all(s.type == SectionType.HEADER for s in headers))

    def test_search_match(self):
        doc = from_text("# Hello World\n\nAnother paragraph\n")
        results = doc.search(r"Hello")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].type, SectionType.HEADER)

    def test_search_no_match(self):
        doc = from_text("# Title\n\nContent\n")
        self.assertEqual(doc.search(r"nonexistent"), [])

    def test_headers_unfiltered(self):
        doc = from_text("# H1\n## H2\n### H3\n")
        self.assertEqual(len(doc.headers()), 3)

    def test_headers_min_depth(self):
        doc = from_text("# H1\n## H2\n### H3\n")
        result = doc.headers(min_depth=2)
        self.assertEqual(len(result), 2)
        self.assertTrue(all(s.depth >= 2 for s in result))

    def test_headers_max_depth(self):
        doc = from_text("# H1\n## H2\n### H3\n")
        result = doc.headers(max_depth=2)
        self.assertEqual(len(result), 2)
        self.assertTrue(all(s.depth <= 2 for s in result))

    def test_headers_depth_range(self):
        doc = from_text("# H1\n## H2\n### H3\n")
        result = doc.headers(min_depth=2, max_depth=2)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].depth, 2)

    # --- serialisation ---

    def test_to_dict(self):
        doc = from_text("# Title\n")
        d = doc.to_dict()
        self.assertIsNone(d["path"])
        self.assertEqual(len(d["sections"]), 1)
        self.assertEqual(d["sections"][0]["type"], "HEADER")
        self.assertEqual(d["sections"][0]["content"], "Title")
        self.assertEqual(d["sections"][0]["header_depth"], 1)
        self.assertEqual(d["warnings"], [])

    def test_to_json(self):
        doc = from_text("# Title\n")
        parsed = json.loads(doc.to_json())
        self.assertEqual(parsed["sections"][0]["type"], "HEADER")
        self.assertEqual(parsed["sections"][0]["content"], "Title")

    # --- frontmatter ---

    def test_frontmatter(self):
        doc = from_text("---\ntitle: Hello\nauthor: World\n---\n\n# Header\n")
        fm = doc.frontmatter()
        self.assertEqual(fm, {"title": "Hello", "author": "World"})

    def test_frontmatter_no_info_section(self):
        doc = from_text("# Header\n\nParagraph\n")
        self.assertIsNone(doc.frontmatter())

    # --- transformation ---

    def test_map_sections(self):
        doc = from_text("# Title\n\nParagraph\n")
        mapped = doc.map_sections(
            lambda s: ParsedSection(s.type, s.content.upper(), s.depth, s.meta)
        )
        self.assertEqual(len(mapped), 2)
        self.assertEqual(mapped[0].content, "TITLE")
        self.assertEqual(mapped[1].content, "PARAGRAPH")

    # --- get_header_section ---

    def test_get_header_section(self):
        doc = from_text("# Intro\n\nPara\n\n## Sub\n\nContent\n\n# Other\n\nOther\n")
        sub = doc.get_header_section("Intro")
        contents = [s.content for s in sub.sections]
        self.assertIn("Intro", contents)
        self.assertIn("Para", contents)
        self.assertIn("Content", contents)
        self.assertNotIn("Other", contents)

    def test_get_header_section_stops_at_same_depth(self):
        doc = from_text("# Intro\n\nPara\n\n# Next\n\nNext para\n")
        sub = doc.get_header_section("Intro")
        self.assertEqual(len(sub), 2)

    def test_get_header_section_no_match(self):
        doc = from_text("# Header\n\nContent\n")
        result = doc.get_header_section("Nonexistent")
        self.assertEqual(len(result), 0)

    # --- plain_markdown ---

    def test_plain_markdown_contains_content(self):
        doc = from_text("# Title\n\nA paragraph.\n")
        md = doc.plain_markdown()
        self.assertIn("# Title", md)
        self.assertIn("A paragraph.", md)

    def test_plain_markdown_roundtrip(self):
        text = "# Title\n\nA paragraph.\n\n- item one\n- item two\n"
        doc1 = from_text(text)
        doc2 = from_text(doc1.plain_markdown())
        self.assertEqual(len(doc1), len(doc2))
        for s1, s2 in zip(doc1.sections, doc2.sections):
            self.assertEqual(s1.type, s2.type)
            self.assertEqual(s1.content, s2.content)
            self.assertEqual(s1.depth, s2.depth)
