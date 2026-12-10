# mdslice

`mdslice` is a lightweight Python package for slicing, parsing, and manipulating Markdown files. It parses Markdown content into a structured object model, allowing you to easily access headers, paragraphs, code blocks, and other elements.

The parser uses only the Python standard library and supports Python 3.8 and later.

## Features

- **Structured Parsing**: Converts Markdown into a `MarkdownDocument` composed of `ParsedSection` objects.
- **Section Categorization**: Identifies various Markdown elements like headers, code blocks, lists, tables, images, and quotes.
- **Flexible Input**: Parse from files or directly from strings.
- **Export to Dictionary**: Convert parsed documents to a dictionary format for easy JSON serialization.

## Installation

You can install `mdslice` using `pip`:

```bash
pip install mdslice
```

Or using `uv`:

```bash
uv add mdslice
```

## Quick Start

### Parsing a Markdown File

```python
from pathlib import Path
from mdslice import parse_markdown_file

# Parse a file
doc = parse_markdown_file(Path("README.md"))

# Iterate through sections
for section in doc.sections:
    print(f"Type: {section.type.name}, Content: {section.content[:50]}...")
```

### Parsing Markdown Text

```python
from mdslice import from_text

md_text = """
# My Title
This is a paragraph.

\```python
print("Hello World")
\```
"""

doc = from_text(md_text)

# Access headers
headers = doc.headers()
for header in headers:
    print(f"Header (Level {header.depth}): {header.content}")
```

## Advanced Usage

### Filtering Headers by Depth

```python
# Get only H1 and H2 headers
top_headers = doc.headers(min_depth=1, max_depth=2)
```

### Finding a Specific Section

```python
from mdslice import SectionType

# Find the first Python code block
python_block = doc.find(lambda s: s.type == SectionType.CODE and s.meta.get("lang") == "python")

if python_block:
    print(f"Found code:\n{python_block.content}")
```

### Converting to Dictionary

```python
import json

doc_dict = doc.to_dict()
print(json.dumps(doc_dict, indent=2))
```

### Extracting Tasks, Links, and Images

```python
doc = from_text(
    "- [x] Ship release\n"
    "- [ ] Write blog post [see notes](https://example.com/notes)\n"
    "![diagram](arch.png)\n"
)

doc.tasks()   # [{"checked": True, "text": "Ship release"}, {"checked": False, "text": "..."}]
doc.links()   # [{"text": "see notes", "url": "https://example.com/notes"}]
doc.images()  # [{"alt": "diagram", "url": "arch.png"}]
```

### Parsing an Iterable of Lines

```python
from mdslice import parse_lines

# Each item is one line. File handles and text.splitlines() are both supported.
with open("README.md", encoding="utf-8") as fh:
    doc = parse_lines(fh)
```

The package exports `from_text(text)`, `parse_lines(lines)`, and its alias `from_lines(lines)`. The original `from mdslice.parser import parse_lines` import remains supported. Line iterators are consumed once. The parser buffers the numbered lines of each document.

### Exporting requirements

```python
from mdslice import ListSection, QuoteSection, TableSection, from_text

doc = from_text(
    "# Inputs\n\n"
    "Signal | Direction\n:--|--:\nReset | Input\n\n"
    "- Verify reset\n  1. Check the pin\n\n"
    "> [!WARNING]\n> Disconnect power first."
)
for block in doc:
    print(block.start_line, block.end_line)  # 1-based, inclusive
    if isinstance(block, TableSection):
        print(block.headers, block.rows, block.align)
    elif isinstance(block, ListSection):
        for item in block.items:
            print(item.level, item.ordered, item.text)
    elif isinstance(block, QuoteSection):
        print(block.kind, [child.content for child in block.children])

root = doc.heading_tree()[0]
print(root.anchor, root.sections, root.children)
```

Source ranges include syntax lines such as fences, frontmatter delimiters and Setext underlines. Manually constructed sections can omit positions. Table cells contain Markdown text with escaped pipes decoded. Alignment is `left`, `center`, `right`, or `None` per column. List items appear in source order with zero-based nesting levels. `ListSection.start` holds the number of the first item of an ordered list and `None` for bullet lists. Each quote retains its original Markdown and provides parsed children with absolute source positions.

The parser preserves HTML blocks and comments by default. Markdown inside `<details>` is parsed like any other content, so its headings, links and tasks are found. An HTML block that closes the outermost `<details>` element ends on that line, so Markdown that directly follows `</details>` is parsed too. Pass `drop_comments=True` or `drop_details=True` to any parsing entry point to omit comment blocks, or everything from `<details>` through its matching `</details>`. Tags inside code are ignored, and an unclosed `<details>` element is kept.

Quotes and list items nested deeper than `mdslice.parser.MAX_NESTING` (100) levels keep their remaining content as one paragraph.

### Navigating headings and inline content

`heading_tree()` returns top-level heading nodes. Headings inside quotes and list items get anchors and count for duplicate numbering, like on GitHub; `heading_tree(nested=True)` also includes them as nodes. Each node has its heading, anchor, directly owned sections, and child headings. Raw HTML headings participate in the same outline and duplicate-anchor numbering as Markdown headings. Content preceding the first heading remains accessible through `doc.sections`. Anchors use lowercase heading text, retain Unicode letters, replace spaces with hyphens and disambiguate duplicate anchors with numeric suffixes.

`section.inlines` exposes nodes with `kind`, `text`, optional `url`, and `children`. `kind` is an `InlineKind`: `TEXT`, `LINK`, `IMAGE`, `CODE`, `EMPHASIS`, `STRONG`, `STRIKETHROUGH`, `HARDBREAK`, `ANCHOR` or `HTML`. Members compare equal to their lowercase string values and serialize as those strings. Link and image destinations are percent-encoded like the CommonMark reference renderer. Links and images in code spans, code blocks and comments are excluded from the document extractors. Reference links can use definitions elsewhere in the document, including labels, destinations and titles that span lines. HTML image tags contribute image nodes, and explicit HTML anchors carry their identifier in `text`.

### Extracting the original Markdown for a heading

`doc.heading_by_anchor("input-1")` returns the matching heading node, including headings inside quotes and list items. `doc.section_source("input-1")` returns its original Markdown through the start of the next heading of equal or lesser depth, including intervening whitespace. Only outline headings start a section, so anchors of headings inside quotes and list items return `None`. Both return `None` for an unknown anchor. Exact slicing uses the original parsed document, including any HTML hidden by parse filters. File and text inputs retain line endings and the final newline. For stripped line iterators, mdslice inserts a newline between adjacent items.

### Traversing and locating content

`doc.walk()` yields entries with `node` and `parent` in source order, visiting each container before its contents. Nodes can be sections or list items. Use `walk(recursive=False)` for top-level entries. `of_type(kind)` keeps its top-level behavior, and `of_type(kind, recursive=True)` includes nested sections. A list exposes flattened `items` and immediate `direct_items`. Each item exposes its `blocks` in document order.

`located_links()`, `located_images()`, `located_tasks()`, and `located_items()` yield parsed occurrences with a source span and owning outline anchor (`None` before the first heading). Lines and columns are one-based; the end column is exclusive. Columns count Unicode characters, so a tab occupies one source column. Link and image spans cover their syntax (`LocatedLink.kind` tells them apart), task spans cover the three-character checkbox, and item spans extend from the list marker through the item's last content line.

```python
from mdslice import from_text

doc = from_text("# Inputs\n\n> - [ ] Check [reset](pins.md#reset)")
link = next(doc.located_links())
print(link.heading, link.span.start_line, link.span.start_column)  # inputs 3 15
```

### Checking local links

```python
from pathlib import Path
from mdslice import LinkStatus, parse_markdown_file

doc = parse_markdown_file(Path("requirements/inputs.md"))
for result in doc.resolve_local_links(root=Path(".")):
    if result.status != LinkStatus.OK:
        print(result.link.span.start_line, result.link.url, result.status.value)
```

Resolution runs only when requested. Markdown image paths are checked along with links, in source order; pass `images=False` to check links only. HTML `<img>` tags are not checked. Relative paths use the source file's directory or an explicit `base_dir`. Leading-slash paths use the supplied `root`. Same-document fragments also work on in-memory text. Markdown fragments match generated heading anchors or explicit HTML anchors. Results distinguish missing files and anchors, missing base or root directories, invalid targets, unreadable documents, and unchecked fragments on other file types. External URLs are skipped.

### Reading code blocks

`CodeSection.body` exposes the code without fence lines or block indentation. Body lines are joined with LF, with no additional terminal newline. `info` holds the trimmed opening fence info string and `language` its first word. Indented code uses an empty info string and `None` for the language. The existing `content` and `meta` fields remain available, including fence syntax in `content`.

## Command Line

Installing `mdslice` also provides a console command:

```bash
# Print one section per line
mdslice README.md

# Extract a section by its heading anchor
mdslice README.md --section installation

# Emit the parsed document as JSON
mdslice README.md --json

# Read Markdown from standard input
cat README.md | mdslice -

mdslice README.md --json --drop-comments --drop-details

mdslice --version
mdslice --help
```

## Models

### `MarkdownDocument`
The main container for a parsed Markdown file.
- `sections`: List of `ParsedSection` objects.
- `path`: Optional `Path` to the source file.
- `headers(min_depth, max_depth)`: Returns a filtered list of header sections.
- `find(predicate)`: Finds the first section matching the predicate.
- `filter(predicate)`: Returns all sections matching the predicate.
- `of_type(section_type)`: Returns all sections of a given `SectionType` (equivalent to `doc[section_type]`).
- `search(pattern, flags, literal=False)`: Returns all sections whose content matches a regex. Pass `literal=True` to match `pattern` as plain text (useful when it contains regex metacharacters, e.g. `C++`).
- `get_header_section(title, flags, literal=False)`: Returns a sub-document from the matched header to the next same-or-higher-level header, or `None` if no header matches. `literal=True` matches `title` as plain text.
- `map_sections(mapper)`: Returns a new document with each section transformed (warnings are preserved).
- `frontmatter()`: Parses a leading, delimited YAML mapping (`INFO`) into a dict. A leading `---` without a metadata key follows the Markdown thematic-break rules. Supports `key: value` pairs, inline lists (`tags: [a, b]`), and block sequences (`- item` lines under a key). This is a minimal, zero-dependency parser: every scalar is returned as a `str` (no int/bool coercion) and nested mappings are not supported.
- `tasks()`: Returns task-list items as `{"checked": bool, "text": str}` dicts (e.g. from `- [x] done` / `- [ ] todo`).
- `links()`: Returns inline Markdown links as `{"text": str, "url": str}` dicts (images excluded).
- `images()`: Returns inline images as `{"alt": str, "url": str}` dicts.
- `plain_markdown()`: Reconstructs Markdown text from the parsed sections.
- `to_dict()`: Converts the document to a serializable dictionary.
- `to_json(indent)`: Serializes the document to a JSON string.

### `ParsedSection`
Represents a single element in the Markdown document.
- `type`: A `SectionType` enum value.
- `content`: The raw text content of the section.
- `depth`: The header level (1-6) for headers, 0 otherwise.
- `meta`: Dictionary containing metadata (e.g., `lang` for code blocks).
- `start_line`, `end_line`: The 1-based, inclusive source range, or `None` for manually constructed sections.
- `inlines`: Parsed inline nodes (`Inline`, with an `InlineKind`).

Parsed blocks use typed subclasses of `ParsedSection`:
- `CodeSection`: `body`, `info`, `language`.
- `TableSection`: `headers`, `rows`, `align`.
- `ListSection`: `items` (flattened `ListItem`s with `level`, `ordered`, `text`, `blocks`), `direct_items`, `start`.
- `QuoteSection`: `children`, and `kind` for GitHub alerts (`NOTE`, `TIP`, `IMPORTANT`, `WARNING`, `CAUTION`).

### `SectionType`
An enum representing the type of section:
- `HEADER`
- `PARAGRAPH`
- `CODE`
- `LIST`
- `TABLE`
- `IMAGE`
- `QUOTE`
- `THEMATIC_BREAK`
- `HTML`
- `COMMENT`
- `INFO`
- `NONE`

## Development

`mdslice` uses `uv` for dependency management and `nox` for multi-version testing.

## License

MIT
