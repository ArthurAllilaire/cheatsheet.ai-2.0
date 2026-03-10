"""LaTeX escaping helpers for non-math user text."""

from __future__ import annotations

REPLACEMENTS: dict[str, str] = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\^{}",
}


def latex_escape(text: str) -> str:
    """Escape special LaTeX characters in plain text.

    Math/code blocks should bypass this function.
    """
    return "".join(REPLACEMENTS.get(ch, ch) for ch in text)
