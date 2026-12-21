"""Horda's preferences."""

import math
from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont, QResizeEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFontComboBox,
    QFrame,
    QHBoxLayout,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from horda.gpu import Gpu
from horda.guard import Guard
from horda.host import HOST, Notices
from horda.state import StateError
from horda.tab_keys import TabKeys
from horda.terminal_drawing import TerminalDrawing
from horda.terminal_style import TerminalStyle
from horda.themes import Theme
from horda.ui import qtermwidget
from horda.ui.action_menu import written
from horda.ui.rows import dim, heading, label
from horda.ui.terminal_font import describe_font, qt_font
from horda.ui.terminal_view import TerminalView
from horda.ui.theme_list import ThemeList

SAMPLE = (
    "\x1b[1;32mdev@web\x1b[0m:\x1b[1;34m~/work/shop\x1b[0m$ ls\r\n"
    "\x1b[1;32mbuild.sh\x1b[0m  README.md  \x1b[1;34msrc\x1b[0m  \x1b[1;34mtests\x1b[0m\r\n"
    "\x1b[1;32mdev@web\x1b[0m:\x1b[1;34m~/work/shop\x1b[0m$ git status --short\r\n"
    " \x1b[31mM\x1b[0m src/shop.py\r\n"
    "\x1b[31m??\x1b[0m src/basket.py\r\n"
    + "".join(f"\x1b[{40 + i}m   " for i in range(8))
    + "".join(f"\x1b[{100 + i}m   " for i in range(8))
    + "\x1b[0m\r\n"
    "\x1b[1;32mdev@web\x1b[0m:\x1b[1;34m~/work/shop\x1b[0m$ "
)
"""What the preview shows: a shell's prompt, the colours that `ls` and `git` give, and the 16 of
the palette."""

SAMPLE_SIZE = (60, SAMPLE.count("\n") + 1)
"""The preview's columns and lines."""

_AFTER, _BEFORE = written(HOST.keys.ctrl_tab), written(HOST.keys.ctrl_shift_tab)

CTRL_TAB = f"Change tabs with {_AFTER}"

CTRL_TAB_DETAIL = (
    f"{_AFTER} and {_BEFORE} show the tab after or before, and"
    f" {' and '.join(written(keys) for keys in HOST.keys.steps)} are left to the tab."
    f" code-server's {_AFTER}, which goes back to the editor used before, is then Horda's."
)

NOTICES = "Show a notification when a terminal rings its bell"

NOTICES_DETAIL = (
    "While another app has the focus, as when Claude Code waits for you. It goes once Horda has the"
    " focus again; a click on it shows the tab."
)

CRITICAL = "Show it over full-screen apps"

CRITICAL_DETAIL = (
    "As a critical notification, which GNOME shows over a full-screen video and through Do Not"
    " Disturb, and keeps until you close it or go to Horda. Otherwise it waits until the video"
    " leaves full screen."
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
    """Horda's settings in two tabs: how the terminals look, see TerminalPage, and the rest, see
    GeneralPage. It opens at the terminals' look, with the focus in its colours; Ctrl+Tab goes to
    the next tab, and Escape closes it."""

    def __init__(
        self,
        style: TerminalStyle,
        guard: Guard,
        gpu: Gpu,
        tab_keys: TabKeys,
        drawing: TerminalDrawing,
        notices: Notices,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(560)
        terminal = TerminalPage(style)
        tabs = QTabWidget()
        tabs.addTab(terminal, "Terminal")
        tabs.addTab(GeneralPage(guard, gpu, tab_keys, drawing, notices), "General")
        page = QVBoxLayout(self)
        page.setContentsMargins(12, 12, 12, 12)
        page.addWidget(tabs)
        # Once in the dialog: a widget that moves into another window loses the focus it had.
        terminal.setFocus()


class TerminalPage(QWidget):
    """How the terminals look: a few lines to try it on, the font and the colours.

    What the user picks, every terminal shows at once. The font is any monospace one there is, at
    any size; the colours come from the list of themes, which has the focus. If the state file
    can't keep them, the page says so.
    """

    def __init__(self, style: TerminalStyle) -> None:
        super().__init__()
        self._style = style
        self._preview = _Preview(style.theme, style.font)
        self._problem = label(wrap=True, error=True)
        self._problem.setVisible(False)
        colours = ThemeList(style.theme, self._pick_theme)
        page = QVBoxLayout(self)
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(12)
        page.addWidget(self._preview, 0, Qt.AlignmentFlag.AlignHCenter)
        page.addWidget(self._problem)
        page.addWidget(_FontPicker(style.font, self._pick_font))
        page.addSpacing(6)
        page.addWidget(heading("Colours"))
        page.addWidget(colours, 1)
        self.setFocusProxy(colours)

    def _pick_font(self, font: str) -> None:
        self._preview.set_look(self._style.theme, font)
        try:
            self._style.set_font(font)
            self._problem.setVisible(False)
        except (StateError, OSError) as e:
            self._say(f"This font is gone once Horda ends: {e}")

    def _pick_theme(self, theme: Theme) -> None:
        self._preview.set_look(theme, self._style.font)
        try:
            self._style.set_theme(theme)
            self._problem.setVisible(False)
        except (StateError, OSError) as e:
            self._say(f"These colours are gone once Horda ends: {e}")

    def _say(self, problem: str) -> None:
        self._problem.setText(problem)
        self._problem.setVisible(True)


class _FontPicker(QWidget):
    """The font: a family among the monospace ones, and its size in points, each picked at once.
    `on_pick` gets it as Pango describes it, see describe_font."""

    def __init__(self, font: str, on_pick: Callable[[str], None]) -> None:
        super().__init__()
        self._on_pick = on_pick
        self._font = qt_font(font)
        self._families = QFontComboBox()
        self._families.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        # Typing goes to the family it starts, as in any list, rather than to a line of text.
        self._families.setEditable(False)
        self._families.setCurrentFont(self._font)
        self._size = QSpinBox()
        self._size.setRange(4, 96)
        self._size.setSuffix(" pt")
        self._size.setValue(round(self._font.pointSizeF()))
        self._families.currentFontChanged.connect(self._family_picked)
        self._size.valueChanged.connect(self._size_picked)
        named = label("Font")
        named.setBuddy(self._families)
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(named)
        line.addWidget(self._families, 1)
        line.addWidget(self._size)

    def _family_picked(self, font: QFont) -> None:
        self._font.setFamily(font.family())
        self._on_pick(describe_font(self._font))

    def _size_picked(self, size: int) -> None:
        self._font.setPointSizeF(size)
        self._on_pick(describe_font(self._font))


class _Preview(QFrame):
    """SAMPLE as a terminal of Horda's own draws it, in a font and a theme, on the theme's
    background with round corners."""

    def __init__(self, theme: Theme, font: str) -> None:
        super().__init__()
        self.setObjectName("preview")
        self._sample = _Sample()
        lines = QVBoxLayout(self)
        lines.setContentsMargins(12, 10, 12, 10)
        lines.addWidget(self._sample)
        self.set_look(theme, font)

    @property
    def sample(self) -> TerminalView:
        return self._sample

    def set_look(self, theme: Theme, font: str) -> None:
        self._sample.set_theme(theme)
        self._sample.set_font(font)
        # The theme's own colour, which horda.themes checked to be #rrggbb.
        css = f"QFrame#preview {{ background: {theme.background}; border-radius: 12px; }}"
        self.setStyleSheet(css)


class _Sample(TerminalView):
    """SAMPLE: Horda's own text, never a VM's. It runs no program, takes no keys and no clicks,
    and is as big as SAMPLE_SIZE in its font."""

    def __init__(self) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, False)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        columns, lines = SAMPLE_SIZE
        return QSize(math.ceil(columns * self.cell_width), lines * self.cell_height)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # A screen that shrinks loses its top lines, so the sample is drawn anew at every size.
        self.feed(("\x1b[0m\x1b[H\x1b[2J" + SAMPLE).encode())


class GeneralPage(QWidget):
    """Which keys go between the tabs, see horda.tab_keys; whether a bell shows a notification, and
    a critical one, see horda.notices; whether Horda connects to a VM whose network lets another VM
    pose as it, see horda.guard; whether qtermwidget draws the terminals, see
    horda.terminal_drawing; and whether Qt WebEngine draws the pages with the GPU, see horda.gpu.

    The keys count from the next key on, the notifications from the next bell on, the VMs from the
    next connection on, the terminals from the next one on, the GPU from Horda's next start. If the
    state file can't keep one, the page says so under it; if qtermwidget isn't there, why. Whether
    the notification is critical can be changed only while there is one.
    """

    def __init__(
        self, guard: Guard, gpu: Gpu, tab_keys: TabKeys, drawing: TerminalDrawing, notices: Notices
    ) -> None:
        super().__init__()
        page = QVBoxLayout(self)
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(18)
        lost = "This is gone once Horda ends"
        page.addWidget(heading("Keys"))
        page.addWidget(
            _Switch(CTRL_TAB, CTRL_TAB_DETAIL, tab_keys.ctrl_tab, tab_keys.set_ctrl_tab, lost)
        )
        page.addWidget(heading("Notifications"))
        noticed = _Switch(NOTICES, NOTICES_DETAIL, notices.on, notices.set_on, lost)
        critical = _Switch(CRITICAL, CRITICAL_DETAIL, notices.critical, notices.set_critical, lost)
        critical.setEnabled(notices.on)
        noticed.switch.toggled.connect(critical.setEnabled)
        page.addWidget(noticed)
        page.addWidget(critical)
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
