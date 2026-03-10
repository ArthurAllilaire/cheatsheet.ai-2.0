"""CONTENT.md parsing and TeX rendering."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

from examcram.utils.latex_escape import latex_escape

try:
    from jinja2 import Environment, FileSystemLoader
except Exception:  # pragma: no cover - optional in minimal env
    Environment = None
    FileSystemLoader = None


@dataclass
class Block:
    type: str


@dataclass
class ParaBlock(Block):
    text: str


@dataclass
class MathBlock(Block):
    latex: str


@dataclass
class CodeBlock(Block):
    content: str
    lang: str


@dataclass
class FigureBlock(Block):
    path: str
    alt: str


@dataclass
class Section:
    heading: str
    level: int
    blocks: list[Block]


HEADING_RE = re.compile(r"^(#{2,3})\s+(.*)$")
FIG_RE = re.compile(r"^!\[(.*?)\]\((.*?)\)\s*$")
COMMENT_RE = re.compile(r"^\s*<!--\s*examcram:.*-->\s*$")


def _flush_para(buffer: list[str], section: Section | None) -> None:
    if not buffer or section is None:
        return
    text = "\n".join(buffer).strip()
    buffer.clear()
    if text:
        section.blocks.append(ParaBlock(type="para", text=text))


def parse_content(md: str) -> list[Section]:
    sections: list[Section] = []
    current: Section | None = None
    para_buffer: list[str] = []
    lines = md.splitlines()
    i = 0

    while i < len(lines):
        line = lines[i]

        if COMMENT_RE.match(line):
            i += 1
            continue

        heading_match = HEADING_RE.match(line)
        if heading_match:
            _flush_para(para_buffer, current)
            hashes, heading = heading_match.groups()
            current = Section(heading=heading.strip(), level=len(hashes), blocks=[])
            sections.append(current)
            i += 1
            continue

        if current is None:
            i += 1
            continue

        if line.strip().startswith("```"):
            _flush_para(para_buffer, current)
            lang = line.strip()[3:].strip() or "text"
            i += 1
            code_lines: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            current.blocks.append(
                CodeBlock(type="code", content="\n".join(code_lines), lang=lang)
            )
            i += 1
            continue

        if line.strip() == "$$":
            _flush_para(para_buffer, current)
            i += 1
            math_lines: list[str] = []
            while i < len(lines) and lines[i].strip() != "$$":
                math_lines.append(lines[i])
                i += 1
            current.blocks.append(MathBlock(type="math", latex="\n".join(math_lines).strip()))
            i += 1
            continue

        fig_match = FIG_RE.match(line)
        if fig_match:
            _flush_para(para_buffer, current)
            alt, path = fig_match.groups()
            current.blocks.append(FigureBlock(type="figure", path=path, alt=alt))
            i += 1
            continue

        para_buffer.append(line)
        i += 1

    _flush_para(para_buffer, current)
    return sections


def _build_env(template_dir: Path) -> Environment:
    if Environment is None or FileSystemLoader is None:
        raise RuntimeError("jinja2 is required for TeX rendering")
    env = Environment(
        loader=FileSystemLoader(str(template_dir)),
        block_start_string=r"\BLOCK{",
        block_end_string="}",
        variable_start_string=r"\VAR{",
        variable_end_string="}",
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,
    )
    env.filters["latex_escape"] = latex_escape
    return env


def render_tex(
    sections: list[Section],
    options: dict[str, Any],
    template_dir: Path | None = None,
    template_name: str = "cheatsheet.tex.j2",
) -> str:
    base_dir = template_dir or (Path(__file__).resolve().parent / "templates")
    env = _build_env(base_dir)
    template = env.get_template(template_name)
    payload = {
        "sections": sections,
        "font_size": options.get("font_size", 5),
        "columns": options.get("columns", 6),
        "orientation": options.get("orientation", "landscape"),
        "no_images": options.get("no_images", False),
        "code_style": options.get("code_style", "listings"),
    }
    return template.render(**payload)
