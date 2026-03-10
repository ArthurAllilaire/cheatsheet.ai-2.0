"""Input resolution and document parsing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import fnmatch
import io
import mimetypes

SUPPORTED_EXTENSIONS = {".pdf", ".md", ".docx", ".jpg", ".jpeg", ".png"}


@dataclass
class ExtractedImage:
    filename: str
    data: bytes
    mime: str


@dataclass
class ParsedDocument:
    text: str
    images: list[ExtractedImage]
    source: Path


def _is_hidden(path: Path) -> bool:
    return any(part.startswith(".") for part in path.parts)


def resolve_inputs(inputs: list[Path], glob_pattern: str | None = None) -> list[Path]:
    files: list[Path] = []

    for raw in inputs:
        path = raw.expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Input does not exist: {raw}")
        if path.is_file():
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                raise ValueError(f"Unsupported file type: {path}")
            files.append(path)
            continue

        if path.is_dir():
            for child in path.rglob("*"):
                if not child.is_file() or _is_hidden(child.relative_to(path)):
                    continue
                if child.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue
                if glob_pattern and not fnmatch.fnmatch(child.name, glob_pattern):
                    continue
                files.append(child.resolve())

    deduped = sorted(set(files), key=lambda p: str(p))
    return deduped


def parse_md(path: Path) -> ParsedDocument:
    text = path.read_text(encoding="utf-8")
    return ParsedDocument(text=text, images=[], source=path)


def parse_image(path: Path) -> ParsedDocument:
    data = path.read_bytes()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    img = ExtractedImage(filename=path.name, data=data, mime=mime)
    md_ref = f"![{path.stem}](images/{path.name})"
    return ParsedDocument(text=md_ref, images=[img], source=path)


def parse_docx(path: Path) -> ParsedDocument:
    try:
        from docx import Document
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("python-docx is required for DOCX parsing") from exc

    doc = Document(str(path))
    lines: list[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            lines.append(p.text)

    for table in doc.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text.strip() for cell in row.cells))

    images: list[ExtractedImage] = []
    rels = doc.part.rels
    for rel in rels.values():
        if "image" not in rel.target_ref:
            continue
        blob = rel.target_part.blob
        name = Path(rel.target_ref).name
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        images.append(ExtractedImage(filename=name, data=blob, mime=mime))

    return ParsedDocument(text="\n".join(lines), images=images, source=path)


def parse_pdf(path: Path) -> ParsedDocument:
    try:
        import fitz
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("pymupdf is required for PDF parsing") from exc

    doc = fitz.open(str(path))
    text_parts: list[str] = []
    images: list[ExtractedImage] = []

    for page in doc:
        blocks = page.get_text("blocks")
        ordered = sorted(blocks, key=lambda b: (round(b[1], 2), round(b[0], 2)))
        page_text = "\n".join((b[4] or "").strip() for b in ordered if len(b) >= 5 and (b[4] or "").strip())
        if page_text:
            text_parts.append(page_text)

        for idx, info in enumerate(page.get_images(full=True)):
            xref = info[0]
            pix = fitz.Pixmap(doc, xref)
            if pix.alpha:
                pix = fitz.Pixmap(fitz.csRGB, pix)
            png = pix.tobytes("png")
            name = f"{path.stem}_p{page.number+1}_{idx+1}.png"
            images.append(ExtractedImage(filename=name, data=png, mime="image/png"))

    return ParsedDocument(text="\n\n".join(text_parts), images=images, source=path)


def parse_pdf_fallback(path: Path) -> ParsedDocument:
    try:
        import pdfplumber
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("pdfplumber is required for fallback PDF parsing") from exc

    text_parts: list[str] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            if t.strip():
                text_parts.append(t.strip())

    return ParsedDocument(text="\n\n".join(text_parts), images=[], source=path)


def parse_file(path: Path) -> ParsedDocument:
    ext = path.suffix.lower()
    if ext == ".pdf":
        doc = parse_pdf(path)
        if not doc.text.strip():
            fallback = parse_pdf_fallback(path)
            if fallback.text.strip():
                return fallback
        return doc
    if ext == ".docx":
        return parse_docx(path)
    if ext == ".md":
        return parse_md(path)
    if ext in {".jpg", ".jpeg", ".png"}:
        return parse_image(path)
    raise ValueError(f"Unsupported file type: {path}")


def copy_images(docs: list[ParsedDocument], images_dir: Path) -> list[str]:
    images_dir.mkdir(parents=True, exist_ok=True)
    refs: list[str] = []
    for doc in docs:
        for idx, image in enumerate(doc.images, start=1):
            stem = doc.source.stem.replace(" ", "_")
            ext = Path(image.filename).suffix or ".png"
            out_name = f"{stem}_{idx}{ext}"
            out_path = images_dir / out_name
            out_path.write_bytes(image.data)
            refs.append(f"images/{out_name}")
    return refs
