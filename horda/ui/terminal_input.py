"""What a terminal sends its program for the keys, a paste and the wheel, as xterm and VTE do: for
both terminals, TerminalView and QTermView."""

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
_TILDE_KEYS = {
    Qt.Key.Key_Insert: 2,
    Qt.Key.Key_Delete: 3,
    Qt.Key.Key_PageUp: 5,
    Qt.Key.Key_PageDown: 6,
    Qt.Key.Key_F5: 15,
    Qt.Key.Key_F6: 17,
    Qt.Key.Key_F7: 18,
    Qt.Key.Key_F8: 19,
    Qt.Key.Key_F9: 20,
    Qt.Key.Key_F10: 21,
    Qt.Key.Key_F11: 23,
    Qt.Key.Key_F12: 24,
}
_CONTROL_SIGNS = {
    Qt.Key.Key_Space: "\x00",
    Qt.Key.Key_At: "\x00",
    Qt.Key.Key_2: "\x00",
    Qt.Key.Key_BracketLeft: "\x1b",
    Qt.Key.Key_3: "\x1b",
    Qt.Key.Key_Backslash: "\x1c",
    Qt.Key.Key_4: "\x1c",
    Qt.Key.Key_BracketRight: "\x1d",
    Qt.Key.Key_5: "\x1d",
    Qt.Key.Key_AsciiCircum: "\x1e",
    Qt.Key.Key_6: "\x1e",
    Qt.Key.Key_Underscore: "\x1f",
    Qt.Key.Key_Slash: "\x1f",
    Qt.Key.Key_7: "\x1f",
    Qt.Key.Key_Question: "\x7f",
    Qt.Key.Key_8: "\x7f",
}
"""What Ctrl with a key other than a letter sends, as in xterm."""


ESCAPE = b"\x1b[27;1u"
"""Escape as an extended key, `CSI u`, which nothing that follows can change."""


def key_bytes(event: QKeyEvent, application_cursor: bool, extended_keys: bool) -> bytes:
    """What xterm sends its program for the key, as VTE does: the cursor keys in the mode that the
    program asked for, `application_cursor` (DECCKM); Alt as ESC before the key; Ctrl with a letter
    as its control character. Empty for a key that sends nothing, as Shift alone.

    But Escape, also as Ctrl+[, goes as ESCAPE to a program that reads `extended_keys`, tmux: an
    ESC of its own tmux holds for up to half a second, as it may start a sequence, and takes with
    a key typed meanwhile for Alt and that key. The program in tmux gets ESC (R_tmux_escape)."""
    key, held = event.key(), event.modifiers()
    shift, alt, ctrl = bool(held & SHIFT), bool(held & ALT), bool(held & CTRL)
    modifiers = 1 + shift + 2 * alt + 4 * ctrl  # xterm's parameter for them, 1 for none
    sent: str
    if key in _CURSOR_KEYS:
        final = _CURSOR_KEYS[Qt.Key(key)]
        if modifiers > 1:
            sent = f"\x1b[1;{modifiers}{final}"
        else:
            sent = ("\x1bO" if application_cursor else "\x1b[") + final
    elif key in _FIRST_F_KEYS:
        final = _FIRST_F_KEYS[Qt.Key(key)]
        sent = f"\x1b[1;{modifiers}{final}" if modifiers > 1 else f"\x1bO{final}"
    elif key in _TILDE_KEYS:
        number = _TILDE_KEYS[Qt.Key(key)]
        sent = f"\x1b[{number};{modifiers}~" if modifiers > 1 else f"\x1b[{number}~"
    elif key == Qt.Key.Key_Backtab:
        sent = "\x1b[Z"
    else:
        sent = _plain_key(event, ctrl)
        if alt and sent:
            sent = "\x1b" + sent
        elif extended_keys and sent == "\x1b":
            return ESCAPE
    return sent.encode()


def _plain_key(event: QKeyEvent, ctrl: bool) -> str:
    key = event.key()
    if key == Qt.Key.Key_Tab:
        return "\t"
    if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
        return "\r"
    if key == Qt.Key.Key_Backspace:
        return "\x08" if ctrl else "\x7f"
    if key == Qt.Key.Key_Escape:
        return "\x1b"
    if ctrl and Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        return chr(key - Qt.Key.Key_A + 1)
    if ctrl and key in _CONTROL_SIGNS:
        return _CONTROL_SIGNS[Qt.Key(key)]
    return event.text()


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
