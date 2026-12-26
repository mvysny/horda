"""How much of its processors a host uses."""

from PySide6.QtGui import QColor, QPaintEvent, QPalette
from PySide6.QtWidgets import QProgressBar, QStyle, QStyleOptionProgressBar, QStylePainter

from horda.ui.rows import tooltip

FULL = 1000
"""What a full meter counts."""
PALE = 0.3
"""How much of the solid bar's colour the pale one has."""


class CpuMeter(QProgressBar):
    """The share of all its cores that a host uses, as a solid bar, and before it a pale one that is
    full at one core's worth of work, whichever cores do it: a stray process on a host of 24 cores
    is 4% of them, which the solid bar alone hardly shows. See D_cpu_meter."""

    def __init__(self) -> None:
        super().__init__()
        self._pale = 0.0
        """How far the pale bar goes, 0 to 1."""
        self.setRange(0, FULL)
        self.setToolTip(tooltip("The pale bar is full at one core's worth of work"))
        self.clear()

    def clear(self) -> None:
        """Nothing is known of the host."""
        self._pale = 0.0
        self.setValue(0)  # with no value, it would show no text at all
        self.setFormat("CPU")
        self.update()

    def show_use(self, used: float, cores: int) -> None:
        """`used` of the host's `cores` are busy: 1.0 is one at work all the time, or two half of
        it."""
        self._pale = min(used, 1.0)
        self.setValue(round(used / cores * FULL))
        self.setFormat(f"CPU {used:.1f} of {cores} core{'s' * (cores != 1)}")
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """As QProgressBar's own, with the pale bar under the solid one."""
        option = QStyleOptionProgressBar()
        self.initStyleOption(option)
        painter = QStylePainter(self)
        painter.drawControl(QStyle.ControlElement.CE_ProgressBarGroove, option)
        inside = self.style().subElementRect(
            QStyle.SubElement.SE_ProgressBarContents, option, self
        ).adjusted(1, 1, -1, -1)  # fmt: skip
        inside.setWidth(round(inside.width() * self._pale))
        colour = QColor(self.palette().color(QPalette.ColorRole.Highlight))
        colour.setAlphaF(PALE)
        painter.fillRect(inside, colour)
        painter.drawControl(QStyle.ControlElement.CE_ProgressBarContents, option)
        painter.drawControl(QStyle.ControlElement.CE_ProgressBarLabel, option)
