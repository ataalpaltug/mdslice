"""Patterns for the block parser. Indentation is significant for block markers."""

import re

ATX = re.compile(r"^ {0,3}(#{1,6})(?=[ \t]|$)(.*)$")
SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
FENCE = re.compile(r"^ {0,3}(`{3,}(?!`)[^`]*|~{3,}.*)$")
FENCE_PARTS = re.compile(r"(`+|~+)(.*)")
BREAK = re.compile(r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
QUOTE = re.compile(r"^ {0,3}>[ \t]?(.*)$")
ITEM = re.compile(r"^( {0,3})([*+-]|\d{1,9}[.)])(?:([ \t]+)(.*)|$)")
INDENTED = re.compile(r"^(?: {4}| {0,3}\t)")
HTML_BLOCK = re.compile(
    # CommonMark 0.31.2 start conditions 1 (raw text elements, opening tag only) and 6 (block elements).
    r"^ {0,3}(?:<(?:pre|script|style|textarea)(?=[ \t>]|$)|</?(?:address|article|aside|base|basefont|blockquote|body|"
    r"caption|center|col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|"
    r"frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|"
    r"p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)(?=[ \t>]|/>|$))",
    re.I,
)
COMPLETE_TAG = re.compile(r"""^ {0,3}</?[A-Za-z][\w-]*(?:\s+[^\s<>]+)*\s*/?>[ \t]*$""")
COMMENT = re.compile(r"^ {0,3}<!--")
CELL_DELIMITER = re.compile(r":?-+:?")

DEPTH = "depth"
