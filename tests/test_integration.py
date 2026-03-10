from pathlib import Path
import shutil

import pytest

from examcram.layout.compiler import compile_tex


@pytest.mark.skipif(shutil.which("tectonic") is None, reason="tectonic not installed")
def test_compile_minimal_tex(tmp_path: Path):
    tex = tmp_path / "sample.tex"
    tex.write_text(
        """\\documentclass{article}
\\begin{document}
Hello
\\end{document}
""",
        encoding="utf-8",
    )
    pdf = compile_tex(tex, tmp_path)
    assert pdf.exists()
