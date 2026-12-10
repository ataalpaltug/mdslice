import json
import time

import pytest

from mdslice import QuoteSection, from_text
from mdslice.parser import MAX_NESTING


@pytest.mark.parametrize(
    "text",
    [">" * 2000 + " x\n", "".join("  " * i + "- x\n" for i in range(1000)), "> - " * 600 + "x\n"],
    ids=["quotes", "lists", "mixed"],
)
def test_deep_nesting_does_not_exhaust_the_stack(text):
    doc = from_text(text)
    json.loads(doc.to_json())
    list(doc.walk())
    doc.tasks()
    doc.links()
    list(doc.located_links())
    list(doc.located_items())


def test_content_past_the_nesting_limit_becomes_a_paragraph():
    node = from_text(">" * (MAX_NESTING + 5) + " deep\n").sections[0]
    depth = 1
    while isinstance(node, QuoteSection) and isinstance(node.children[0], QuoteSection):
        node = node.children[0]
        depth += 1
    assert depth == MAX_NESTING
    assert node.children[0].content == ">" * 5 + " deep"


@pytest.mark.parametrize(
    "text",
    ["[" * 5000 + "a" + "]" * 5000 + "(u)", "[a](<" * 5000, "[a](b" * 5000, "[" * 20000, '[a](b "' * 3000],
    ids=["nested-brackets", "pointy-destinations", "open-destinations", "open-brackets", "open-titles"],
)
def test_inline_link_scanning_stays_fast(text):
    start = time.perf_counter()
    from_text(text).sections[0].inlines
    assert time.perf_counter() - start < 2
