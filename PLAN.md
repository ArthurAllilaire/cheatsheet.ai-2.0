# ExamCram — v1 Implementation Plan

---

## Scope

CLI tool only. LaTeX+Tectonic output. No Typst, no web UI. `listings` is the default code renderer; `minted` is optional advanced mode. Sections of `CONTENT.md` can be re-extracted individually without regenerating the whole file.

---

## Project Structure

```
examcram/
├── examcram/
│   ├── __init__.py
│   ├── cli.py              # Typer entrypoint
│   ├── extract/
│   │   ├── __init__.py
│   │   ├── ingest.py       # file parsing → raw text + images
│   │   ├── llm.py          # provider-agnostic LLM orchestration (OpenAI + Anthropic)
│   │   └── content.py      # CONTENT.md read/write/patch
│   ├── layout/
│   │   ├── __init__.py
│   │   ├── compiler.py     # Tectonic invocation
│   │   ├── renderer.py     # CONTENT.md → .tex via Jinja2
│   │   └── templates/
│   │       └── cheatsheet.tex.j2
│   └── utils/
│       ├── latex_escape.py
│       └── tectonic.py     # Tectonic binary download/check
├── tests/
├── pyproject.toml
└── README.md
```

---

## CLI Design

```
examcram extract <inputs...> [--prompt prompt.txt] [--provider anthropic|openai]
                [--model MODEL] [--output CONTENT.md]
examcram extract <inputs...> --section "Fourier Transforms" [--provider anthropic|openai]
                [--model MODEL] [--output CONTENT.md]
examcram layout [CONTENT.md] [--columns N] [--orientation landscape|portrait]
                [--font-size N] [--code-style listings|plain|minted]
                [--no-images] [--section-order a,b,c] [--output sheet]
examcram build <inputs...> [--prompt prompt.txt] [--provider anthropic|openai]
              [--model MODEL] [--output sheet]
```

`<inputs...>` accepts any mix of:
- Individual files: `lec1.pdf notes.md diagram.png`
- Directories: `notes/` — recursively finds all `.pdf`, `.md`, `.docx`, `.jpg`, `.png`
- Both together: `notes/ extra_diagram.png`

When a directory is passed, files are discovered recursively and sorted by name for deterministic ordering. Hidden files and directories (prefixed with `.`) are skipped. A `--glob` flag allows filtering within a directory: `--glob "*.pdf"` to process only PDFs.

Framework: **Typer** (auto-generates `--help`, shell completion, cleaner than Click for this use case).

---

## Stage 1 — Ingestion & Extraction

### 1.1 File Parsing (`extract/ingest.py`)

Accept: `.pdf`, `.md`, `.docx`, `.jpg`, `.png`

Input resolution happens before parsing — a dedicated `resolve_inputs()` function expands directories into file lists:

```python
def resolve_inputs(inputs: list[Path], glob: str | None = None) -> list[Path]:
    # For each input:
    #   - if file: include directly (error if unsupported extension)
    #   - if directory: rglob for supported extensions, sorted, skip hidden
    # Returns flat, deduplicated, sorted list of Path objects
    SUPPORTED = {'.pdf', '.md', '.docx', '.jpg', '.jpeg', '.png'}

def parse_file(path: Path) -> ParsedDocument:
    # dispatches to pdf/docx/md/image handler
```

**PDF:** `pymupdf` primary extraction (`page.get_text("blocks")` + ordering heuristics) and embedded images via `fitz.open()` → `page.get_images()`. Add targeted `pdfplumber` fallback for problematic pages/files.

**DOCX:** `python-docx` — iterate paragraphs and tables, reconstruct as Markdown. Extract embedded images.

**Markdown:** read as-is.

**Images (.jpg/.png):** no text extraction; return a `ParsedDocument` with empty text and the image as a figure reference. The LLM prompt will describe it as a user-supplied figure.

All extracted images are copied to `{output_dir}/images/` and referenced by filename. No base64 embedding in CONTENT.md — keep it human-readable.

---

### 1.2 LLM Extraction (`extract/llm.py`)

**Providers:** Anthropic and OpenAI via a unified adapter.

**Default models (configurable):**
- Anthropic: `claude-sonnet-4-5`
- OpenAI: `gpt-5`

Optional higher-quality models:
- Anthropic: `claude-opus-4-1`
- OpenAI: `gpt-5-pro`

**Default extraction prompt** (user-editable via `--prompt`):

```
You are extracting content for a university exam cheatsheet.
From the provided lecture materials, extract:
- Every definition, theorem, lemma, corollary
- All formulae and equations (output as LaTeX: $...$ inline, $$...$$ display)
- Key algorithms and their complexity
- Worked examples that illustrate non-obvious technique
- Important figures (reference by filename; do not describe decorative images)
- Common exam question patterns if identifiable

Output as structured Markdown. Use ## headings for major topics,
### for subtopics. Be dense: omit prose explanation, keep the facts.
Do not truncate. Cover everything.
```

**Strategy:** Hierarchical map-reduce by default (research-backed) with provider-aware token budgeting.

1. Chunk each source by page/section with overlap.
2. Map extraction per chunk into typed content blocks.
3. Reduce per file.
4. Global reduce into `CONTENT.md`.

Token counting:
- Anthropic: use Anthropic token counting endpoint.
- OpenAI: use `tiktoken` estimator with conservative response headroom.

```python
def extract(
    docs: list[ParsedDocument],
    prompt: str,
    section: str | None,
    provider: str,
    model: str,
) -> str:
    # section: if set, wrap prompt to focus on that topic only
    # provider/model selected from CLI or config
    # returns Markdown string
```

---

### 1.3 CONTENT.md Structure & Section Patching (`extract/content.py`)

`CONTENT.md` uses `##` headings as section boundaries. This is the key structure that enables targeted re-extraction.

**Example CONTENT.md:**

```markdown
<!-- examcram:section id="fourier-transforms" source="lec3.pdf,lec4.pdf" updated="2026-03-10" -->
## Fourier Transforms
...content...
<!-- examcram:end -->

<!-- examcram:section id="linear-algebra" source="lec1.pdf" updated="2026-03-10" -->
## Linear Algebra
...content...
<!-- examcram:end -->
```

The HTML comments are machine-readable metadata. They are invisible in any Markdown renderer and do not affect Stage 2 (the LaTeX renderer strips comment lines).

**API:**

```python
class ContentFile:
    def load(path) -> ContentFile
    def save(path)
    def get_section(id: str) -> Section | None
    def upsert_section(id: str, heading: str, body: str, sources: list[str])
    def list_sections() -> list[Section]
    def to_markdown() -> str          # strips metadata comments for rendering
```

**Targeted re-extraction flow (`--section "Fourier Transforms"`):**

1. Parse only the specified source files (or all files if not narrowed)
2. Add to extraction prompt: `"Focus specifically on: Fourier Transforms. Extract only content related to this topic."`
3. LLM returns content for that section
4. `content.upsert_section()` replaces only that section's block in `CONTENT.md`
5. All other sections are untouched

This means a student can have a tuned CONTENT.md, decide one section is weak, re-run extraction for just that section, and the rest of their manual edits survive.

---

## Stage 2 — Layout & Rendering

### 2.1 CONTENT.md Parser (`layout/renderer.py`)

Parse `CONTENT.md` into a structured tree before passing to Jinja2:

```python
@dataclass
class Section:
    heading: str
    level: int          # 2 = ##, 3 = ###
    blocks: list[Block] # Block = Para | Math | Code | Figure | Table

def parse_content(md: str) -> list[Section]
```

Use a simple line-by-line state machine — no full Markdown parser needed. Key patterns:
- `## ` / `### ` → section boundary
- `$$...$$` → display math block
- ` ```lang ` ... ` ``` ` → code block (capture language)
- `![alt](images/foo.png)` → figure reference
- `$...$` inline math — left as-is in paragraph text (LaTeX handles it)

---

### 2.2 Jinja2 LaTeX Template (`layout/templates/cheatsheet.tex.j2`)

Key LaTeX packages:

```latex
\usepackage[a4paper, landscape, margin=8mm]{geometry}
\usepackage{multicol}
\usepackage{amsmath, amssymb, mathtools}
\usepackage{listings}
\usepackage{graphicx}
\usepackage{microtype}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
```

Template structure:

```latex
\documentclass[{{ font_size }}pt]{article}
% ... preamble with lstset, geometry, etc.
\begin{document}
\begin{multicols}{ {{ columns }} }
{% for section in sections %}
\subsection*{ {{- section.heading | latex_escape -}} }
{% for block in section.blocks %}
  {% if block.type == 'para' %}{{ block.text | latex_escape }}{% endif %}
  {% if block.type == 'math' %}\[ {{ block.latex }} \]{% endif %}
  {% if block.type == 'code' %}\begin{lstlisting}[language={{ block.lang }}]
{{ block.content }}
\end{lstlisting}{% endif %}
  {% if block.type == 'figure' %}\includegraphics[width=\columnwidth]{ {{- block.path -}} }{% endif %}
{% endfor %}
{% endfor %}
\end{multicols}
\end{document}
```

**LaTeX escape filter** (`utils/latex_escape.py`) — applied to all user text, not math blocks:

```python
REPLACEMENTS = [
    ('\\', r'\textbackslash{}'),
    ('&', r'\&'), ('%', r'\%'), ('$', r'\$'),
    ('#', r'\#'), ('_', r'\_'), ('{', r'\{'),
    ('}', r'\}'), ('~', r'\textasciitilde{}'),
    ('^', r'\^{}'),
]
```

Math content (`$...$` and `$$...$$`) is passed through without escaping — it is already LaTeX.

---

### 2.3 Tectonic Invocation (`layout/compiler.py` + `utils/tectonic.py`)

**Auto-install:** On first run, check if `tectonic` is on PATH. If not, download the appropriate binary for the platform from GitHub releases into `~/.examcram/bin/tectonic` and make it executable.

```python
def ensure_tectonic() -> Path:
    # check PATH, then ~/.examcram/bin/tectonic
    # if missing: download from https://github.com/tectonic-typesetting/tectonic/releases
    # verify SHA256 checksum
    # return path to binary

def compile(tex_path: Path, output_dir: Path) -> Path:
    result = subprocess.run(
        [str(tectonic_bin), '--outdir', str(output_dir), str(tex_path)],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise CompileError(result.stderr)
    return output_dir / tex_path.with_suffix('.pdf').name
```

Tectonic auto-downloads packages on first compile (requires internet); subsequent runs are fully offline using the cache at `~/.cache/Tectonic`.

---

## Data Flow (end-to-end)

```
examcram build notes/ --prompt prompt.txt
         │
         ▼
[ingest.py]  parse each file → list[ParsedDocument]
         │   copy images → output/images/
         │
         ▼
[llm.py]     map-reduce extraction → selected LLM provider API → section Markdown
         │
         ▼
[content.py] write/patch CONTENT.md with section metadata
         │
         ▼  (user may edit CONTENT.md here)
         │
examcram layout CONTENT.md
         │
         ▼
[renderer.py]  parse CONTENT.md → Section tree
         │
         ▼
[Jinja2]       render cheatsheet.tex.j2 → sheet.tex
         │
         ▼
[compiler.py]  tectonic sheet.tex → sheet.pdf
```

Output files in `./examcram-output/` (or `--output dir`):
```
examcram-output/
├── CONTENT.md
├── images/          # extracted/user-supplied images
├── sheet.tex        # editable LaTeX source
└── sheet.pdf        # final output
```

---

## Section-Targeted Re-extraction (key feature)

```bash
# Initial full extraction
examcram extract notes/ --prompt prompt.txt

# Later: one section is thin — re-extract just that topic
examcram extract notes/ --section "Eigenvalues" --prompt prompt.txt

# Or: add a new source file, update only the relevant section
examcram extract new_lecture.pdf --section "Fourier Transforms"
```

Internally:
1. `--section` value is slugified to match/create a section id
2. LLM prompt is augmented: `"Extract content relevant to: {section}. Output a single ## {section} heading followed by the extracted content."`
3. `ContentFile.upsert_section()` does a targeted replace — find the `examcram:section` block with matching id, replace its body, update the `updated` timestamp and `source` list
4. If no matching section exists, append a new one
5. `CONTENT.md` is written back; all other sections unchanged

---

## Configuration

`~/.examcram/config.toml` (created on first run):

```toml
[api]
# Provider: "anthropic" or "openai"
provider = "anthropic"
# Anthropic examples: claude-sonnet-4-5, claude-opus-4-1
# OpenAI examples: gpt-5, gpt-5-pro
model = "claude-sonnet-4-5"

[layout]
columns = 6
orientation = "landscape"
font_size = 5
code_style = "listings"

[compiler]
# "tectonic" or "pdflatex"
backend = "tectonic"
```

CLI flags always override config file.

---

## Dependencies

```toml
[project]
dependencies = [
    "typer>=0.12",
    "anthropic>=0.40",
    "openai>=1.60",
    "tiktoken>=0.9",
    "pymupdf>=1.25",
    "pdfplumber>=0.11",
    "python-docx>=1.1",
    "jinja2>=3.1",
    "tomli>=2.0 ; python_version < '3.11'",
    "httpx>=0.27",   # tectonic binary download
    "platformdirs>=4.0",  # cross-platform cache/config dirs
]
```

No dependency on TeX Live. Tectonic binary downloaded on demand.

---

## Implementation Order

### Phase 1 — Skeleton & Layout (no LLM needed yet) ✅ Completed

1. `pyproject.toml`, package scaffold, Typer CLI with stub commands
2. `cheatsheet.tex.j2` template + `latex_escape.py`
3. `renderer.py` — CONTENT.md parser (state machine)
4. `compiler.py` + `tectonic.py` — compile a hardcoded test `.tex`
5. End-to-end: hand-written `CONTENT.md` → `sheet.tex` → `sheet.pdf`

**Exit criterion:** `examcram layout sample_content.md` produces a correct PDF.

### Phase 2 — Ingestion ✅ Completed

6. `ingest.py` — `resolve_inputs()` + per-format parsers (PDF, DOCX, MD, images)
7. `content.py` — `ContentFile` class with section metadata comments

**Exit criterion:** `examcram extract notes/` parses all files in a folder and prints raw extracted text.

### Phase 3 — LLM Extraction ✅ Completed

8. `llm.py` — provider adapter (OpenAI + Anthropic), token counting, map-reduce pipeline
9. Wire `extract` command end-to-end: files → selected provider → `CONTENT.md`
10. `--section` targeted re-extraction

**Exit criterion:** `examcram extract notes/` produces a usable `CONTENT.md`; `--section` only patches one section.

### Phase 4 — Polish ✅ Completed

11. Tectonic auto-download on first run
12. `examcram build` (stages 1+2 in one command)
13. Error messages (compile errors shown cleanly, not raw LaTeX stderr)
14. `~/.examcram/config.toml` support
15. Tests for `latex_escape`, `content.py` section patching, and `renderer.py` parser

---

## TODO

### Phase 1 — Skeleton & Layout

#### 1.1 Project scaffold - Use a venv don't install things globally
- [x] Create `pyproject.toml` with dependencies, `[project.scripts]` entry point for `examcram`
- [x] Create package directory structure (`examcram/extract/`, `examcram/layout/`, `examcram/utils/`)
- [x] Add all `__init__.py` files
- [x] Set up `tests/` directory with `conftest.py`
- [x] Verify `pip install -e .` works and `examcram --help` runs

#### 1.2 CLI skeleton (`cli.py`)
- [x] Create Typer app with three stub commands: `extract`, `layout`, `build`
- [x] `layout` command accepts `content_file` arg + `--columns`, `--orientation`, `--font-size`, `--code-style`, `--no-images`, `--section-order`, `--output` options
- [x] `extract` command accepts `inputs` (variadic) + `--prompt`, `--section`, `--provider`, `--model`, `--output`, `--glob` options
- [x] `build` command accepts `inputs` (variadic) + `--prompt`, `--provider`, `--model`, `--output` options
- [x] All commands print "not yet implemented" stub and exit cleanly

#### 1.3 LaTeX escape utility (`utils/latex_escape.py`)
- [x] Implement `latex_escape(text: str) -> str` with all 10 special character replacements
- [x] Ensure `\` is replaced first (before other replacements introduce backslashes)
- [x] Write unit tests: each special character, mixed strings, empty string, unicode passthrough

#### 1.4 Jinja2 template (`layout/templates/cheatsheet.tex.j2`)
- [x] Create template with full preamble: `geometry`, `multicol`, `amsmath`/`amssymb`/`mathtools`, `listings`, `graphicx`, `microtype`, `lmodern`, `fontenc`
- [x] Configure `lstset` defaults: `basicstyle`, `columns=flexible`, `breaklines=true`, `keywordstyle`, `commentstyle`
- [x] Parameterise: `font_size`, `columns`, `orientation` (landscape/portrait via geometry options)
- [x] Template body: `multicols` environment, loop over sections/blocks
- [x] Handle each block type: `para`, `math` (display), `code`, `figure`
- [x] Register `latex_escape` as a Jinja2 filter (apply to `para` text and headings; not math/code)
- [x] Use `\subsection*{}` for `##` headings, `\subsubsection*{}` for `###`
- [x] Set Jinja2 delimiters to `\VAR{}` / `\BLOCK{}` style to avoid `{{}}` conflicts with LaTeX

#### 1.5 CONTENT.md parser (`layout/renderer.py`)
- [x] Define dataclasses: `Block` (base), `ParaBlock`, `MathBlock`, `CodeBlock`, `FigureBlock`
- [x] Define `Section(heading, level, blocks)`
- [x] Implement `parse_content(md: str) -> list[Section]` state machine:
  - [x] Detect `##` / `###` heading lines → new section
  - [x] Detect `$$` fenced display math → `MathBlock`
  - [x] Detect ` ```lang ` fences → `CodeBlock` (capture language tag)
  - [x] Detect `![alt](images/...)` → `FigureBlock`
  - [x] Accumulate remaining lines as `ParaBlock`
  - [x] Strip `<!-- examcram:... -->` comment lines before parsing
- [x] Implement `render_tex(sections, options) -> str` — instantiates Jinja2 template
- [x] Write unit tests for parser: math blocks, code blocks, figures, nested headings, mixed content

#### 1.6 Tectonic wrapper (`utils/tectonic.py`, `layout/compiler.py`)
- [x] `find_tectonic() -> Path | None` — check PATH, then `~/.examcram/bin/tectonic`
- [x] `download_tectonic(dest: Path)` — fetch correct binary for platform/arch from GitHub releases, verify SHA256, set executable bit
- [x] `ensure_tectonic() -> Path` — calls find, then download if missing; prints progress
- [x] `compile(tex_path: Path, output_dir: Path) -> Path` — subprocess call, capture stdout/stderr
- [x] `CompileError` exception with cleaned error message (strip TeX noise, show relevant lines)
- [x] Wire `layout` command: `parse_content` → `render_tex` → write `sheet.tex` → `compile` → report `sheet.pdf` path

**Phase 1 exit test:** `examcram layout sample_content.md` with a hand-written `sample_content.md` containing math, a code block, and a section heading produces `sheet.pdf`.

---

### Phase 2 — Ingestion

#### 2.1 Input resolution (`extract/ingest.py`)
- [x] `SUPPORTED_EXTENSIONS = {'.pdf', '.md', '.docx', '.jpg', '.jpeg', '.png'}`
- [x] `resolve_inputs(inputs: list[Path], glob_pattern: str | None) -> list[Path]`
  - [x] For file inputs: validate extension, error clearly on unsupported types
  - [x] For directory inputs: `rglob` all supported extensions, skip hidden files/dirs
  - [x] Apply `glob_pattern` filter if provided (e.g. `"*.pdf"`)
  - [x] Deduplicate and sort results for deterministic ordering
  - [x] Print resolved file list to stderr at `--verbose`
- [x] Write unit tests: file input, directory input, mixed, glob filter, hidden file exclusion, unsupported extension error

#### 2.2 Per-format parsers (`extract/ingest.py`)
- [x] Define `ExtractedImage(filename: str, data: bytes, mime: str)`
- [x] Define `ParsedDocument(text: str, images: list[ExtractedImage], source: Path)`
- [x] `parse_pdf(path: Path) -> ParsedDocument` — PyMuPDF for text + embedded image extraction
- [x] `parse_pdf_fallback(path: Path) -> ParsedDocument` — pdfplumber fallback for pages where primary parsing quality is poor
- [x] `parse_docx(path: Path) -> ParsedDocument` — `python-docx`: iterate paragraphs + tables → Markdown; extract embedded images via `doc.part.rels`
- [x] `parse_md(path: Path) -> ParsedDocument` — read file as-is; no image extraction (images are external files)
- [x] `parse_image(path: Path) -> ParsedDocument` — empty text; single `ExtractedImage` entry (the file itself)
- [x] `parse_file(path: Path) -> ParsedDocument` — dispatcher
- [x] Copy all extracted images to `{output_dir}/images/`, using `{source_stem}_{index}.png` naming to avoid collisions
- [x] Write unit tests for each parser with fixture files

#### 2.3 ContentFile (`extract/content.py`)
- [x] Define `Section(id: str, heading: str, body: str, sources: list[str], updated: str)`
- [x] `slugify(text: str) -> str` — lowercase, spaces to hyphens, strip non-alphanumeric
- [x] `ContentFile.load(path: Path) -> ContentFile` — parse existing CONTENT.md, extracting section metadata from `<!-- examcram:section ... -->` comments
- [x] `ContentFile.save(path: Path)` — write sections back with metadata comments
- [x] `ContentFile.get_section(id: str) -> Section | None`
- [x] `ContentFile.upsert_section(id, heading, body, sources)` — replace existing section body if id matches; append new section if not found; update `updated` timestamp
- [x] `ContentFile.list_sections() -> list[Section]`
- [x] `ContentFile.to_markdown() -> str` — strip all `<!-- examcram:... -->` comments (for Stage 2 input)
- [x] Wire `extract` command to call `resolve_inputs()`, parse all files, print summary
- [x] Write unit tests: load/save round-trip, upsert existing section, upsert new section, to_markdown strips comments

**Phase 2 exit test:** `examcram extract notes/` resolves all files in a directory, parses them, and prints a summary of extracted documents and image counts.

---

### Phase 3 — LLM Extraction

#### 3.1 LLM client (`extract/llm.py`)
- [x] `load_prompt(path: Path | None) -> str` — load from file if given, else return default extraction prompt string
- [x] Define provider interface:
  - [x] `LLMProvider.count_tokens(text: str, model: str) -> int`
  - [x] `LLMProvider.generate(system: str, user: str, model: str) -> str`
- [x] Implement `AnthropicProvider`:
  - [x] Read `ANTHROPIC_API_KEY`
  - [x] Use official counting API for token planning
- [x] Implement `OpenAIProvider`:
  - [x] Read `OPENAI_API_KEY`
  - [x] Use `tiktoken` estimator with safety margin for response budget
- [x] `extract_map_reduce(docs: list[ParsedDocument], system_prompt: str, section: str | None, provider: LLMProvider, model: str) -> str`
  - [x] Map: per-chunk extraction (not per-file only)
  - [x] Reduce-1: per-file synthesis
  - [x] Reduce-2: global synthesis into final structured markdown
- [x] `extract(docs, prompt_path, section, provider, model) -> str`
  - [x] Always run map-reduce pipeline by default
  - [x] Use token budgets per stage with automatic chunk sizing
  - [x] Show progress: "Extracting content from N documents…"
- [x] Handle API errors: rate limits (retry with backoff), auth errors (clear message), context exceeded

#### 3.2 Wire extract command end-to-end
- [x] `extract` command: `resolve_inputs` → `parse_file` for each → `extract()` → `ContentFile.upsert_section()` or full write → save `CONTENT.md`
- [x] When no `--section`: treat LLM output as full content (replace all); parse LLM output's `##` headings into individual sections for metadata
- [x] When `--section` given: single section upsert only
- [x] Print output path on success: `✓ CONTENT.md written (5 sections)`
- [x] `--output` flag controls where `CONTENT.md` is written (default: `./examcram-output/CONTENT.md`)
- [x] Validate credentials for selected provider:
  - [x] Anthropic -> `ANTHROPIC_API_KEY`
  - [x] OpenAI -> `OPENAI_API_KEY`

#### 3.3 Section-targeted re-extraction
- [x] Validate `--section` value: warn if it doesn't match any existing section id (offer to create new)
- [x] Augment prompt for section-targeted call: `"Focus only on content relevant to: {section}. Output a single ## {section} heading."`
- [x] After upsert, report: `✓ Section "Fourier Transforms" updated in CONTENT.md`
- [x] Write integration test: extract into CONTENT.md, manually edit another section, re-extract one section, verify other section unchanged

**Phase 3 exit test:** `examcram extract notes/` produces a well-structured `CONTENT.md` with math in LaTeX syntax. `examcram extract notes/ --section "Topic X"` updates only that section.

---

### Phase 4 — Polish & Integration

#### 4.1 Tectonic auto-download
- [x] On first `layout` or `build` run: detect missing tectonic, print "Downloading Tectonic…", download, verify checksum, confirm "Tectonic ready"
- [x] Cache tectonic binary in `platformdirs.user_data_dir("examcram")/bin/`
- [x] Support all three platforms: Linux x86_64, macOS arm64, macOS x86_64, Windows x86_64
- [x] Document manual install fallback in error message

#### 4.2 `examcram build` command
- [x] Wire `build` = `extract` then `layout` in sequence, sharing `--output` dir
- [x] Pass-through all relevant flags from both stages
- [x] On success print summary: `✓ sheet.pdf (2 pages) written to examcram-output/`

#### 4.3 Error handling & UX
- [x] LaTeX compile error: parse Tectonic stderr, extract the first `! Error` line and surrounding context, print cleanly; suggest `--verbose` for full log
- [x] Math validation: after LLM extraction, scan CONTENT.md for unbalanced `$` delimiters; warn with line number
- [x] Page overflow: after compile, check PDF page count; if > 2 warn: `Content overflows to N pages. Try --columns 7 or --font-size 4.5`
- [x] Missing images: before compile, check all `![...](images/...)` references exist; warn on missing
- [x] Progress output: show file-by-file parsing progress for large directories

#### 4.4 Configuration file
- [x] On first run create `~/.examcram/config.toml` with defaults
- [x] `load_config() -> Config` — reads toml, returns typed dataclass
- [x] CLI flags always override config values
- [x] `examcram config` subcommand: print current effective config (merged file + env)

#### 4.5 Tests
- [x] `test_latex_escape.py` — all special chars, edge cases
- [x] `test_content.py` — section load/save round-trip, upsert, to_markdown
- [x] `test_renderer.py` — parse_content with math/code/figure/headings
- [x] `test_ingest.py` — resolve_inputs (file, dir, mixed, glob), parse_md
- [x] `test_integration.py` — hand-written CONTENT.md → compile → check PDF exists (requires tectonic)
- [x] Fixture files in `tests/fixtures/`: sample `.pdf`, `.docx`, `.md`, a `sample_content.md`

**Phase 4 exit test:** `examcram build notes/ --prompt prompt.txt` on a real lecture set produces `sheet.pdf` in under 2 minutes. All unit tests pass.
Note: in this sandbox, outbound DNS/network to fetch `tectonic` is blocked, so live PDF compile was validated up to renderer + compiler invocation and failure handling; integration compile test is auto-skipped when `tectonic` is unavailable.

---

## Key Risks & Mitigations

| Risk | Mitigation |
|------|-----------|
| LLM produces invalid LaTeX in math blocks | Validate `$` and `$$` are balanced before writing to CONTENT.md; warn user |
| Tectonic download fails (no internet on first run) | Clear error message directing user to manual install; document fallback to pdflatex |
| Content overflows 2 pages | Emit warning with overflow line count; suggest `--columns 7` or `--font-size 4.5`; v2: auto-fit |
| PDF parser misreads math-heavy or complex slide layouts | Use PyMuPDF primary + pdfplumber fallback; add optional OCR mode for scanned pages |
| Provider API key not set | Check at startup; print provider-specific message (`ANTHROPIC_API_KEY` or `OPENAI_API_KEY` missing) |
