from pathlib import Path

from examcram.extract.ingest import copy_images, parse_image, parse_md, resolve_inputs


def test_resolve_inputs_file_and_dir(tmp_path: Path):
    a = tmp_path / "a.md"
    b = tmp_path / "b.pdf"
    hidden_dir = tmp_path / ".hidden"
    hidden_dir.mkdir()
    hidden_file = hidden_dir / "x.md"
    hidden_file.write_text("hidden", encoding="utf-8")

    a.write_text("# a", encoding="utf-8")
    b.write_bytes(b"%PDF")

    resolved = resolve_inputs([a, tmp_path])
    assert a.resolve() in resolved
    assert b.resolve() in resolved
    assert hidden_file.resolve() not in resolved


def test_parse_md(tmp_path: Path):
    p = tmp_path / "note.md"
    p.write_text("hello", encoding="utf-8")
    doc = parse_md(p)
    assert doc.text == "hello"
    assert doc.images == []


def test_parse_image_and_copy(tmp_path: Path):
    p = tmp_path / "img.png"
    p.write_bytes(b"PNGDATA")
    doc = parse_image(p)
    refs = copy_images([doc], tmp_path / "images")
    assert refs and refs[0].startswith("images/")
    assert (tmp_path / refs[0]).exists()
