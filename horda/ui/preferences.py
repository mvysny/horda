"""Horda's preferences."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QVBoxLayout, QWidget

from horda.gpu import Gpu
from horda.guard import Guard
from horda.state import StateError
from horda.ui.rows import dim, heading, label

ONLY_CLEAN = "Connect only to VMs that no other VM can pose as"

ONLY_CLEAN_DETAIL = (
    "Needs libvirt's clean-traffic filter with a fixed IP on every VM of the box's network;"
    " virtui's health check adds it."
)

GPU = "Draw pages with the GPU"

GPU_DETAIL = (
    "Chromium's hardware acceleration, in Qt WebEngine. Off, the processor alone draws"
    " code-server's pages, which may be slower. Counts from Horda's next start."
)


class Preferences(QDialog):
    """Whether Horda connects to a VM whose network lets another VM pose as it, see horda.guard,
    and whether Qt WebEngine draws the pages with the GPU, see horda.gpu.

    The first counts from the next connection on, the second from Horda's next start. If the state
    file can't keep one, the dialog says so under it. Escape closes it.
    """

    def __init__(self, guard: Guard, gpu: Gpu, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(560)
        page = QVBoxLayout(self)
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(18)
        page.addWidget(heading("Advanced"))
        lost = "This is gone once Horda ends"
        page.addWidget(
            _Switch(ONLY_CLEAN, ONLY_CLEAN_DETAIL, guard.only_clean, guard.set_only_clean, lost)
        )
        lost = "Horda can't keep this, so it changes nothing"
        page.addWidget(_Switch(GPU, GPU_DETAIL, gpu.wanted, gpu.want, lost))
        page.addStretch(1)


class _Switch(QWidget):
    """A switch that `keep` keeps each time it is turned. If that raises StateError or OSError,
    it says so under the switch: `lost`, and why."""

    def __init__(
        self, title: str, detail: str, on: bool, keep: Callable[[bool], None], lost: str
    ) -> None:
        super().__init__()
        self._keep = keep
        self._lost = lost
        self.switch = QCheckBox(title)
        self.switch.setChecked(on)
        self.switch.toggled.connect(self._turned)
        said = label(detail, wrap=True)
        dim(said)
        said.setContentsMargins(26, 0, 0, 0)
        self._problem = label(wrap=True, error=True)
        self._problem.setVisible(False)
        lines = QVBoxLayout(self)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.addWidget(self.switch)
        lines.addWidget(said)
        lines.addWidget(self._problem)

    def _turned(self, on: bool) -> None:
        try:
            self._keep(on)
            self._problem.setVisible(False)
        except (StateError, OSError) as e:
            self._problem.setText(f"{self._lost}: {e}")
            self._problem.setVisible(True)
