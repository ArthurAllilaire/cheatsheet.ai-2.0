# ExamCram

ExamCram is a CLI tool that turns mixed study materials into a dense, print-ready exam cheatsheet.

Pipeline:
1. `extract` ingests files and generates structured `CONTENT.md` using an LLM.
2. `layout` renders `CONTENT.md` to LaTeX and compiles PDF.
3. `build` runs both stages end-to-end.

## Features

- Mixed input support: `.pdf`, `.docx`, `.md`, `.jpg`, `.jpeg`, `.png`
- Provider support: Anthropic and OpenAI
- Section-targeted re-extraction (`--section`)
- LaTeX-based dense layout with configurable columns/font size/orientation
- Editable intermediate outputs (`CONTENT.md`, `sheet.tex`)

## Requirements

- Python `>=3.10`
- API key for one provider:
  - `ANTHROPIC_API_KEY` for Anthropic
  - `OPENAI_API_KEY` for OpenAI
- `tectonic` on `PATH` (recommended), or allow ExamCram to auto-download it on first layout/build run

## Getting Started

### 1. Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2. Set your LLM API key

Anthropic:
```bash
export ANTHROPIC_API_KEY="your-key"
```

OpenAI:
```bash
export OPENAI_API_KEY="your-key"
```

### 3. Check CLI is installed

```bash
examcram --help
```

### 4. Create a cheatsheet (end-to-end)

```bash
examcram build notes/ --provider anthropic --model claude-sonnet-4-5 --output examcram-output
```

Outputs:
- `examcram-output/CONTENT.md`
- `examcram-output/sheet.tex`
- `examcram-output/sheet.pdf`

## CLI Usage

### `extract`

Generate or update `CONTENT.md` from source files.

```bash
examcram extract <inputs...> [OPTIONS]
```

Examples:

```bash
# Full extraction from directory
examcram extract notes/ --provider openai --model gpt-5

# Mix directory and direct file
examcram extract notes/ important-diagram.png --provider anthropic

# Restrict files discovered in directory
examcram extract notes/ --glob "*.pdf"

# Focus and patch one section only
examcram extract notes/ --section "Fourier Transforms" --provider openai

# Custom prompt file
examcram extract notes/ --prompt prompt.txt
```

Common options:
- `--provider anthropic|openai`
- `--model MODEL`
- `--prompt PATH`
- `--section "Section Name"`
- `--output PATH` (default: `examcram-output/CONTENT.md`)
- `--glob "*.pdf"`
- `--verbose`

### `layout`

Render `CONTENT.md` to LaTeX + PDF.

```bash
examcram layout [CONTENT.md] [OPTIONS]
```

Examples:

```bash
# Default layout from standard path
examcram layout

# Custom layout controls
examcram layout examcram-output/CONTENT.md \
  --columns 6 \
  --orientation landscape \
  --font-size 5 \
  --code-style listings \
  --output examcram-output/sheet

# No images
examcram layout examcram-output/CONTENT.md --no-images

# Custom section ordering
examcram layout examcram-output/CONTENT.md --section-order "Calculus,Linear Algebra,Probability"
```

Common options:
- `--columns N`
- `--orientation landscape|portrait`
- `--font-size N`
- `--code-style listings|plain|minted`
- `--no-images`
- `--section-order a,b,c`
- `--output PATH` (base path; writes `.tex` and `.pdf`)

### `build`

Run extract + layout in one command.

```bash
examcram build <inputs...> [OPTIONS]
```

Example:

```bash
examcram build notes/ \
  --provider anthropic \
  --model claude-sonnet-4-5 \
  --columns 6 \
  --font-size 5 \
  --output examcram-output
```

### `config`

Show effective config values:

```bash
examcram config
```

Default config file is created automatically. If the home config directory is not writable, ExamCram falls back to a local workspace config under `.examcram/config.toml`.

## Typical Workflow

1. Run extraction:
   ```bash
   examcram extract notes/ --provider anthropic
   ```
2. Manually edit `examcram-output/CONTENT.md`.
3. Re-extract a weak section:
   ```bash
   examcram extract notes/ --section "Eigenvalues" --provider anthropic
   ```
4. Render final sheet:
   ```bash
   examcram layout examcram-output/CONTENT.md
   ```
5. Optionally tweak `sheet.tex` and re-run `layout`.

## Troubleshooting

- `ANTHROPIC_API_KEY not set` / `OPENAI_API_KEY not set`:
  set the matching env var for `--provider`.
- `tectonic not found` or download failures:
  install `tectonic` manually and ensure it is on `PATH`.
- Missing images warning:
  fix broken `![...](images/...)` links in `CONTENT.md` or re-run extract.
- Overflow warning (`>2 pages`):
  increase columns or lower font size.

## Development

Run tests:

```bash
python3 -m pytest -q
```

Type-check/compile sanity:

```bash
python3 -m compileall examcram tests
```
