"""ExamCram CLI entrypoint."""

from __future__ import annotations

from pathlib import Path
import re

import typer

from examcram.config import load_config
from examcram.extract.content import ContentFile, sections_from_markdown, slugify
from examcram.extract.ingest import copy_images, parse_file, resolve_inputs
from examcram.extract.llm import extract as llm_extract
from examcram.layout.compiler import compile_tex
from examcram.layout.renderer import parse_content, render_tex
from examcram.utils.tectonic import TectonicError
from examcram.layout.compiler import CompileError

app = typer.Typer(help="Exam cheatsheet generation CLI")


def _output_dir(output: Path | None) -> Path:
    return output if output else Path("examcram-output")


def _check_unbalanced_dollars(text: str) -> list[int]:
    lines = text.splitlines()
    bad: list[int] = []
    for idx, line in enumerate(lines, start=1):
        if line.count("$") % 2 == 1 and "$$" not in line:
            bad.append(idx)
    return bad


def _pdf_page_count(pdf_path: Path) -> int | None:
    try:
        import fitz
    except Exception:
        return None
    doc = fitz.open(str(pdf_path))
    return doc.page_count


@app.command()
def extract(
    inputs: list[Path] = typer.Argument(...),
    prompt: Path | None = typer.Option(None, "--prompt"),
    section: str | None = typer.Option(None, "--section"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    output: Path = typer.Option(Path("examcram-output/CONTENT.md"), "--output"),
    glob: str | None = typer.Option(None, "--glob"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    cfg = load_config()
    provider_name = provider or cfg.api.provider
    model_name = model or cfg.api.model

    resolved = resolve_inputs(inputs, glob)
    if not resolved:
        raise typer.BadParameter("No supported input files found")

    if verbose:
        for path in resolved:
            typer.echo(f"- {path}")

    docs = [parse_file(p) for p in resolved]
    out_dir = output.parent
    images_dir = out_dir / "images"
    copy_images(docs, images_dir)

    typer.echo(f"Extracting content from {len(docs)} documents…")
    markdown = llm_extract(docs, prompt, section, provider_name, model_name)

    bad_lines = _check_unbalanced_dollars(markdown)
    if bad_lines:
        typer.echo(f"Warning: potential unbalanced $ delimiters on lines: {bad_lines}")

    content = ContentFile.load(output)
    source_names = [d.source.name for d in docs]
    if section:
        sec_id = slugify(section)
        if content.get_section(sec_id) is None:
            typer.echo(f'Warning: section "{section}" does not exist yet; creating new section.')
        content.upsert_section(sec_id, section, markdown, source_names)
        content.save(output)
        typer.echo(f'✓ Section "{section}" updated in {output}')
    else:
        new_sections = sections_from_markdown(markdown, source_names)
        content = ContentFile(new_sections)
        content.save(output)
        typer.echo(f"✓ {output} written ({len(new_sections)} sections)")


@app.command()
def layout(
    content_file: Path = typer.Argument(Path("examcram-output/CONTENT.md")),
    columns: int | None = typer.Option(None, "--columns"),
    orientation: str | None = typer.Option(None, "--orientation"),
    font_size: float | None = typer.Option(None, "--font-size"),
    code_style: str | None = typer.Option(None, "--code-style"),
    no_images: bool = typer.Option(False, "--no-images"),
    section_order: str | None = typer.Option(None, "--section-order"),
    output: Path = typer.Option(Path("examcram-output/sheet"), "--output"),
) -> None:
    cfg = load_config()
    options = {
        "columns": columns if columns is not None else cfg.layout.columns,
        "orientation": orientation if orientation else cfg.layout.orientation,
        "font_size": font_size if font_size is not None else cfg.layout.font_size,
        "code_style": code_style if code_style else cfg.layout.code_style,
        "no_images": no_images,
    }

    raw = content_file.read_text(encoding="utf-8")
    sections = parse_content(raw)
    if section_order:
        order = [x.strip() for x in section_order.split(",") if x.strip()]
        rank = {name.lower(): idx for idx, name in enumerate(order)}
        sections.sort(key=lambda s: rank.get(s.heading.lower(), len(order)))

    tex = render_tex(sections, options)
    output.parent.mkdir(parents=True, exist_ok=True)
    tex_path = output.with_suffix(".tex")
    tex_path.write_text(tex, encoding="utf-8")

    # Validate image references if enabled.
    if not no_images:
        missing: list[str] = []
        for line in raw.splitlines():
            m = re.match(r"^!\[.*\]\((.*?)\)\s*$", line.strip())
            if m:
                p = (content_file.parent / m.group(1)).resolve()
                if not p.exists():
                    missing.append(m.group(1))
        if missing:
            typer.echo(f"Warning: missing image files: {sorted(set(missing))}")

    try:
        pdf_path = compile_tex(tex_path, output.parent)
    except (CompileError, TectonicError) as exc:
        typer.echo(f"LaTeX compile failed: {exc}")
        raise typer.Exit(code=1)
    pages = _pdf_page_count(pdf_path)
    if pages is not None and pages > 2:
        typer.echo(
            f"Warning: content overflows to {pages} pages. Try --columns 7 or --font-size 4.5"
        )
    typer.echo(f"✓ PDF written to {pdf_path}")


@app.command()
def build(
    inputs: list[Path] = typer.Argument(...),
    prompt: Path | None = typer.Option(None, "--prompt"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    columns: int | None = typer.Option(None, "--columns"),
    orientation: str | None = typer.Option(None, "--orientation"),
    font_size: float | None = typer.Option(None, "--font-size"),
    code_style: str | None = typer.Option(None, "--code-style"),
    no_images: bool = typer.Option(False, "--no-images"),
    section_order: str | None = typer.Option(None, "--section-order"),
    output: Path = typer.Option(Path("examcram-output"), "--output"),
    glob: str | None = typer.Option(None, "--glob"),
) -> None:
    out_dir = _output_dir(output)
    content_path = out_dir / "CONTENT.md"
    sheet_base = out_dir / "sheet"

    extract(
        inputs=inputs,
        prompt=prompt,
        section=None,
        provider=provider,
        model=model,
        output=content_path,
        glob=glob,
        verbose=False,
    )
    layout(
        content_file=content_path,
        columns=columns,
        orientation=orientation,
        font_size=font_size,
        code_style=code_style,
        no_images=no_images,
        section_order=section_order,
        output=sheet_base,
    )
    typer.echo(f"✓ Build complete: {sheet_base.with_suffix('.pdf')}")


@app.command("config")
def config_cmd() -> None:
    cfg = load_config()
    typer.echo(
        "\n".join(
            [
                "Effective config:",
                f"api.provider={cfg.api.provider}",
                f"api.model={cfg.api.model}",
                f"layout.columns={cfg.layout.columns}",
                f"layout.orientation={cfg.layout.orientation}",
                f"layout.font_size={cfg.layout.font_size}",
                f"layout.code_style={cfg.layout.code_style}",
                f"compiler.backend={cfg.compiler.backend}",
            ]
        )
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
