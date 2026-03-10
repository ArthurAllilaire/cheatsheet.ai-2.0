from pathlib import Path

from examcram.extract.ingest import ParsedDocument
from examcram.extract.llm import chunk_text, docs_to_chunks, extract_map_reduce


class FakeProvider:
    def count_tokens(self, text: str, model: str) -> int:
        return len(text) // 4

    def generate(self, system: str, user: str, model: str) -> str:
        if "Merge and deduplicate this file" in user:
            return "## File Summary\ncontent"
        if "Merge and deduplicate these extracted notes" in user:
            return "## Final\nresult"
        return "## Map\nchunk"


def test_chunk_text():
    text = "a" * 20000
    chunks = chunk_text(text, chunk_chars=8000, overlap_chars=100)
    assert len(chunks) >= 3


def test_docs_to_chunks(tmp_path: Path):
    doc = ParsedDocument(text="abc", images=[], source=tmp_path / "a.md")
    chunks = docs_to_chunks([doc])
    assert len(chunks) == 1
    assert chunks[0].source == "a.md"


def test_extract_map_reduce(tmp_path: Path):
    docs = [
        ParsedDocument(text="one", images=[], source=tmp_path / "a.md"),
        ParsedDocument(text="two", images=[], source=tmp_path / "b.md"),
    ]
    out = extract_map_reduce(docs, "sys", None, FakeProvider(), "fake")
    assert "## Final" in out
