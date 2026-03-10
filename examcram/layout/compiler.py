"""TeX compilation wrapper."""

from __future__ import annotations

from pathlib import Path
import subprocess

from examcram.utils.tectonic import ensure_tectonic


class CompileError(RuntimeError):
    pass


def _clean_error(stderr: str) -> str:
    lines = stderr.splitlines()
    for idx, line in enumerate(lines):
        if line.lstrip().startswith("!"):
            start = max(0, idx - 2)
            end = min(len(lines), idx + 5)
            return "\n".join(lines[start:end])
    return "\n".join(lines[-30:])


def compile_tex(tex_path: Path, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    tectonic = ensure_tectonic()
    result = subprocess.run(
        [str(tectonic), "--outdir", str(output_dir), str(tex_path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise CompileError(_clean_error(result.stderr))
    return output_dir / tex_path.with_suffix(".pdf").name
