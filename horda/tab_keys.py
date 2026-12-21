"""Horda's own keys, which it takes before any tab sees them: Linux's and a Mac's, each its own, as
`HOST.keys` picks (D_keys); and the preferences' switch that gives Ctrl+Tab to the tabs."""

from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QKeyCombination, Qt
from PySide6.QtGui import QKeySequence

from horda import state

ALT = Qt.KeyboardModifier.AltModifier
CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier
META = Qt.KeyboardModifier.MetaModifier
HELD = ALT | CTRL | SHIFT | META
"""What may be held with a key, of what Qt reports: not the keypad, which says where the key is."""


class Do(Enum):
    """What a key of Horda's does, but for showing the tab of a place, which is that number."""

    BEFORE = "show the tab before"
    AFTER = "show the tab after"
    MENU = "open Horda's menu"
    CLOSE = "close the tab"


@dataclass(frozen=True)
class Press:
    """A key, as Qt reports it."""

    key: int
    held: Qt.KeyboardModifier
    scan_code: int
    """Linux's place of the key; nothing on a Mac."""
    virtual_key: int
    """A Mac's place of the key, its `kVK_` code; on Linux, what the layout types with it."""


@dataclass(frozen=True)
class Keys:
    """One system's keys, as Qt writes them: on a Mac, Qt reports ⌘ as Ctrl and the Control key as
    Meta. A key by its place is the one there on the keyboard, whatever the layout types with it, as
    the 1 of a French one types `&`: found by the system's own code of the key."""

    tab: Qt.KeyboardModifier
    """Held with a digit for the tab of that place, Projects' 0 among them: by the thumb, beside the
    space bar."""
    digits: tuple[int, ...]
    """The keys 1 to 9 and then 0, by their place."""
    steps: tuple[str, str]
    """The keys to the tab before and after, unless the switch gives Ctrl+Tab the tabs."""
    step_places: tuple[int, int] | None
    """`steps` by their place, for keys that some layout types only with Option, as a German one
    `[`; None where they are found by the key itself, as the arrows are."""
    ctrl_tab: str
    """The Control key with Tab, which the switch gives the tabs in place of `steps`: the tab after,
    and with Shift the tab before."""
    menu: str
    close: str
    home: bool
    """Whether the tab key with Home shows Projects too, as the browsers' key for the home page."""
    by_virtual_key: bool
    """Whether a place is the key's native virtual key, a Mac's, rather than its scan code."""

    @property
    def projects(self) -> str:
        return QKeySequence(QKeyCombination(self.tab, Qt.Key.Key_0)).toString()

    @property
    def ctrl_shift_tab(self) -> str:
        return self.ctrl_tab.replace("+Tab", "+Shift+Tab")

    def place(self, press: Press) -> int:
        """The key's place, as `digits` has it."""
        return press.virtual_key if self.by_virtual_key else press.scan_code

    def taken(self, press: Press, ctrl_tab: bool) -> int | Do | None:
        """What the key does, if it is Horda's: a number shows the tab of that place, Projects 0,
        the first nine after it 1 to 9. With `ctrl_tab`, Ctrl+Tab changes the tabs, and `steps` go
        to the page."""
        held = press.held & HELD
        if held == self.tab:
            if self.place(press) in self.digits:
                return (self.digits.index(self.place(press)) + 1) % 10
            if self.home and press.key == Qt.Key.Key_Home:
                return 0
        if ctrl_tab:
            control = _combination(self.ctrl_tab).keyboardModifiers()
            if held == control and press.key == Qt.Key.Key_Tab:
                return Do.AFTER
            # Qt reports Shift+Tab as Backtab.
            if held == control | SHIFT and press.key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                return Do.BEFORE
        else:
            places = self.step_places or (None, None)
            for step, keys, place in zip((Do.BEFORE, Do.AFTER), self.steps, places, strict=True):
                combination = _combination(keys)
                at = press.key == combination.key() if place is None else self.place(press) == place
                if at and held == combination.keyboardModifiers():
                    return step
        for do, keys in ((Do.MENU, self.menu), (Do.CLOSE, self.close)):
            combination = _combination(keys)
            if (press.key, held) == (combination.key(), combination.keyboardModifiers()):
                return do
        return None


def _combination(keys: str) -> QKeyCombination:
    # PySide's type stubs lack QKeySequence's [], which PySide has.
    combination: QKeyCombination = QKeySequence(keys)[0]  # type: ignore[index]
    return combination


LINUX = Keys(
    tab=ALT,
    # Linux's key codes plus 8, as XKB has them, and Qt as a key's native scan code.
    digits=(*range(10, 19), 19),
    steps=("Alt+Left", "Alt+Right"),
    step_places=None,
    ctrl_tab="Ctrl+Tab",
    menu="Alt+T",
    close="Ctrl+Alt+W",
    home=True,
    by_virtual_key=False,
)

MAC = Keys(
    tab=CTRL,
    # kVK_ANSI_1 to kVK_ANSI_9, then kVK_ANSI_0, of Carbon's Events.h: not in the digits' order.
    digits=(0x12, 0x13, 0x14, 0x15, 0x17, 0x16, 0x1A, 0x1C, 0x19, 0x1D),
    steps=("Ctrl+Shift+[", "Ctrl+Shift+]"),
    # kVK_ANSI_LeftBracket and kVK_ANSI_RightBracket.
    step_places=(0x21, 0x1E),
    ctrl_tab="Meta+Tab",
    menu="Ctrl+Alt+T",
    close="Ctrl+Alt+W",
    home=False,
    by_virtual_key=True,
)


class TabKeys:
    """Whether the Control key with Tab changes the tabs, in place of the system's `steps`; kept in
    the state file. It counts from the next key on. Raises StateError if the file is unusable."""

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        self.ctrl_tab = state.read(state_path).ctrl_tab_changes_tabs
        """Whether Ctrl+Tab and Ctrl+Shift+Tab show the tab after or before."""

    def set_ctrl_tab(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if on == self.ctrl_tab:
            return
        self.ctrl_tab = on
        state.update(self._path, lambda saved: replace(saved, ctrl_tab_changes_tabs=on))
