"""Horda's preferences."""

import math
from collections.abc import Callable
from typing import Generic, TypeVar

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont, QResizeEvent, QWheelEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFontComboBox,
    QFrame,
    QHBoxLayout,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from horda.first_tab import FirstTab, Kind
from horda.gpu import Gpu
from horda.keeper import Kept
from horda.keeper import Kind as Keeping
from horda.notices import Notices
from horda.releases import Releases
from horda.state import StateError
from horda.tab_keys import STEPS, TabKeys
from horda.terminal_style import TerminalStyle
from horda.themes import Theme
from horda.ui.qterm_view import MARGIN, QTermView
from horda.ui.rows import dim, heading, label
from horda.ui.terminal_font import describe_font, qt_font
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

CTRL_TAB = "Change tabs with Ctrl+Tab"

CTRL_TAB_DETAIL = (
    f"Ctrl+Tab and Ctrl+Shift+Tab show the tab after or before, and {' and '.join(STEPS)} are left"
    " to the tab. code-server's Ctrl+Tab, which goes back to the editor used before, is then"
    " Horda's."
)

FIRST_TAB = "Open projects in"

FIRST_TABS = {Kind.IDE: "IDE", Kind.TERMINAL: "Terminal", Kind.CLAUDE: "Claude Code"}

FIRST_TAB_DETAIL = (
    "The first tab of a project, or of a worktree, that has none yet; the menu of its tab opens the"
    " others. With Terminal or Claude Code, code-server starts only when you ask for it."
)

KEEPER = "Keep terminals with"

KEEPERS = {Keeping.TMUX: "tmux", Keeping.HERDR: "herdr-core"}

KEEPER_DETAIL = (
    "What keeps a terminal running in its VM while Horda isn't connected. herdr-core also lets"
    " Herdr Mobile show the terminals; it has to be installed in each VM first. After a switch, the"
    " terminals from before run on unseen until you switch back."
)

KEEPER_TAKEN = "Close every terminal tab first, those of lazygit and Claude Code too."

NOTICES = "Show a notification when a tab shows a bell"

NOTICES_DETAIL = (
    "While another app has the focus, as when Claude Code, or a copy in Files, waits for you. It"
    " goes once Horda has the focus again; a click on it shows the tab."
)

CRITICAL = "Show it over full-screen apps"

CRITICAL_DETAIL = (
    "As a critical notification, which GNOME shows over a full-screen video and through Do Not"
    " Disturb, and keeps until you close it or go to Horda. Otherwise it waits until the video"
    " leaves full screen."
)

RELEASES = "Look for newer releases of Horda"

RELEASES_DETAIL = (
    "Asks GitHub at each start and once a day; downloads nothing. In the Flatpak alone."
)

GPU = "Draw pages with the GPU"

GPU_DETAIL = (
    "Chromium's hardware acceleration, in Qt WebEngine. Off, the processor alone draws"
    " code-server's pages, which may be slower. Counts from Horda's next start."
)


_Kind = TypeVar("_Kind")

WIDTH = 660
"""How wide the preferences are, at least."""


class Preferences(QDialog):
    """Horda's settings in two tabs: how the terminals look, see TerminalPage, and the rest, see
    GeneralPage. It opens at the terminals' look, with the focus in its colours; Ctrl+Tab goes to
    the next tab, and Escape closes it."""

    def __init__(
        self,
        style: TerminalStyle,
        gpu: Gpu,
        tab_keys: TabKeys,
        notices: Notices,
        first_tab: FirstTab,
        kept: Kept,
        releases: Releases,
        terminals: bool,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(WIDTH)
        terminal = TerminalPage(style)
        tabs = QTabWidget()
        tabs.addTab(terminal, "Terminal")
        general = GeneralPage(gpu, tab_keys, notices, first_tab, kept, releases, terminals)
        self.terminal_opened = general.keeper.lock
        """A terminal came meanwhile, as a VM answered: what keeps them can't change any more."""
        # As high as its texts need, which a QTabWidget doesn't ask, and cuts them off.
        scrolled = QScrollArea()
        scrolled.setWidget(general)
        scrolled.setWidgetResizable(True)
        scrolled.setFrameShape(QFrame.Shape.NoFrame)
        scrolled.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        tabs.addTab(scrolled, "General")
        page = QVBoxLayout(self)
        page.setContentsMargins(12, 12, 12, 12)
        page.addWidget(tabs)
        # Once in the dialog: a widget that moves into another window loses the focus it had.
        terminal.setFocus()
        # All of it at once where the screen has the room, and else it scrolls.
        around = tabs.tabBar().sizeHint().height() + 40
        height = general.heightForWidth(WIDTH - 40) + around
        self.resize(WIDTH, min(height, parent.screen().availableGeometry().height() * 9 // 10))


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
    """SAMPLE as a terminal draws it, in a font and a theme, on the theme's background with round
    corners; or why no terminal can be drawn here."""

    def __init__(self, theme: Theme, font: str) -> None:
        super().__init__()
        self.setObjectName("preview")
        lines = QVBoxLayout(self)
        lines.setContentsMargins(12, 10, 12, 10)
        self._sample: _Sample | None = None
        try:
            self._sample = _Sample()
            lines.addWidget(self._sample)
        except RuntimeError as e:
            lines.addWidget(label(f"No terminals: {e}", wrap=True, error=True))
        self.set_look(theme, font)

    def set_look(self, theme: Theme, font: str) -> None:
        if self._sample is None:
            return
        # The theme's own colour, which horda.themes checked to be #rrggbb. First, as a new style
        # sheet gives the widgets in it their old palette back, which qtermwidget's edge is in.
        css = f"QFrame#preview {{ background: {theme.background}; border-radius: 12px; }}"
        self.setStyleSheet(css)
        self._sample.set_theme(theme)
        self._sample.set_font(font)


class _Sample(QTermView):
    """SAMPLE: Horda's own text, never a VM's. It runs no program, takes no keys and no clicks,
    and is as big as SAMPLE_SIZE in its font."""

    def __init__(self) -> None:
        super().__init__()
        for widget in (self, *self.findChildren(QWidget)):
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_font(self, description: str) -> None:
        super().set_font(description)
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        columns, lines = SAMPLE_SIZE
        width, height = math.ceil(columns * self.cell_width), lines * self.cell_height
        return QSize(width + 2 * MARGIN, height + 2 * MARGIN)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # A screen that shrinks loses its top lines, so the sample is drawn anew at every size.
        self.feed(("\x1b[0m\x1b[H\x1b[2J" + SAMPLE).encode())


class GeneralPage(QWidget):
    """What a project opens with, see horda.first_tab; what keeps the terminals, see horda.keeper,
    which can be changed only while there are none; which keys go between the tabs, see
    horda.tab_keys; whether a bell shows a notification, and a critical one, see horda.notices;
    whether Horda looks for newer releases of its own, see horda.releases;
    and whether Qt WebEngine draws the pages with the GPU, see horda.gpu.

    What a project opens with counts from the next one on, the keys from the next key on, the
    notifications from the next bell on, the GPU from Horda's next start. If the state file can't
    keep one, the page says so under it. Whether the notification is critical can be changed only
    while there is one.
    """

    def __init__(
        self,
        gpu: Gpu,
        tab_keys: TabKeys,
        notices: Notices,
        first_tab: FirstTab,
        kept: Kept,
        releases: Releases,
        terminals: bool,
    ) -> None:
        super().__init__()
        page = QVBoxLayout(self)
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(18)
        lost = "This is gone once Horda ends"
        page.addWidget(heading("Projects"))
        page.addWidget(_FirstTabPicker(first_tab, lost))
        page.addWidget(heading("Terminals"))
        self.keeper = _KeeperPicker(kept, lost)
        if terminals:
            self.keeper.lock()
        page.addWidget(self.keeper)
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
        page.addWidget(_Switch(RELEASES, RELEASES_DETAIL, releases.on, releases.set_on, lost))
        lost = "Horda can't keep this, so it changes nothing"
        page.addWidget(_Switch(GPU, GPU_DETAIL, gpu.wanted, gpu.want, lost))
        page.addStretch(1)


class _Setting(QWidget):
    """What the user changes, `control`, and under it what it does, `detail`. If a change can't be
    kept, see `keep`, it says so under that: `lost`, and why."""

    def __init__(self, control: QWidget, detail: str, lost: str) -> None:
        super().__init__()
        self._lost = lost
        said = self._said = label(detail, wrap=True)
        dim(said)
        # Under a switch's title rather than its box.
        said.setContentsMargins(26 if isinstance(control, QCheckBox) else 0, 0, 0, 0)
        self._problem = label(wrap=True, error=True)
        self._problem.setVisible(False)
        lines = QVBoxLayout(self)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.addWidget(control)
        lines.addWidget(said)
        lines.addWidget(self._problem)

    def keep(self, change: Callable[[], None]) -> None:
        """Makes the change, which raises StateError or OSError if it can't be kept."""
        try:
            change()
            self._problem.setVisible(False)
        except (StateError, OSError) as e:
            self._problem.setText(f"{self._lost}: {e}")
            self._problem.setVisible(True)


class _Switch(_Setting):
    """A switch that `keep_on` keeps each time it is turned."""

    def __init__(
        self, title: str, detail: str, on: bool, keep_on: Callable[[bool], None], lost: str
    ) -> None:
        switch = QCheckBox(title)
        super().__init__(switch, detail, lost)
        self.switch = switch
        self.switch.setChecked(on)
        self.switch.toggled.connect(lambda on: self.keep(lambda: keep_on(on)))


class _Choices(QComboBox):
    """A combo box that leaves the wheel to the page, which would else change it by scrolling."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class _Picker(_Setting, Generic[_Kind]):
    """One of several, `names`, after what is picked, `title`; `keep_kind` keeps each choice."""

    def __init__(
        self,
        title: str,
        names: dict[_Kind, str],
        detail: str,
        picked: _Kind,
        keep_kind: Callable[[_Kind], None],
        lost: str,
    ) -> None:
        kinds = _Choices()
        for kind, name in names.items():
            kinds.addItem(name, kind)
        kinds.setCurrentText(names[picked])
        named = label(title)
        named.setBuddy(kinds)
        self._control = QWidget()
        line = QHBoxLayout(self._control)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(named)
        line.addWidget(kinds)
        line.addStretch(1)
        super().__init__(self._control, detail, lost)
        kinds.currentIndexChanged.connect(
            lambda at: self.keep(lambda: keep_kind(kinds.itemData(at)))
        )


class _FirstTabPicker(_Picker[Kind]):
    """What a project opens with, one of FIRST_TABS."""

    def __init__(self, first_tab: FirstTab, lost: str) -> None:
        super().__init__(
            FIRST_TAB, FIRST_TABS, FIRST_TAB_DETAIL, first_tab.kind, first_tab.set_kind, lost
        )


class _KeeperPicker(_Picker[Keeping]):
    """What keeps the terminals, one of KEEPERS."""

    def __init__(self, kept: Kept, lost: str) -> None:
        super().__init__(KEEPER, KEEPERS, KEEPER_DETAIL, kept.kind, kept.set_kind, lost)

    def lock(self) -> None:
        """A terminal is open: greyed out, and says so."""
        self._control.setEnabled(False)
        self._said.setText(f"{KEEPER_TAKEN} {KEEPER_DETAIL}")
