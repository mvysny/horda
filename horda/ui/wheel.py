"""The wheel that turns on the tab of a program that works."""

import time

from PySide6.QtCore import QPointF, QSize, Qt, QTimerEvent
from PySide6.QtGui import QHideEvent, QPainter, QPaintEvent, QPen, QShowEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from horda.ui.tint import text_colour

SIZE = 16
"""As an icon's."""

SPOKES = 8

STEP_MSEC = 125
"""How long the wheel stands between two steps, of a spoke each: a turn a second. An agent works for
hours, and each step draws a part of the window anew, so it takes no more steps than it needs to
look like a wheel."""


class Wheel(QWidget):
    """Spokes in the colour of the window's text, one of them full and those behind it ever paler;
    the full one moves on while the wheel is shown. All wheels stand alike, by the clock."""

    def __init__(self) -> None:
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._timer = 0
        """Qt's id of what turns it; 0 while it is hidden."""

    def sizeHint(self) -> QSize:
        return QSize(SIZE, SIZE).grownBy(self.contentsMargins())

    @property
    def turns(self) -> bool:
        return self._timer != 0

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._timer:
            self._timer = self.startTimer(STEP_MSEC)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        if self._timer:
            self.killTimer(self._timer)
            self._timer = 0

    def timerEvent(self, event: QTimerEvent) -> None:
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        full = int(time.monotonic() * 1000 / STEP_MSEC) % SPOKES
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.contentsRect().toRectF().center())
        colour = text_colour()
        for behind in range(SPOKES):
            colour.setAlphaF(max(0.15, 1 - behind / (SPOKES - 2)))
            painter.save()
            painter.rotate((full - behind) * 360 / SPOKES)
            painter.setPen(QPen(colour, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(0, -3.2), QPointF(0, -6))
            painter.restore()
        painter.end()
