"""Run against each installed release distribution in an isolated environment."""

import subprocess
from importlib.metadata import version

import mdslice


def main() -> None:
    installed = version("mdslice")
    assert mdslice.__version__ == installed, (mdslice.__version__, installed)

    doc = mdslice.from_text("# Release\n\n- [x] Build package\n")
    assert [header.content for header in doc.headers()] == ["Release"]
    assert doc.tasks() == [{"checked": True, "text": "Build package"}]

    output = subprocess.check_output(["mdslice", "--version"], text=True)
    assert output.strip() == f"mdslice {installed}", output


if __name__ == "__main__":
    main()
