from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mdslice import __version__
from mdslice.main import main


class TestCli(unittest.TestCase):
    def _write_temp_md(self, tmp_dir: str, name: str, content: str) -> Path:
        md_path = Path(tmp_dir) / name
        md_path.write_text(content, encoding="utf-8")
        return md_path

    def test_default_output_lists_sections(self):
        with TemporaryDirectory() as td:
            md_path = self._write_temp_md(td, "doc.md", "# Title\n\nPara\n")
            out = io.StringIO()
            with redirect_stdout(out):
                main([str(md_path)])
            text = out.getvalue()
            self.assertIn("<HEADER: 'Title'>", text)
            self.assertIn("<PARAGRAPH: 'Para'>", text)

    def test_json_flag_emits_json(self):
        with TemporaryDirectory() as td:
            md_path = self._write_temp_md(td, "doc.md", "# Title\n")
            out = io.StringIO()
            with redirect_stdout(out):
                main([str(md_path), "--json"])
            parsed = json.loads(out.getvalue())
            self.assertEqual(parsed["sections"][0]["type"], "HEADER")

    def test_reads_from_stdin(self):
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO("# From stdin\n")):
            with redirect_stdout(out):
                main(["-"])
        self.assertIn("<HEADER: 'From stdin'>", out.getvalue())

    def test_version_flag(self):
        out = io.StringIO()
        with self.assertRaises(SystemExit) as ctx:
            with redirect_stdout(out):
                main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn(__version__, out.getvalue())

    def test_help_flag_anywhere(self):
        # --help works even when it is not the first argument.
        out = io.StringIO()
        with self.assertRaises(SystemExit) as ctx:
            with redirect_stdout(out):
                main(["somefile.md", "--help"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("usage", out.getvalue().lower())

    def test_missing_file_exits_1(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as ctx:
            with redirect_stderr(err):
                main(["does_not_exist.md"])
        self.assertEqual(ctx.exception.code, 1)
        self.assertIn("file not found", err.getvalue())

    def test_directory_exits_1(self):
        with TemporaryDirectory() as td:
            err = io.StringIO()
            with self.assertRaises(SystemExit) as ctx:
                with redirect_stderr(err):
                    main([td])
            self.assertEqual(ctx.exception.code, 1)
            self.assertIn("not a file", err.getvalue())

    def test_no_args_exits_2(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as ctx:
            with redirect_stderr(err):
                main([])
        # argparse exits 2 on missing required argument.
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
