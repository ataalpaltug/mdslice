# Changelog

## [1.0.0] - 2026-12-10

Follow-up to the md2codebeamer review of 0.6.0. The public API follows semantic versioning from this release.

### Added

- Give headings inside quotes and list items GitHub anchors and duplicate numbering. `heading_tree(nested=True)` and `heading_by_anchor` include them.
- Check local image paths in `resolve_local_links`, or pass `images=False` to check links only. Locate images with `located_images()`; `LocatedLink.kind` tells links and images apart.
- Read the first number of an ordered list from `ListSection.start`.
- Read inline node kinds from the `InlineKind` enum. Members compare equal to the previous strings and serialize as them.

### Changed

- Markdown inside `<details>` is parsed, including headings for the outline, so a details element is now several sections. An HTML block that closes the outermost `<details>` ends on that line. `drop_details` omits the element through its matching `</details>`, ignores tags inside code and keeps an unclosed element.
- HTML block start conditions follow CommonMark 0.31.2, and link destinations are percent-encoded like its reference renderer.
- Quotes and list items nested deeper than 100 levels keep their remaining content as one paragraph.

### Fixed

- A list item after a quote, such as `3. Step` or an empty `-`, starts a new list.
- Lazy lines join a quote or list item only while a paragraph is open, not after a code fence, HTML block, table or indented code.
- A table can start directly after a paragraph line, and ends at any list item or indented code.
- Shortcut references are recognized before an unclosed or invalid label, and autolinks may appear inside link text.
- Inline link and bracket scanning runs in linear time.

## [0.6.0] - 2026-12-10

The parser remains independent of external runtime libraries. The flat section list, enum comparisons, raw block content, and original line-iterator import remain available. The new `from_lines` name aliases `parse_lines`.

### Added

- Look up headings and extract exact Markdown by anchor, including duplicate headings, child sections, original line endings, and trailing whitespace. The CLI supports `--section ANCHOR`.
- Walk sections and list items recursively in source order with parent information. Extract tasks from lists inside quotes.
- Locate individual links, checkboxes and list items with original source coordinates and the owning heading anchor.
- Resolve local file links and Markdown fragments on demand, including explicit HTML anchors and file-relative paths.
- Read fenced and indented code through typed `CodeSection.body`, `info`, and `language` fields.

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

Nested task extraction includes child checkboxes in document order. Multiline reference definitions, hard line breaks, GFM strikethrough and extended autolinks are recognized. Link destinations use URI percent encoding. Raw HTML headings share anchor numbering with Markdown headings. Frontmatter still accepts a leading metadata mapping, while a pair of thematic breaks retains its Markdown meaning.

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
