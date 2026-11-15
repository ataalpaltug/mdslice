from __future__ import annotations

import json
import unittest

from mdslice import MarkdownDocument, ParsedSection, SectionType, from_text, parse_lines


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

    def test_search_literal_escapes_metacharacters(self):
        doc = from_text("# Using C++\n\nUsing C\n")
        # Literal matching requires both plus signs.
        results = doc.search("C++", literal=True)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].content, "Using C++")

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
        self.assertIsNone(result)

    def test_get_header_section_literal_title(self):
        doc = from_text("# Using C\n\n# Using C++\n\nPara\n\n# Other\n\nOther para\n")
        sub = doc.get_header_section("C++", literal=True)
        self.assertIsNotNone(sub)
        self.assertEqual(sub[0].content, "Using C++")
        contents = [s.content for s in sub.sections]
        self.assertIn("Para", contents)
        self.assertNotIn("Other", contents)

    # --- add_section validation ---

    def test_add_section_rejects_non_section(self):
        doc = MarkdownDocument()
        with self.assertRaises(TypeError):
            doc.add_section("not a section")
        self.assertEqual(len(doc), 0)

    def test_parse_lines_preserves_line_boundaries(self):
        for ending in ("", "\n", "\r\n", "\r"):
            with self.subTest(ending=ending):
                lines = (line + ending for line in ["# Title", "first", "second"])
                doc = parse_lines(lines)
                self.assertEqual(doc[0].type, SectionType.HEADER)
                self.assertEqual(doc[1].content, "first\nsecond")

    # --- filter (#14) ---

    def test_filter_returns_all_matches(self):
        doc = from_text("# H1\n## H2\n### H3\n")
        result = doc.filter(lambda s: s.type == SectionType.HEADER)
        self.assertEqual(len(result), 3)
        self.assertTrue(all(s.type == SectionType.HEADER for s in result))

    def test_filter_no_match_returns_empty_list(self):
        doc = from_text("# H1\n\nPara\n")
        self.assertEqual(doc.filter(lambda s: s.type == SectionType.CODE), [])

    # --- map_sections preserves warnings (#16) ---

    def test_map_sections_preserves_warnings(self):
        doc = from_text("---\ntitle: Hello\n")  # unclosed frontmatter
        self.assertEqual(len(doc.warnings), 1)
        mapped = doc.map_sections(lambda s: s)
        self.assertEqual(len(mapped.warnings), 1)
        self.assertEqual(mapped.warnings[0].type, doc.warnings[0].type)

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

    def test_plain_markdown_preserves_code_fence_language(self):
        # #9: lang is stored in the fence line in content, so round-trip is lossless
        doc1 = from_text("```python\nprint('hi')\n```\n")
        doc2 = from_text(doc1.plain_markdown())
        self.assertEqual(doc1[0].meta, {"lang": "python"})
        self.assertEqual(doc2[0].meta, {"lang": "python"})
        self.assertEqual(doc1[0].content, doc2[0].content)

    # --- list ordering (#8) ---

    def test_unordered_list_meta(self):
        doc = from_text("- alpha\n- beta\n- gamma\n")
        lst = doc[SectionType.LIST][0]
        self.assertIsNotNone(lst.meta)
        self.assertEqual(lst.meta["ordered"], False)

    def test_ordered_list_meta(self):
        doc = from_text("1. first\n2. second\n3. third\n")
        lst = doc[SectionType.LIST][0]
        self.assertIsNotNone(lst.meta)
        self.assertEqual(lst.meta["ordered"], True)

    def test_mixed_list_types_produce_separate_sections(self):
        doc = from_text("- unordered\n1. ordered\n")
        lists = doc[SectionType.LIST]
        self.assertEqual(len(lists), 2)
        self.assertEqual(lists[0].meta["ordered"], False)
        self.assertEqual(lists[1].meta["ordered"], True)

    # --- frontmatter multi-value (#10) ---

    def test_frontmatter_inline_list(self):
        doc = from_text("---\ntags: [python, markdown, parsing]\n---\n\n# H\n")
        fm = doc.frontmatter()
        self.assertEqual(fm["tags"], ["python", "markdown", "parsing"])

    def test_frontmatter_block_sequence(self):
        doc = from_text("---\ntitle: Hello\ntags:\n- python\n- markdown\n---\n\n# H\n")
        fm = doc.frontmatter()
        self.assertEqual(fm["title"], "Hello")
        self.assertEqual(fm["tags"], ["python", "markdown"])

    # --- tasks (#11) ---

    def test_tasks_checked_and_unchecked(self):
        doc = from_text("- [x] Write tests\n- [ ] Ship feature\n- [ ] Update docs\n")
        tasks = doc.tasks()
        self.assertEqual(len(tasks), 3)
        self.assertTrue(tasks[0]["checked"])
        self.assertEqual(tasks[0]["text"], "Write tests")
        self.assertFalse(tasks[1]["checked"])
        self.assertFalse(tasks[2]["checked"])

    def test_tasks_uppercase_x(self):
        doc = from_text("- [X] Done task\n")
        tasks = doc.tasks()
        self.assertEqual(len(tasks), 1)
        self.assertTrue(tasks[0]["checked"])

    def test_tasks_empty_when_no_task_items(self):
        doc = from_text("- plain item\n- another item\n")
        self.assertEqual(doc.tasks(), [])

    # --- links (#12) ---

    def test_links_extraction(self):
        doc = from_text("See [the docs](https://example.com/docs) for more.\n")
        links = doc.links()
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["text"], "the docs")
        self.assertEqual(links[0]["url"], "https://example.com/docs")

    def test_links_multiple(self):
        doc = from_text("[Home](/) and [About](/about) are linked here.\n")
        links = doc.links()
        self.assertEqual(len(links), 2)
        self.assertEqual(links[0]["text"], "Home")
        self.assertEqual(links[1]["text"], "About")

    def test_links_excludes_images(self):
        doc = from_text("![logo](logo.png) and [click here](page.html)\n")
        links = doc.links()
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["text"], "click here")

    def test_links_empty_when_none(self):
        doc = from_text("# Just a header\n\nPlain paragraph.\n")
        self.assertEqual(doc.links(), [])

    # --- images (#13) ---

    def test_images_standalone_section(self):
        doc = from_text("![alt text](photo.jpg)\n")
        images = doc.images()
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0]["alt"], "alt text")
        self.assertEqual(images[0]["url"], "photo.jpg")

    def test_images_inline_in_paragraph(self):
        doc = from_text("Before ![inline](img.png) after.\n")
        images = doc.images()
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0]["alt"], "inline")
        self.assertEqual(images[0]["url"], "img.png")

    def test_images_finds_all_across_sections(self):
        doc = from_text("![standalone](a.png)\n\nSome text ![inline](b.png) here.\n")
        images = doc.images()
        urls = [img["url"] for img in images]
        self.assertIn("a.png", urls)
        self.assertIn("b.png", urls)
