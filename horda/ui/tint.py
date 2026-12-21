"""A VM's colour on what belongs to it: its groups of tabs, and the pill with its name on its
folders; and the text's colour on a symbolic icon."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QLabel

from horda import state


def rgba(colour: str | QColor, alpha: float) -> str:
    """`#rrggbb`, or a colour of the palette, at `alpha`, as a style sheet writes it."""
    colour = _checked(colour)
    return f"rgba({colour.red()}, {colour.green()}, {colour.blue()}, {alpha})"


def mix(base: QColor, colour: str | QColor, share: float) -> QColor:
    """`base` with `share` of `colour`, `#rrggbb` or a colour of the palette, mixed in, as a layer
    of `colour` that deep over it shows."""
    colour = _checked(colour)
    return QColor.fromRgbF(
        base.redF() + (colour.redF() - base.redF()) * share,
        base.greenF() + (colour.greenF() - base.greenF()) * share,
        base.blueF() + (colour.blueF() - base.blueF()) * share,
    )


def _checked(colour: str | QColor) -> QColor:
    if isinstance(colour, str):
        # Checked again: it becomes part of a style sheet.
        assert state.COLOUR.fullmatch(colour), colour
        return QColor(colour)
    return colour


def text_colour() -> QColor:
    """The colour of the window's text, as the application's palette has it: a widget's own
    palette is its style sheet's once it is shown, and a frame's text there is grey on GNOME
    (R_qt_style_sheets)."""
    return QApplication.palette().color(QPalette.ColorRole.WindowText)


def window_colour() -> QColor:
    """The window's own colour, as the application's palette has it: a widget's palette has its
    style sheet's background in its place."""
    return QApplication.palette().color(QPalette.ColorRole.Window)


def symbolic(pixmap: QPixmap) -> QIcon:
    """The pixmap's shape in the colour of the window's text, as GTK draws a symbolic icon: Qt
    draws the file's own colours. Empty if the pixmap is."""
    if pixmap.isNull():
        return QIcon()
    tinted = QPixmap(pixmap)
    painter = QPainter(tinted)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(tinted.rect(), QApplication.palette().windowText())
    painter.end()
    return QIcon(tinted)


class Pill(QLabel):
    """The text, plain and never markup, on a pill tinted with a VM's colour, `#rrggbb`, or grey
    for None; about as deep as the band of the VM's groups, so that it looks like the group its
    folder opens in."""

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
        background = rgba(text_colour(), 0.10) if colour is None else rgba(colour, 0.30)
        self.setStyleSheet(
            f"QLabel {{ padding: 3px 10px; border-radius: 10px; background: {background}; }}"
        )
