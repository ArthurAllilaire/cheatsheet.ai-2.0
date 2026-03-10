from examcram.utils.latex_escape import latex_escape


def test_escape_all_special_chars():
    raw = r"\\ & % $ # _ { } ~ ^"
    out = latex_escape(raw)
    assert r"\textbackslash{}\textbackslash{}" in out
    assert r"\&" in out
    assert r"\%" in out
    assert r"\$" in out
    assert r"\#" in out
    assert r"\_" in out
    assert r"\{" in out
    assert r"\}" in out
    assert r"\textasciitilde{}" in out
    assert r"\^{}" in out


def test_escape_empty():
    assert latex_escape("") == ""


def test_unicode_passthrough():
    assert latex_escape("αβγ") == "αβγ"
