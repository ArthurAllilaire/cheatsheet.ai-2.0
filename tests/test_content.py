from pathlib import Path

from examcram.extract.content import ContentFile, Section, slugify


def test_slugify():
    assert slugify("Fourier Transforms!") == "fourier-transforms"


def test_content_roundtrip(tmp_path: Path):
    path = tmp_path / "CONTENT.md"
    c = ContentFile(
        [
            Section(
                id="linear-algebra",
                heading="Linear Algebra",
                body="## Linear Algebra\nA x = b",
                sources=["lec1.pdf"],
                updated="2026-03-10",
            )
        ]
    )
    c.save(path)

    loaded = ContentFile.load(path)
    sec = loaded.get_section("linear-algebra")
    assert sec is not None
    assert sec.heading == "Linear Algebra"
    assert "A x = b" in sec.body


def test_upsert_existing_and_new(tmp_path: Path):
    path = tmp_path / "CONTENT.md"
    c = ContentFile([])
    c.upsert_section("s1", "S1", "## S1\nold", ["a.pdf"])
    c.save(path)

    loaded = ContentFile.load(path)
    loaded.upsert_section("s1", "S1", "## S1\nnew", ["b.pdf"])
    loaded.upsert_section("s2", "S2", "## S2\nhello", ["c.pdf"])
    loaded.save(path)

    text = path.read_text(encoding="utf-8")
    assert "## S1\nnew" in text
    assert "## S2\nhello" in text


def test_to_markdown_strips_comments(tmp_path: Path):
    path = tmp_path / "CONTENT.md"
    c = ContentFile([])
    c.upsert_section("topic", "Topic", "## Topic\nBody", ["a.pdf"])
    c.save(path)

    loaded = ContentFile.load(path)
    markdown = loaded.to_markdown()
    assert "<!-- examcram:" not in markdown
    assert "## Topic" in markdown
