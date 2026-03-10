from examcram.layout.renderer import parse_content, render_tex


def test_parse_content_blocks():
    md = """
<!-- examcram:section id=\"x\" source=\"a\" updated=\"2026-03-10\" -->
## Topic
Paragraph with $x+y$.

$$
a^2+b^2=c^2
$$

```python
print('hi')
```

![diag](images/foo.png)
<!-- examcram:end -->
""".strip()
    sections = parse_content(md)
    assert len(sections) == 1
    s = sections[0]
    assert s.heading == "Topic"
    types = [b.type for b in s.blocks]
    assert "para" in types
    assert "math" in types
    assert "code" in types
    assert "figure" in types


def test_render_tex_contains_structure():
    md = "## A\nhello"
    sections = parse_content(md)
    tex = render_tex(
        sections,
        {"font_size": 5, "columns": 6, "orientation": "landscape", "code_style": "listings"},
    )
    assert "\\begin{multicols}{6}" in tex
    assert "\\subsection*{A}" in tex
