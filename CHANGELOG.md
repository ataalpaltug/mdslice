# Changelog

## [0.6.0] - 2026-12-10

The parser remains independent of external runtime libraries. The flat section list, enum comparisons, raw block content, and original line-iterator import remain available. The new `from_lines` name aliases `parse_lines`.

### Added

- Look up headings and extract exact Markdown by anchor, including duplicate headings, child sections, original line endings, and trailing whitespace. The CLI supports `--section ANCHOR`.
- Walk sections and list items recursively in source order with parent information. Extract tasks from lists inside quotes.
- Locate individual links, checkboxes and list items with original source coordinates and the owning heading anchor.
- Resolve local file links, image paths and Markdown fragments on demand, including explicit HTML anchors and file-relative paths.
- Read fenced and indented code through typed `CodeSection.body`, `info`, and `language` fields.
- Give headings inside quotes and list items GitHub anchors, and include them with `heading_tree(nested=True)`.
- Read the first number of an ordered list from `ListSection.start`, and inline node kinds from the `InlineKind` enum.
- Locate images with `located_images()`.

### Parser changes

| Input | Through 0.5.0 | 0.6.0 |
| --- | --- | --- |
| A list item with an indented continuation and a second item | List, paragraph, list | One list with two items |
| A table with an alignment row and no outer pipes | Paragraph | Table with headers, rows and alignments |
| One pipe-delimited line without a delimiter row | Table | Paragraph |
| `#hashtag` and `## Title ###` | Heading and heading titled `Title ###` | Paragraph and heading titled `Title` |
| `***` between paragraphs | Paragraph | Thematic break |
| Four-space-indented text after a blank line | Paragraph | Code |
| A quoted paragraph followed by a lazy continuation | Quote then paragraph | One quote with paragraph content |
| HTML comments and details blocks | Paragraph text | Comment and HTML sections, optionally omitted |
| Image followed by other text in the same paragraph | Could be classified as an image section | Paragraph with inline image nodes |

Parsed sections and JSON now include inclusive source ranges. Consumers can use typed list, table, and recursive quote sections, including GitHub alerts. A heading tree exposes anchors and directly owned content. Inline nodes distinguish literal code from links, images and emphasis. File and iterable entry points buffer source lines per document.

Nested task extraction includes child checkboxes in document order. Multiline reference definitions, hard line breaks, GFM strikethrough and extended autolinks are recognized. Raw HTML headings share anchor numbering with Markdown headings. HTML block start conditions follow CommonMark 0.31.2, and link destinations are percent-encoded like its reference renderer. Shortcut references are recognized before an unclosed or invalid label, and autolinks may appear inside link text. Markdown inside details blocks is parsed, including headings for the outline. Quotes and list items nested deeper than 100 levels keep their remaining content as one paragraph. Frontmatter still accepts a leading metadata mapping, while a pair of thematic breaks retains its Markdown meaning.

The regression cases are adapted from John MacFarlane’s [CommonMark 0.31.2](https://spec.commonmark.org/0.31.2/) and [GFM 0.29](https://github.github.com/gfm/), published under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## [0.5.0]

- Added package-level `parse_lines` alongside `from_text`. The `mdslice.parser.parse_lines` import from 0.2.0 continues to work. Iterables can contain lines with or without terminators.
- Added literal document and heading searches, task/link/image queries, list ordering metadata, and support for frontmatter sequences.
- Added CLI standard input, JSON output, help and version reporting. Invalid objects passed to `add_section` raise `TypeError`. Unclosed frontmatter reports line 1.

## [0.4.0] - 2026-04-10

### Added
- Structured parser warnings with `ParseWarning` and `WarningType`
- Frontmatter support
- Transformation/export helpers: `to_json()`
- CI Workflow for focused tests and linting
- Reliable package exports - `from_text`, `MarkdownDocument`
- Initial parser/model test suite

## [0.2.0] - 2025-12-26

### Added
- Initial parser and model foundations
