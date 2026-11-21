import pytest

from mdslice import from_lines, from_text, parse_markdown_file
from mdslice.main import main


def test_exact_duplicate_heading_slice(tmp_path, capsysbinary):
    selected = "Input  \r\n=====\r\n\r\n\r\nchild text  \n### Sub\r\nlast\r\n\r\n"
    text = "# Input\n\nfirst\n\n" + selected + "# Next\nno final newline"
    path = tmp_path / "input.md"
    path.write_bytes(text.encode())
    for doc in (from_text(text), parse_markdown_file(path), from_lines(iter(text.splitlines(True)))):
        assert doc.section_source("input-1") == selected
        assert doc.heading_by_anchor("input-1").heading.start_line == 5
        assert doc.section_source("next") == "# Next\nno final newline"
        assert doc.section_source("absent") is None
    main([str(path), "--section", "input-1"])
    assert capsysbinary.readouterr().out == selected.encode()
    with pytest.raises(SystemExit) as ex:
        main([str(path), "--section", "absent"])
    assert ex.value.code == 1


def test_inline_html_headings_and_stripped_iterable():
    doc = from_lines(["<h2>A</h2><h2>B</h2>", "", "body"])
    assert doc.section_source("a") == "<h2>A</h2>"
    assert doc.section_source("b") == "<h2>B</h2>\n\nbody"


def test_cli_stdin_preserves_original_utf8_and_line_endings():
    import subprocess
    import sys

    raw = "# Title\r\nbody\u2028text\rend".encode()
    cmd = [sys.executable, "-c", "from mdslice import main; main()", "-", "--section", "title"]
    proc = subprocess.run(cmd, input=raw, stdout=subprocess.PIPE, check=True)
    assert proc.stdout == raw
