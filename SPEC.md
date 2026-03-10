# ExamCram — Exam Cheatsheet Generator
## Spec v0.1

---

## Problem Statement

University exams often permit one double-sided A4 sheet of notes. Preparing this manually is
time-consuming and error-prone: formatting is fiddly, math breaks, images don't fit, and the
process eats into revision time. This tool automates it.

---

## Goals

1. Ingest a heterogeneous set of source documents and distill them into a single structured
   content file (`CONTENT.md`).
2. Transform that content file into an ultra-dense, print-ready 2-page A4 cheatsheet with
   correct math rendering and embedded images.
3. Keep the human in the loop: the output should be editable before printing.

---

## Non-Goals (v1)

- Web UI (v1 is CLI-first; web app is a likely v2 but architecture must not preclude it)
- Real-time collaboration
- LMS / VLE integrations
- Mobile app
- Version history UI (acknowledged as future work — architecture must not preclude it)
- Automatic screenshot extraction from slides (v2 — see Stage 1 nice-to-have note)

---

## Two-Stage Pipeline

### Stage 1 — Document Ingestion & Content Extraction

**Inputs accepted:**
- PDF (lecture slides, past papers, model answers)
- Markdown (`.md`)
- Word documents (`.docx`)
- Images (`.jpg`, `.png`) — treated as visual-only sources

**Process:**
1. Parse and extract raw text + images from all uploaded files.
2. Pass extracted content to an LLM with a user-editable system prompt.
3. LLM produces a single `CONTENT.md` containing:
   - Key definitions, theorems, formulae
   - Worked examples worth including
   - Important figures/diagrams (referenced by filename or embedded as base64)
   - Math in LaTeX block syntax (`$$...$$` / `$...$`)

**User controls:**
- Editable extraction prompt (e.g. "focus on proofs", "ignore examples", "prioritise past
  paper topics")
- Ability to manually edit `CONTENT.md` before proceeding to Stage 2
- Re-run Stage 1 on a subset of files without discarding prior extractions

**Image handling:**
- Users who want specific diagrams/screenshots should upload them directly as `.jpg`/`.png`
  alongside their documents
- Stage 1 detects these image files and embeds references to them in `CONTENT.md`
- Images are copied into the output directory and included verbatim in the LaTeX output
- Auto-cropping and sizing is handled in Stage 2

**Nice-to-have (v1):**
- Deduplication of content appearing across multiple sources
- Confidence scores / source citations next to extracted content

**v2 only:**
- Automatic screenshot/figure extraction from PDF slides (detect graphs, diagrams, skip
  decorative backgrounds)

---

### Stage 2 — Cheatsheet Layout & Rendering

**Input:** `CONTENT.md` (or any structured markdown with math + images)

**Output:** A print-ready 2-page A4 cheatsheet

**Layout constraints:**
- Default: landscape A4, 6 columns (configurable — see user controls below)
- Font size: ~5–6pt body, ~7pt headings (smallest legible at typical print resolution)
- Margins: ≤8mm
- Images: auto-scaled to minimum legible size, floated inline; user-supplied images are
  included at largest size that fits within column width
- Math: fully rendered (no raw LaTeX visible in output)
- Code blocks: syntax-highlighted monospace, scaled to fit column width (nice-to-have v1;
  plain monospace fallback if highlighting not implemented)
- No orphaned headings; section breaks handled gracefully

**Output format (primary):** LaTeX → PDF
- Rationale: precise layout control, best math rendering (via `amsmath`), widely editable,
  no dependency on browser rendering, scriptable
- User receives both the `.tex` source (for manual tweaks) and a compiled `.pdf`

**Output format (secondary, TBD — see RESEARCH.md):**
- Typst, WeasyPrint HTML→PDF, or Pandoc pipeline — evaluate in research phase

**User controls (CLI flags):**
- `--columns N` — columns per page (default: 6, landscape; portrait layouts typically 3–4)
- `--orientation [landscape|portrait]` — page orientation (default: landscape)
- `--font-size N` — body font size floor in pt (default: 5)
- `--no-images` — strip all images from output
- `--section-order a,b,c` — override section ordering from `CONTENT.md`
- Re-run layout after manual edits to `.tex` via `examcram layout CONTENT.md`

---

## Architecture Overview

**v1: CLI tool** — single Python package, invoked from the terminal. No server, no UI.
Web app is a natural v2 but pipeline stages are designed as importable modules so the
transition requires only adding a frontend, not rewriting core logic.

```
examcram extract notes/ --prompt prompt.txt   ->  CONTENT.md
examcram layout CONTENT.md                    ->  sheet.tex + sheet.pdf
examcram build notes/ --prompt prompt.txt     ->  runs both stages end-to-end
```

```
CLI entrypoint: examcram (Typer / Click)
    |                       |
extract cmd            layout cmd
    |                       |
Ingestion Module       Layout Module
- File parsing         - MD -> LaTeX compiler
- LLM extraction       - Image embedding
- CONTENT.md out       - tectonic compile -> PDF
```

**Recommended stack (to be validated in RESEARCH.md):**
- CLI framework: Typer or Click (Python)
- Ingestion: `pymupdf` / `pdfplumber` for parsing, Anthropic API for LLM extraction
- Layout: Jinja2 LaTeX templates, `tectonic` (self-contained TeX engine — no full TeXLive
  install needed, ships as a single binary)
- Code block highlighting: `minted` (LaTeX package) with `pygments`; plain `verbatim` fallback
- Storage: local filesystem only (v1); S3-compatible for v2 web app
- Version history: user can point output dir at a git repo; CLI emits standard files so
  git works transparently without any special integration

---

## Key Open Questions for Research

1. **LaTeX vs Typst vs HTML->PDF** for Stage 2 output — tradeoffs in editability, math quality,
   layout control, and ease of programmatic generation.
2. **Best PDF parsing library** for extracting math from scanned/image-heavy lecture slides
   (pymupdf vs pdfplumber vs Marker vs Mathpix API).
3. **LLM context window strategy** for large document sets — chunking, map-reduce, or RAG?
4. **Tectonic vs pdflatex vs xelatex** — compilation speed, font support, ease of local install.
5. **Code block rendering** — `minted` + `pygments` vs `listings` package vs plain `verbatim`;
   tradeoffs in compile complexity vs output quality at 5pt font size.

---

## Success Criteria

- A student can upload 5–10 documents and receive a print-ready PDF in under 2 minutes.
- All mathematical expressions render correctly in the output PDF.
- The cheatsheet fits all extracted content onto exactly 2 sides of A4 without overflow.
- The `.tex` source is clean enough that a LaTeX-literate user can edit it without friction.
- The tool requires no manual formatting by the student.

---

## Future Work

- Version history: snapshot `CONTENT.md` + `.tex` + `.pdf` per run, diffable in UI
- Collaborative editing (shared session link)
- Template library (different density/style presets)
- CLI mode: `examcram build notes/ --output sheet.pdf`
- Plugin for Obsidian / Notion export

---

## Deliverables for Next Phase

- [ ] `RESEARCH.md` — detailed comparison of implementation alternatives for each open question
