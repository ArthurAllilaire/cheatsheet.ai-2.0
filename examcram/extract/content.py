"""CONTENT.md structured section management."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import re

SECTION_START_RE = re.compile(
    r'^\s*<!--\s*examcram:section\s+id="(?P<id>[^"]+)"\s+source="(?P<source>[^"]*)"\s+updated="(?P<updated>[^"]+)"\s*-->\s*$'
)
SECTION_END_RE = re.compile(r"^\s*<!--\s*examcram:end\s*-->\s*$")
HEADING_RE = re.compile(r"^##\s+(.*)$")
META_RE = re.compile(r"^\s*<!--\s*examcram:.*-->\s*$")


@dataclass
class Section:
    id: str
    heading: str
    body: str
    sources: list[str]
    updated: str


class ContentFile:
    def __init__(self, sections: list[Section] | None = None):
        self.sections = sections or []

    @staticmethod
    def load(path: Path) -> "ContentFile":
        if not path.exists():
            return ContentFile([])

        lines = path.read_text(encoding="utf-8").splitlines()
        sections: list[Section] = []
        i = 0
        while i < len(lines):
            start_match = SECTION_START_RE.match(lines[i])
            if not start_match:
                i += 1
                continue

            sec_id = start_match.group("id")
            source = start_match.group("source")
            updated = start_match.group("updated")
            i += 1

            heading = ""
            body_lines: list[str] = []
            while i < len(lines) and not SECTION_END_RE.match(lines[i]):
                if not heading:
                    h = HEADING_RE.match(lines[i])
                    if h:
                        heading = h.group(1).strip()
                body_lines.append(lines[i])
                i += 1

            if i < len(lines) and SECTION_END_RE.match(lines[i]):
                i += 1

            body = "\n".join(body_lines).strip()
            sections.append(
                Section(
                    id=sec_id,
                    heading=heading or sec_id.replace("-", " ").title(),
                    body=body,
                    sources=[s for s in source.split(",") if s],
                    updated=updated,
                )
            )

        return ContentFile(sections)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_serialized_markdown(), encoding="utf-8")

    def get_section(self, sec_id: str) -> Section | None:
        for section in self.sections:
            if section.id == sec_id:
                return section
        return None

    def upsert_section(
        self, sec_id: str, heading: str, body: str, sources: list[str]
    ) -> None:
        now = datetime.now(timezone.utc).date().isoformat()
        for section in self.sections:
            if section.id == sec_id:
                section.heading = heading
                section.body = body.strip()
                section.sources = sources
                section.updated = now
                return
        self.sections.append(
            Section(
                id=sec_id,
                heading=heading,
                body=body.strip(),
                sources=sources,
                updated=now,
            )
        )

    def list_sections(self) -> list[Section]:
        return list(self.sections)

    def to_serialized_markdown(self) -> str:
        chunks: list[str] = []
        for section in self.sections:
            source_csv = ",".join(section.sources)
            chunks.append(
                f'<!-- examcram:section id="{section.id}" source="{source_csv}" updated="{section.updated}" -->'
            )
            body = section.body.strip()
            if not body.startswith("## "):
                body = f"## {section.heading}\n{body}".strip()
            chunks.append(body)
            chunks.append("<!-- examcram:end -->")
            chunks.append("")
        return "\n".join(chunks).rstrip() + "\n"

    def to_markdown(self) -> str:
        serialized = self.to_serialized_markdown().splitlines()
        return "\n".join(line for line in serialized if not META_RE.match(line)).strip() + "\n"



def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "-", cleaned)



def sections_from_markdown(md: str, default_sources: list[str]) -> list[Section]:
    sections: list[Section] = []
    heading: str | None = None
    body_lines: list[str] = []
    for line in md.splitlines():
        h = HEADING_RE.match(line)
        if h:
            if heading is not None:
                sec_id = slugify(heading)
                body = "\n".join([f"## {heading}", *body_lines]).strip()
                sections.append(
                    Section(
                        id=sec_id,
                        heading=heading,
                        body=body,
                        sources=default_sources,
                        updated=datetime.now(timezone.utc).date().isoformat(),
                    )
                )
            heading = h.group(1).strip()
            body_lines = []
        else:
            if heading is not None:
                body_lines.append(line)

    if heading is not None:
        sec_id = slugify(heading)
        body = "\n".join([f"## {heading}", *body_lines]).strip()
        sections.append(
            Section(
                id=sec_id,
                heading=heading,
                body=body,
                sources=default_sources,
                updated=datetime.now(timezone.utc).date().isoformat(),
            )
        )

    return sections
