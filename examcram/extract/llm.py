"""Provider-agnostic LLM extraction (OpenAI + Anthropic)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import time
from typing import Protocol

from examcram.extract.ingest import ParsedDocument

DEFAULT_PROMPT = """You are extracting content for a university exam cheatsheet.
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
"""


class LLMProvider(Protocol):
    def count_tokens(self, text: str, model: str) -> int: ...

    def generate(self, system: str, user: str, model: str) -> str: ...


@dataclass
class AnthropicProvider:
    api_key: str
    max_retries: int = 3

    def __post_init__(self) -> None:
        try:
            from anthropic import Anthropic
        except Exception as exc:  # pragma: no cover
            raise RuntimeError("anthropic package is required") from exc
        self.client = Anthropic(api_key=self.api_key)

    def count_tokens(self, text: str, model: str) -> int:
        # Token counter API may vary; fallback rough estimator.
        try:
            resp = self.client.messages.count_tokens(
                model=model,
                messages=[{"role": "user", "content": text}],
            )
            return int(resp.input_tokens)
        except Exception:
            return max(1, len(text) // 4)

    def generate(self, system: str, user: str, model: str) -> str:
        wait = 1.0
        for attempt in range(self.max_retries):
            try:
                resp = self.client.messages.create(
                    model=model,
                    max_tokens=4000,
                    system=system,
                    messages=[{"role": "user", "content": user}],
                )
                return "".join(
                    c.text for c in resp.content if getattr(c, "type", "") == "text"
                )
            except Exception:
                if attempt == self.max_retries - 1:
                    raise
                time.sleep(wait)
                wait *= 2
        raise RuntimeError("Unreachable")


@dataclass
class OpenAIProvider:
    api_key: str
    max_retries: int = 3

    def __post_init__(self) -> None:
        try:
            from openai import OpenAI
        except Exception as exc:  # pragma: no cover
            raise RuntimeError("openai package is required") from exc
        self.client = OpenAI(api_key=self.api_key)

    def count_tokens(self, text: str, model: str) -> int:
        try:
            import tiktoken

            enc = tiktoken.get_encoding("cl100k_base")
            return len(enc.encode(text))
        except Exception:
            return max(1, len(text) // 4)

    def generate(self, system: str, user: str, model: str) -> str:
        wait = 1.0
        for attempt in range(self.max_retries):
            try:
                # Use chat completions for broad compatibility.
                resp = self.client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                )
                return resp.choices[0].message.content or ""
            except Exception:
                if attempt == self.max_retries - 1:
                    raise
                time.sleep(wait)
                wait *= 2
        raise RuntimeError("Unreachable")


@dataclass
class Chunk:
    source: str
    text: str


def load_prompt(path: Path | None) -> str:
    if path is None:
        return DEFAULT_PROMPT
    return path.read_text(encoding="utf-8")


def get_provider(provider: str) -> LLMProvider:
    choice = provider.lower().strip()
    if choice == "anthropic":
        key = os.getenv("ANTHROPIC_API_KEY", "")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        return AnthropicProvider(api_key=key)
    if choice == "openai":
        key = os.getenv("OPENAI_API_KEY", "")
        if not key:
            raise RuntimeError("OPENAI_API_KEY not set")
        return OpenAIProvider(api_key=key)
    raise ValueError(f"Unsupported provider: {provider}")


def chunk_text(text: str, chunk_chars: int = 8000, overlap_chars: int = 400) -> list[str]:
    clean = text.strip()
    if not clean:
        return []
    if len(clean) <= chunk_chars:
        return [clean]
    out: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_chars)
        out.append(clean[start:end])
        if end >= len(clean):
            break
        start = max(0, end - overlap_chars)
    return out


def docs_to_chunks(docs: list[ParsedDocument]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in docs:
        for chunk in chunk_text(doc.text):
            chunks.append(Chunk(source=doc.source.name, text=chunk))
    return chunks


def _section_instruction(section: str | None) -> str:
    if not section:
        return ""
    return (
        f"\nFocus only on content relevant to: {section}. "
        f"Output a single ## {section} heading."
    )


def _map_prompt(chunk: Chunk, section: str | None) -> str:
    return (
        f"Source: {chunk.source}\n"
        f"{chunk.text}\n\n"
        "Extract only factual, exam-relevant notes with LaTeX math syntax."
        + _section_instruction(section)
    )


def _reduce_prompt(mapped: list[str], section: str | None) -> str:
    joined = "\n\n---\n\n".join(mapped)
    return (
        "Merge and deduplicate these extracted notes into structured markdown with ## and ### headings.\n"
        "Preserve formulas in LaTeX syntax."
        + _section_instruction(section)
        + "\n\n"
        + joined
    )


def extract_map_reduce(
    docs: list[ParsedDocument],
    system_prompt: str,
    section: str | None,
    provider: LLMProvider,
    model: str,
) -> str:
    chunks = docs_to_chunks(docs)
    if not chunks:
        return ""

    mapped: list[str] = []
    for chunk in chunks:
        user = _map_prompt(chunk, section)
        _ = provider.count_tokens(user, model)
        mapped.append(provider.generate(system_prompt, user, model))

    # Reduce-1 per file
    per_file: dict[str, list[str]] = {}
    for chunk, mapped_output in zip(chunks, mapped):
        per_file.setdefault(chunk.source, []).append(mapped_output)

    file_reduced: list[str] = []
    for source, outputs in per_file.items():
        user = (
            f"Source file: {source}\n"
            "Merge and deduplicate this file's mapped extraction while preserving formulas and headings.\n\n"
            + "\n\n".join(outputs)
        )
        file_reduced.append(provider.generate(system_prompt, user, model))

    # Reduce-2 global
    final_user = _reduce_prompt(file_reduced, section)
    _ = provider.count_tokens(final_user, model)
    return provider.generate(system_prompt, final_user, model)


def extract(
    docs: list[ParsedDocument],
    prompt_path: Path | None,
    section: str | None,
    provider_name: str,
    model: str,
) -> str:
    provider = get_provider(provider_name)
    system_prompt = load_prompt(prompt_path)
    return extract_map_reduce(docs, system_prompt, section, provider, model)
