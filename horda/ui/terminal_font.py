"""The terminals' font, as Pango describes it, which GNOME's settings and the state file keep, and
as Qt has it."""

import re

from PySide6.QtGui import QFont


def qt_font(description: str) -> QFont:
    """A font as Pango describes it: the family, styles, and the size last, such as
    `DejaVu Sans Mono Bold 11`."""
    words = description.split()
    size = 10.0
    if words and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", words[-1]):
        size = float(words.pop())
    font = QFont()
    while words and words[-1].lower() in ("bold", "italic", "oblique", "regular", "book"):
        style = words.pop().lower()
        font.setBold(font.bold() or style == "bold")
        font.setItalic(font.italic() or style in ("italic", "oblique"))
    font.setFamily(" ".join(words) or "Monospace")
    font.setStyleHint(QFont.StyleHint.TypeWriter)
    font.setFixedPitch(True)
    font.setPointSizeF(size)
    return font


def describe_font(font: QFont) -> str:
    """The font as Pango describes it, which `qt_font` reads back: the family, Bold and Italic if
    it is, and the size in points, such as `DejaVu Sans Mono Bold 11`."""
    words = [font.family()]
    words += ["Bold"] if font.bold() else []
    words += ["Italic"] if font.italic() else []
    return " ".join([*words, f"{font.pointSizeF():g}"])
