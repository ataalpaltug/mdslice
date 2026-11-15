# Changelog

## Unreleased

The parser remains independent of external runtime libraries. The flat section list, enum comparisons, raw block content, and original line-iterator import remain available. The new `from_lines` name aliases `parse_lines`. Use the minor release number for these changes to pre-1.0 parser output. Patch releases are reserved for compatible fixes.

| Input | Through 0.5.0 | Unreleased |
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
