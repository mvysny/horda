"""A VM's colour on what belongs to it: its tabs, and the pill with its name on its folders."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QLabel, QWidget

from horda import state


def rgba(colour: str | QColor, alpha: float) -> str:
    """`#rrggbb`, or a colour of the palette, at `alpha`, as a style sheet writes it."""
    if isinstance(colour, str):
        # Checked again: it becomes part of the style sheet.
        assert state.COLOUR.fullmatch(colour), colour
        colour = QColor(colour)
    return f"rgba({colour.red()}, {colour.green()}, {colour.blue()}, {alpha})"


def text_colour(widget: QWidget) -> QColor:
    return widget.palette().color(QPalette.ColorRole.WindowText)


class Pill(QLabel):
    """The text, plain and never markup, on a pill tinted with a VM's colour, `#rrggbb`, or grey
    for None; about as deep as the tab that is shown, so that it looks like the tab its folder
    opens in."""

    def __init__(self, text: str, colour: str | None) -> None:
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        font = self.font()
        font.setWeight(QFont.Weight.DemiBold)
        font.setPointSizeF(font.pointSizeF() * 0.85)
        self.setFont(font)
        self.tint: str | None = None
        """The colour it has."""
        self.paint(colour)

    def paint(self, colour: str | None) -> None:
        """The VM's colour, which the user changed."""
        self.tint = colour
        background = rgba(text_colour(self), 0.10) if colour is None else rgba(colour, 0.30)
        self.setStyleSheet(
            f"QLabel {{ padding: 3px 10px; border-radius: 10px; background: {background}; }}"
        )
