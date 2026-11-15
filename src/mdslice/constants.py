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
    r"^ {0,3}</?(?:address|article|aside|base|blockquote|body|caption|center|col|colgroup|dd|details|dialog|"
    r"dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|"
    r"iframe|legend|li|link|main|menu|nav|ol|p|pre|script|section|style|summary|table|tbody|td|textarea|"
    r"tfoot|th|thead|title|tr|ul)(?=[\s/>]|$)",
    re.I,
)
COMPLETE_TAG = re.compile(r"""^ {0,3}</?[A-Za-z][\w-]*(?:\s+[^\s<>]+)*\s*/?>[ \t]*$""")
COMMENT = re.compile(r"^ {0,3}<!--")
CELL_DELIMITER = re.compile(r":?-+:?")

DEPTH = "depth"
