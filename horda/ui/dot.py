"""The coloured dot that says to which VM something belongs."""

from functools import cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

SIZE = 64
"""Pixels across. Qt shrinks it to the size of an icon, which is enough for a screen that has four
pixels for one."""
RADIUS = SIZE * 3 / 8
"""Not to the edge: an icon has a margin, and a dot as big as an icon looks bigger than one."""
NO_COLOUR = "#8a8a8a"
"""A grey that shows on the light background and on the dark one."""


@cache
def dot(colour: str) -> QIcon:
    """A disc of `#rrggbb`."""
    pixmap, painter = _canvas()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colour))
    painter.drawEllipse(_circle(0))
    painter.end()
    return QIcon(pixmap)


@cache
def ring() -> QIcon:
    """Where a dot would be, for a VM without a colour."""
    width = SIZE / 12
    pixmap, painter = _canvas()
    painter.setPen(QPen(QColor(NO_COLOUR), width))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(_circle(width / 2))
    painter.end()
    return QIcon(pixmap)


def _canvas() -> tuple[QPixmap, QPainter]:
    pixmap = QPixmap(SIZE, SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    return pixmap, painter


def _circle(inset: float) -> QRectF:
    """The dot's circle, `inset` pixels smaller all round."""
    corner = SIZE / 2 - RADIUS + inset
    return QRectF(corner, corner, 2 * (RADIUS - inset), 2 * (RADIUS - inset))
