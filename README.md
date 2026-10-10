# mdslice

`mdslice` is a lightweight Python package for slicing, parsing, and manipulating Markdown files. It parses Markdown content into a structured object model, allowing you to easily access headers, paragraphs, code blocks, and other elements.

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

### Parsing a Stream of Lines

```python
from mdslice import parse_lines

# Each item is one line. File handles and text.splitlines() are both supported.
with open("README.md", encoding="utf-8") as fh:
    doc = parse_lines(fh)
```

## Command Line

Installing `mdslice` also provides a console command:

```bash
# Print one section per line
mdslice README.md

# Emit the parsed document as JSON
mdslice README.md --json

# Read Markdown from standard input
cat README.md | mdslice -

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
- `frontmatter()`: Parses the leading YAML frontmatter (`INFO`) section into a dict. Supports `key: value` pairs, inline lists (`tags: [a, b]`), and block sequences (`- item` lines under a key). This is a minimal, zero-dependency parser: every scalar is returned as a `str` (no int/bool coercion) and nested mappings are not supported.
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

### `SectionType`
An enum representing the type of section:
- `HEADER`
- `PARAGRAPH`
- `CODE`
- `LIST`
- `TABLE`
- `IMAGE`
- `QUOTE`
- `INFO`
- `NONE`

## Development

`mdslice` uses `uv` for dependency management and `nox` for multi-version testing.

## License

MIT
