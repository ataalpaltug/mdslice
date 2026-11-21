from __future__ import annotations

import argparse
import sys
from io import StringIO
from pathlib import Path
from typing import List, Optional, Union

from .models import MarkdownDocument
from .parser import parse_lines


def parse_markdown_file(
    file_path: Path, *, drop_comments: bool = False, drop_details: bool = False
) -> MarkdownDocument:
    """
    Parses a markdown file into a MarkdownDocument object.

    This function takes the path to a markdown file, validates it, reads its
    content, and processes it to create a `MarkdownDocument` object. The parsed
    document will have its associated file path added for reference.

    :param file_path: Path to the markdown file to be parsed.
    :type file_path: Path
    :return: Parsed markdown document.
    :rtype: MarkdownDocument
    """
    file_path = check_path(file_path)
    with open(file_path, "r", encoding="utf-8", newline="") as fid:
        md_doc = parse_lines(fid, drop_comments=drop_comments, drop_details=drop_details)
    md_doc.add_path(file_path)
    return md_doc


def from_text(text: str, *, drop_comments: bool = False, drop_details: bool = False) -> MarkdownDocument:
    """
    Parse the given text into a MarkdownDocument.

    This function takes a string input, splits it into lines while maintaining
    line endings, and then processes those lines to generate a `MarkdownDocument`
    object, which represents the parsed structure of the input Markdown text.

    :param text: The text content to be processed. It is expected to be a string
        containing Markdown content.
    :return: A `MarkdownDocument` object representing the structured form of the
        input Markdown text.
    """
    lines = StringIO(text, newline="")
    return parse_lines(lines, drop_comments=drop_comments, drop_details=drop_details)


def _build_arg_parser() -> argparse.ArgumentParser:
    from . import __version__

    parser = argparse.ArgumentParser(
        prog="mdslice",
        description="Slice, parse, and inspect Markdown documents.",
    )
    parser.add_argument(
        "file",
        help="Path to a Markdown file, or '-' to read from standard input.",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--section", metavar="ANCHOR", help="Write the original Markdown for this heading anchor.")
    output.add_argument(
        "--json",
        action="store_true",
        help="Emit the parsed document as JSON instead of one section per line.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s {}".format(__version__),
    )
    parser.add_argument("--drop-comments", action="store_true", help="Omit HTML comment blocks.")
    parser.add_argument("--drop-details", action="store_true", help="Omit complete HTML details blocks.")
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    if args.section is not None and (args.drop_comments or args.drop_details):
        parser.error("--section emits original source and cannot be combined with HTML filters")

    if args.file == "-":
        if args.section is not None and hasattr(sys.stdin, "buffer"):
            doc = from_text(sys.stdin.buffer.read().decode("utf-8"))
        else:
            doc = parse_lines(sys.stdin, drop_comments=args.drop_comments, drop_details=args.drop_details)
    else:
        try:
            doc = parse_markdown_file(Path(args.file), drop_comments=args.drop_comments, drop_details=args.drop_details)
        except FileNotFoundError:
            print(f"Error: file not found: {args.file}", file=sys.stderr)
            sys.exit(1)
        except IsADirectoryError:
            print(f"Error: not a file: {args.file}", file=sys.stderr)
            sys.exit(1)

    if args.section is not None:
        source = doc.section_source(args.section)
        if source is None:
            parser.exit(1, f"Error: unknown heading anchor: {args.section}\n")
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(source.encode("utf-8"))
        else:
            sys.stdout.write(source)
    elif args.json:
        print(doc.to_json())
    else:
        for sec in doc.sections:
            print(sec)


def check_path(file_path: Union[Path, str]) -> Path:
    """
    Checks the validity of a given file path. Converts the input to a Path object
    if it is provided as a string. Verifies that the file path exists.

    :param file_path: The file path to check. It can be a string or a Path object.
    :type file_path: Union[Path, str]
    :raises FileNotFoundError: If the provided file path does not exist.
    :raises IsADirectoryError: If the provided file path points to a directory.
    :return: The input file path converted to a Path object.
    :rtype: Path
    """
    if not isinstance(file_path, Path):
        file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(file_path)
    if file_path.is_dir():
        raise IsADirectoryError(file_path)
    return file_path
