"""Horda's own keys, which it takes before any tab sees them (D_keys), and the preferences' switch
that gives Ctrl+Tab to the tabs. As Qt writes keys, and as people do."""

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

DIGITS = (*range(10, 19), 19)
"""The keys 1 to 9 and then 0 by their place on the keyboard, whatever the layout types with them,
as the 1 of a French one types `&`: Linux's key codes plus 8, as XKB has them, and Qt as a key's
native scan code. With Alt, each shows the tab of that place, Projects' 0 among them."""

PROJECTS = "Alt+0"
STEPS = ("Alt+Left", "Alt+Right")
"""The keys to the tab before and after, unless the switch gives Ctrl+Tab the tabs."""
MENU = "Alt+T"
CLOSE = "Ctrl+Alt+W"
COLLAPSE = "Alt+Q"


class Do(Enum):
    """What a key of Horda's does, but for showing the tab of a place, which is that number."""

    BEFORE = "show the tab before"
    AFTER = "show the tab after"
    MENU = "open Horda's menu"
    CLOSE = "close the tab"
    COLLAPSE = "collapse the tabs to a strip, or expand them"


@dataclass(frozen=True)
class Press:
    """A key, as Qt reports it."""

    key: int
    held: Qt.KeyboardModifier
    scan_code: int
    """Its place on the keyboard, as DIGITS has it."""


def taken(press: Press, ctrl_tab: bool) -> int | Do | None:
    """What the key does, if it is Horda's: a number shows the tab of that place, Projects 0, the
    first nine after it 1 to 9. With `ctrl_tab`, Ctrl+Tab changes the tabs, and STEPS go to the
    page."""
    held = press.held & HELD
    if held == ALT:
        if press.scan_code in DIGITS:
            return (DIGITS.index(press.scan_code) + 1) % 10
        if press.key == Qt.Key.Key_Home:  # as the browsers' key for the home page
            return 0
    if ctrl_tab:
        if held == CTRL and press.key == Qt.Key.Key_Tab:
            return Do.AFTER
        # Qt reports Shift+Tab as Backtab.
        if held == CTRL | SHIFT and press.key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            return Do.BEFORE
    keys = {MENU: Do.MENU, CLOSE: Do.CLOSE, COLLAPSE: Do.COLLAPSE}
    if not ctrl_tab:
        keys |= dict(zip(STEPS, (Do.BEFORE, Do.AFTER), strict=True))
    for each, do in keys.items():
        combination = _combination(each)
        if (press.key, held) == (combination.key(), combination.keyboardModifiers()):
            return do
    return None


def _combination(keys: str) -> QKeyCombination:
    # PySide's type stubs lack QKeySequence's [], which PySide has.
    combination: QKeyCombination = QKeySequence(keys)[0]  # type: ignore[index]
    return combination


class TabKeys:
    """Whether Ctrl+Tab changes the tabs, in place of STEPS; kept in the state file. It counts from
    the next key on. Raises StateError if the file is unusable."""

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
