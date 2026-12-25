"""What a terminal sends its program for a paste, the wheel and some of the keys, where Horda sends
it, as xterm and VTE do, rather than qtermwidget: for QTermView."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QWheelEvent

SHIFT = Qt.KeyboardModifier.ShiftModifier
ALT = Qt.KeyboardModifier.AltModifier
CTRL = Qt.KeyboardModifier.ControlModifier

_CURSOR_KEYS = {
    Qt.Key.Key_Up: "A",
    Qt.Key.Key_Down: "B",
    Qt.Key.Key_Right: "C",
    Qt.Key.Key_Left: "D",
    Qt.Key.Key_Home: "H",
    Qt.Key.Key_End: "F",
}
_FIRST_F_KEYS = {Qt.Key.Key_F1: "P", Qt.Key.Key_F2: "Q", Qt.Key.Key_F3: "R", Qt.Key.Key_F4: "S"}
_PAGE_KEYS = {Qt.Key.Key_PageUp: 5, Qt.Key.Key_PageDown: 6}

ESCAPE = b"\x1b[27;1u"
"""Escape as an extended key, `CSI u`, which nothing that follows can change."""


def own_key(event: QKeyEvent, extended_keys: bool) -> bytes | None:
    """What Horda sends for a key that qtermwidget's `default.keytab` sends other than xterm and
    VTE do, or other in one version than in another (R_qtermwidget): Backspace, `^?`, and `^H` with
    Ctrl; Ctrl+Space, NUL; Shift+Return, Return; F1 to F4 with modifiers; Shift with the arrows,
    the page keys, Home and End, also off the alternate screen, where qtermwidget would scroll a
    history that tmux keeps instead (D_terminal_tmux). Alt is an ESC before the key, or in its
    parameter. None for the others, which qtermwidget sends.

    And Escape, also as Ctrl+[, goes as ESCAPE to a program that reads `extended_keys`, tmux: an
    ESC of its own tmux holds for up to half a second, as it may start a sequence, and takes with
    a key typed meanwhile for Alt and that key. The program in tmux gets ESC (R_tmux_escape)."""
    key, held = event.key(), event.modifiers()
    shift, alt, ctrl = bool(held & SHIFT), bool(held & ALT), bool(held & CTRL)
    modifiers = 1 + shift + 2 * alt + 4 * ctrl  # xterm's parameter for them, 1 for none
    if shift and key in _CURSOR_KEYS:
        return f"\x1b[1;{modifiers}{_CURSOR_KEYS[Qt.Key(key)]}".encode()
    if shift and key in _PAGE_KEYS:
        return f"\x1b[{_PAGE_KEYS[Qt.Key(key)]};{modifiers}~".encode()
    if modifiers > 1 and key in _FIRST_F_KEYS:
        return f"\x1b[1;{modifiers}{_FIRST_F_KEYS[Qt.Key(key)]}".encode()
    before = b"\x1b" if alt else b""
    if key == Qt.Key.Key_Backspace:
        return before + (b"\x08" if ctrl else b"\x7f")
    if key == Qt.Key.Key_Space and ctrl:
        return before + b"\x00"
    if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and shift:
        return before + b"\r"
    escape = key == Qt.Key.Key_Escape or event.text() == "\x1b"
    escape = escape or (ctrl and key in (Qt.Key.Key_BracketLeft, Qt.Key.Key_3))
    return ESCAPE if escape and extended_keys and not alt else None


def paste_text(text: str, bracketed: bool) -> str:
    """What pasting `text` types: its lines ended as Enter ends them, and with bracketed paste,
    which the program asked for, between the marks that tell it a paste, which the text can't end
    early: it loses every ESC, as the end mark taken out alone would leave one joined from what
    was around it. The text may come from a page of another VM's."""
    text = text.replace("\r\n", "\r").replace("\n", "\r")
    if bracketed:
        text = "\x1b[200~" + text.replace("\x1b", "") + "\x1b[201~"
    return text


class WheelClicks:
    """A wheel's turn or a touchpad's scroll as the clicks of a wheel, which a terminal sends a
    program that takes the mouse: a touchpad's as one click for every line's height of the finger,
    as VTE does since vte#2720 (R_touchpad_scrolling), which tmux scrolls back 5 lines. What isn't
    a whole click yet counts towards the next."""

    def __init__(self) -> None:
        self._rest = 0.0
        """A touchpad's pixels, or a wheel's angle, not yet a whole click, as clicks."""

    def __call__(self, event: QWheelEvent, line_height: float) -> int:
        """The whole clicks of this scroll: up above 0, down below it."""
        touchpad = event.phase() != Qt.ScrollPhase.NoScrollPhase
        if touchpad and not event.pixelDelta().isNull():
            self._rest += event.pixelDelta().y() / line_height
        else:
            self._rest += event.angleDelta().y() / 120
        clicks = int(self._rest)
        self._rest -= clicks
        return clicks
