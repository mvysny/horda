"""Horda's preferences."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QVBoxLayout, QWidget

from horda.gpu import Gpu
from horda.guard import Guard
from horda.state import StateError
from horda.tab_keys import TabKeys
from horda.terminal_drawing import TerminalDrawing
from horda.ui import qtermwidget
from horda.ui.rows import dim, heading, label

ARROWS = "Change tabs with Alt and the arrows"

ARROWS_DETAIL = (
    "Alt+Left and Alt+Right show the tab before or after, in place of Alt+Page Up and"
    " Alt+Page Down. A shell then can't move by a word with them, nor code-server go between a"
    " split terminal's panes."
)

MOVE_ARROWS = "Move tabs with Shift+Alt and the arrows"

MOVE_ARROWS_DETAIL = (
    "Shift+Alt+Left and Shift+Alt+Right move the tab one place over, in place of Shift+Alt+Page Up"
    " and Shift+Alt+Page Down. Then code-server can't shrink and expand the selection with them."
)

ONLY_CLEAN = "Connect only to VMs that no other VM can pose as"

ONLY_CLEAN_DETAIL = (
    "Needs libvirt's clean-traffic filter with a fixed IP on every VM of the box's network;"
    " virtui's health check adds it."
)

QTERMWIDGET = "Draw terminals with qtermwidget"

QTERMWIDGET_DETAIL = (
    "LXQt's terminal widget draws them, with an eighth of the processor that Horda's own takes,"
    " which lazygit needs while its diff scrolls. Off, Horda's own draws them, in Python. Counts"
    " from the next terminal on."
)

GPU = "Draw pages with the GPU"

GPU_DETAIL = (
    "Chromium's hardware acceleration, in Qt WebEngine. Off, the processor alone draws"
    " code-server's pages, which may be slower. Counts from Horda's next start."
)


class Preferences(QDialog):
    """Which keys go between the tabs, see horda.tab_keys; whether Horda connects to a VM whose
    network lets another VM pose as it, see horda.guard; whether qtermwidget draws the terminals,
    see horda.terminal_drawing; and whether Qt WebEngine draws the pages with the GPU, see
    horda.gpu.

    Moving the tabs with the arrows shows only while the arrows change them. The keys count from
    the next key on, the VMs from the next connection on, the terminals from the next one on, the
    GPU from Horda's next start. If the state file can't keep one, the dialog says so under it;
    if qtermwidget isn't there, why. Escape closes it.
    """

    def __init__(
        self,
        guard: Guard,
        gpu: Gpu,
        tab_keys: TabKeys,
        drawing: TerminalDrawing,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(560)
        page = QVBoxLayout(self)
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(18)
        lost = "This is gone once Horda ends"
        page.addWidget(heading("Keys"))
        arrows = _Switch(ARROWS, ARROWS_DETAIL, tab_keys.arrows, tab_keys.set_arrows, lost)
        move = tab_keys.arrows_move
        moves = _Switch(MOVE_ARROWS, MOVE_ARROWS_DETAIL, move, tab_keys.set_arrows_move, lost)
        moves.setContentsMargins(26, 0, 0, 0)
        moves.setVisible(tab_keys.arrows)
        arrows.switch.toggled.connect(moves.setVisible)
        page.addWidget(arrows)
        page.addWidget(moves)
        page.addWidget(heading("Advanced"))
        page.addWidget(
            _Switch(ONLY_CLEAN, ONLY_CLEAN_DETAIL, guard.only_clean, guard.set_only_clean, lost)
        )
        drawn = drawing.use_qtermwidget
        page.addWidget(_Switch(QTERMWIDGET, QTERMWIDGET_DETAIL, drawing.qtermwidget, drawn, lost))
        missing = qtermwidget.problem()
        if missing is not None:
            said = label(f"Horda's own draws them: {missing}", wrap=True, error=True)
            said.setContentsMargins(26, 0, 0, 0)
            page.addWidget(said)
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
