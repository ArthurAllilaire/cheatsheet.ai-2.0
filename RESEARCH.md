# ExamCram Research Notes (Web-Validated)

Validated on **2026-03-10** against primary documentation and project-maintainer sources.

## Scope
This document evaluates alternatives for the five open questions from `SPEC.md`, with evidence-backed recommendations for a v1 CLI release.

---

## 1) Stage 2 Renderer: LaTeX vs Typst vs HTML->PDF

### Option A: LaTeX -> PDF
Pros:
- Mature ecosystem for math and dense print layout control.
- Strong control over pagination and multi-column output.
- `.tex` output is directly editable by advanced users.

Cons:
- Template/package complexity can be high.
- Toolchain ergonomics vary by engine/distribution.

Evidence:
- Pandoc still defaults to a LaTeX pipeline for PDF generation, which reflects ecosystem maturity. [S1]

### Option B: Typst -> PDF
Pros:
- Native PDF workflow in CLI (`typst compile` outputs PDF by default).
- Tagged PDF behavior is on by default, improving baseline accessibility.
- Modern language and high compilation speed in practice.

Cons:
- Smaller package ecosystem than LaTeX for niche/legacy formatting edge cases.
- Fewer battle-tested recipes for ultra-dense exam cheatsheet layouts.

Evidence:
- Typst docs confirm PDF default output and default tagged-PDF behavior. [S2]

### Option C: HTML/CSS -> PDF (WeasyPrint/Chromium paths)
Pros:
- Easy generation from markdown + templates.
- Familiar CSS authoring model.

Cons:
- WeasyPrint explicitly does not execute JavaScript, so browser-style MathJax runtime workflows are not directly available inside renderer execution.
- WeasyPrint feature docs (v52.5) note fragmentation limits for columns (`break-*` support for pages, not columns/regions), which is risky for strict dense-column control.

Evidence:
- WeasyPrint scope includes “no JavaScript.” [S3]
- WeasyPrint features page documents column/page break support boundaries. [S4]
- MathJax is a JavaScript rendering engine; KaTeX also has JS-centric auto-render paths. [S5][S6]

### Recommendation
Use **LaTeX as the v1 primary backend**.

Inference from sources:
- For a fixed 2-page dense sheet with heavy math, LaTeX currently offers the lowest layout risk and strongest established tooling.
- Keep a clean intermediate representation so Typst can be added as a secondary backend in v2.

---

## 2) Extraction Stack: PyMuPDF vs pdfplumber vs Marker vs Mathpix

### Option A: PyMuPDF
Pros:
- Fast extraction paths for text and embedded images across document types.
- Built-in OCR pathway exists (via Tesseract integration hooks).

Cons:
- Reading-order reconstruction can still need heuristics on complex layouts.
- OCR is documented as much slower than normal text extraction, so should be selective.

Evidence:
- PyMuPDF documents text/image extraction APIs and OCR flow. [S7][S8]
- OCR is explicitly noted as roughly three orders of magnitude slower than standard extraction. [S8]

### Option B: pdfplumber
Pros:
- Detailed character/geometry introspection and table extraction tooling.
- Useful as a fallback/diagnostic parser for hard PDFs.

Cons:
- Project README states it works best on machine-generated (not scanned) PDFs.

Evidence:
- pdfplumber README statements on strengths and scanned-PDF caveat. [S9]

### Option C: Marker
Pros:
- Strong end-to-end conversion to markdown/JSON/chunks/HTML.
- Explicit support claims for equations, inline math, tables, images, and optional LLM enhancement.

Cons:
- Operational complexity is higher than simple parser stacks.
- License model for OSS self-hosting is GPL-3.0, which may affect distribution choices.

Evidence:
- Marker README + repo metadata. [S10]

### Option D: Mathpix API
Pros:
- OCR targeted at STEM content, including math-heavy material.
- Outputs Mathpix Markdown and supports conversion toward LaTeX/HTML/PDF/etc.

Cons:
- External API dependency (cost, latency, privacy, network).

Evidence:
- Mathpix docs overview. [S11]

### Recommendation
Use **PyMuPDF as primary parser**, with controlled fallback strategy:
1. Default extraction via PyMuPDF.
2. Fallback to pdfplumber for specific problematic pages/files.
3. Optional OCR mode (PyMuPDF OCR or Mathpix) for scan-heavy sources.

Inference from sources:
- This gives best v1 speed/complexity tradeoff while preserving recovery paths for hard inputs.

---

## 3) LLM Context Strategy: Chunking vs Map-Reduce vs RAG

### Evidence baseline
Anthropic documents strict context-window handling (validation errors on overflow in newer models) and recommends using token counting to plan requests. [S12]

### Assessment
- Single-pass full-corpus prompting has high overflow and cost risk on 5-10 heterogeneous docs.
- RAG can help retrieval-heavy interactive UX, but adds infra and tuning burden for v1 batch CLI.
- Hierarchical chunking + map-reduce is simpler to implement and aligns with deterministic batch output.

### Recommendation
Use **hierarchical map-reduce for v1**:
1. Chunk each file by page/section with overlap.
2. Map extraction per chunk into typed fields (defs, theorems, formulas, worked examples, figure refs).
3. Reduce at file level, then global reduce into `CONTENT.md`.
4. Cache by `(file_hash, extraction_prompt_hash)` for subset re-runs.
5. Use token counting before calls and cap per-stage token budgets.

Inference from sources:
- Given hard context limits and token-cost sensitivity, map-reduce is the pragmatic v1 design; RAG is better deferred to interactive v2 workflows.

---

## 4) Compiler Engine: Tectonic vs pdflatex vs xelatex

### Tectonic
Pros:
- First run downloads needed support files and caches them.
- Default behavior avoids writing intermediates to disk unless requested.
- Includes an offline mode (`--only-cached`) after cache priming.

Cons:
- First run may be slower and network-dependent.
- V2 CLI remains explicit (`-X`) in current docs.

Evidence:
- Tectonic book and CLI reference pages. [S13][S14]

### pdflatex
Pros:
- Extremely stable and ubiquitous.
- Direct PDF output and mature microtype ecosystem.

Cons:
- Full distribution setup burden can be heavy for novice environments.
- Less modern Unicode/font ergonomics than Xe/Lua families.

Evidence:
- TUG pdfTeX application page. [S15]

### xelatex
Pros:
- Unicode and OpenType support are core strengths.

Cons:
- LaTeX Project (2024-11-01 post) states XeTeX support is moving to best-effort for new LaTeX tagging-related feature work.

Evidence:
- XeTeX project page + LaTeX project release note (dated 2024-11-01). [S16][S17]

### Recommendation
Use **Tectonic as v1 default**, with expert override for local engines.

Inference from sources:
- Tectonic offers the best “works-out-of-the-box” CLI UX for students while preserving reproducible-ish builds and minimal manual TeX setup.

---

## 5) Code Blocks at 5-6pt: minted vs listings vs verbatim

### minted
Pros:
- Rich highlighting; modern versions bundle `latexminted` + Python dependencies including Pygments in TeX package installations.
- On TeX Live 2024+, docs indicate `-shell-escape` is typically no longer required for standard usage.

Cons:
- Still depends on a Python runtime (`Python 3.8+`) and distribution-specific permissions in some setups.
- More moving parts than pure-TeX options.

Evidence:
- Minted package docs (2025 series). [S18]

### listings
Pros:
- Pure LaTeX package, no external runtime in standard use.
- Stable, widely available, simpler CI/runtime footprint.

Cons:
- Lower highlight fidelity than minted in many languages/themes.

Evidence:
- Listings package documentation. [S19]

### verbatim
Pros:
- Lowest complexity and highest robustness.

Cons:
- No syntax coloring and weaker scanability.

### Recommendation
Use **`listings` as v1 default** with configurable modes:
- `--code-style plain` -> `verbatim`
- `--code-style listings` -> `listings` (default)
- `--code-style minted` -> optional advanced mode

Inference from sources:
- Minted is more viable than before (modern TeX Live improvements), but `listings` still wins on portability and low-friction default behavior.

---

## Consolidated v1 Direction
- Stage 2 backend: **LaTeX**
- Compiler: **Tectonic** default
- Extraction: **PyMuPDF primary**, targeted fallbacks
- LLM orchestration: **hierarchical map-reduce + cache**
- Code blocks: **`listings` default**, `minted` optional advanced

---

## Sources
- [S1] Pandoc manual (PDF generation defaults): https://pandoc.org/MANUAL.html
- [S2] Typst PDF reference: https://typst.app/docs/reference/pdf/
- [S3] WeasyPrint “Going Further” (scope/no JavaScript): https://doc.courtbouillon.org/weasyprint/v65.1/going_further.html
- [S4] WeasyPrint features (column/page fragmentation support notes): https://doc.courtbouillon.org/weasyprint/v52.5/features.html
- [S5] MathJax docs (JS engine): https://docs.mathjax.org/
- [S6] KaTeX docs (server-side + auto-render): https://katex.org/docs/api
- [S7] PyMuPDF image extraction docs: https://pymupdf.readthedocs.io/en/latest/recipes-images.html
- [S8] PyMuPDF OCR docs: https://pymupdf.readthedocs.io/en/latest/recipes-ocr.html
- [S9] pdfplumber README: https://github.com/jsvine/pdfplumber
- [S10] Marker README/repo metadata: https://github.com/datalab-to/marker
- [S11] Mathpix docs: https://docs.mathpix.com/
- [S12] Anthropic context windows docs: https://platform.claude.com/docs/en/build-with-claude/context-windows
- [S13] Tectonic getting started: https://tectonic-typesetting.github.io/book/latest/getting-started/first-document.html
- [S14] Tectonic build command reference: https://tectonic-typesetting.github.io/book/latest/v2cli/build.html
- [S15] TUG pdfTeX page: https://www.tug.org/applications/pdftex/
- [S16] XeTeX project page: https://xetex.sourceforge.net/
- [S17] LaTeX release note on engine support (2024-11-01): https://www.latex-project.org/news/2024/11/01/issue40-of-latex2e-released/
- [S18] Minted docs (CTAN): https://tug.ctan.org/macros/latex/contrib/minted/minted.pdf
- [S19] Listings docs (CTAN): https://tug.ctan.org/macros/latex/contrib/listings/listings.pdf
