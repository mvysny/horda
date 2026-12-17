"""A terminal in the window: horda.terminal's screen, painted, and the keys and the mouse that reach
it, made into the bytes that xterm sends its program."""

import math
import re
from dataclasses import dataclass
from itertools import product

import shiboken6
from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QClipboard,
    QColor,
    QFocusEvent,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QHideEvent,
    QInputMethodEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget
from pyte import graphics
from pyte.screens import Char

from horda import links, themes
from horda.links import Link
from horda.terminal import COLOURS, Status, Terminal
from horda.terminal_style import FALLBACK_FONT
from horda.themes import Theme
from horda.ui.link_popup import LinkPopup

SHIFT = Qt.KeyboardModifier.ShiftModifier
ALT = Qt.KeyboardModifier.AltModifier
CTRL = Qt.KeyboardModifier.ControlModifier

_PALETTE = {name: i for i, name in enumerate(COLOURS)}
_PALETTE |= {f"bright{name}": i + 8 for i, name in enumerate(COLOURS)}
_PALETTE |= {graphics.FG_BG_256[i]: i for i in range(16)}
"""Which of the theme's 16 colours a colour of the screen is: by name, as SGR 30 to 37 and 90 to 97
give them, or by the value that pyte gives `CSI 38 ; 5 ; n m` for the first 16."""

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

_MOUSE_MODES = (9, 1000, 1002, 1003)
"""The private modes in which a program, such as tmux, takes the mouse."""
_BUTTONS = {
    Qt.MouseButton.LeftButton: 0,
    Qt.MouseButton.MiddleButton: 1,
    Qt.MouseButton.RightButton: 2,
}


def key_bytes(event: QKeyEvent, application_cursor: bool) -> bytes:
    """What xterm sends its program for the key, as VTE does: the cursor keys in the mode that the
    program asked for, `application_cursor` (DECCKM); Alt as ESC before the key; Ctrl with a letter
    as its control character. Empty for a key that sends nothing, as Shift alone."""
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


def qt_font(description: str) -> QFont:
    """A font as Pango describes it, and GNOME's settings and the state file keep it: the family,
    styles, and the size last, such as `DejaVu Sans Mono Bold 11`."""
    words = description.split()
    size = 10.0
    if words and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", words[-1]):
        size = float(words.pop())
    font = QFont()
    while words and words[-1].lower() in ("bold", "italic", "oblique", "regular", "book"):
        style = words.pop().lower()
        font.setBold(font.bold() or style == "bold")
        font.setItalic(font.italic() or style in ("italic", "oblique"))
    font.setFamily(" ".join(words) or "Monospace")
    font.setStyleHint(QFont.StyleHint.TypeWriter)
    font.setFixedPitch(True)
    font.setPointSizeF(size)
    return font


def describe_font(font: QFont) -> str:
    """The font as Pango describes it, which `qt_font` reads back: the family, Bold and Italic if
    it is, and the size in points, such as `DejaVu Sans Mono Bold 11`."""
    words = [font.family()]
    words += ["Bold"] if font.bold() else []
    words += ["Italic"] if font.italic() else []
    return " ".join([*words, f"{font.pointSizeF():g}"])


@dataclass(frozen=True)
class _Selection:
    """Cells from `anchor`, where the drag started, to `head`, where it is: (column, line)."""

    anchor: tuple[int, int]
    head: tuple[int, int]

    def bounds(self) -> tuple[tuple[int, int], tuple[int, int]]:
        """The first cell, and the one after the last, by line and then column."""
        first, last = sorted((self.anchor, self.head), key=lambda cell: (cell[1], cell[0]))
        return first, (last[0] + 1, last[1])

    def columns(self, line: int, width: int) -> tuple[int, int]:
        """Of `line`, the columns selected, from and to; empty if none."""
        (start, top), (end, bottom) = self.bounds()
        if not top <= line <= bottom:
            return 0, 0
        return (start if line == top else 0), (end if line == bottom else width)


@dataclass(frozen=True)
class _Click:
    """The left button pressed on a link: the link, the cell, and whether Shift was held."""

    link: Link
    cell: tuple[int, int]
    shift: bool


class TerminalView(QWidget):
    """A program in a terminal, as VTE shows one: a screen of cells in the theme's colours and a
    monospace font, the size of the widget, and the keys typed there as the program's input. The
    program is started by `start`; `exited` tells of its end, with its status as waitpid() gives
    it, `rang` that it rang the bell, `titled` of the title that it set, see Terminal.title, and
    `reported` and `outdated` of what the program in tmux's pane says it does, see StatusReader.

    The mouse goes to the program when it asks for it, as tmux does; with Shift held, it selects
    instead, which Ctrl+Shift+C copies, and Ctrl+Shift+V pastes. There is no scrollback of its own:
    tmux keeps what scrolled off, see D_terminal_tmux.

    With Shift held, a web address that the screen shows is underlined under the pointer, which
    becomes a hand, and a click on it, let go where it was pressed, gives the address to
    `followed`: as in Alacritty. A link that a program set behind its text, OSC 8, is underlined
    with no key held, as in qtermwidget, and a click on it, whose press still goes to the program,
    spells its address out in a LinkPopup, whose Open button gives it to `followed`; with Shift, a
    link whose text is its very address goes there at once. See horda.links and D_terminal_links.
    Elsewhere the pointer is an arrow while a click goes to the program, and an I-beam where a drag
    selects.

    What the program prints is the VM's, see horda.terminal.
    """

    exited = Signal(int)
    rang = Signal()
    titled = Signal(str)
    followed = Signal(str)
    dropped = Signal()
    """The program reads nothing, and keys typed to it were dropped, see horda.terminal.Program."""
    reported = Signal(object)
    """A Status, or None."""
    outdated = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        # For the link under the pointer, also with no button down.
        self.setMouseTracking(True)
        self._terminal = Terminal(
            80,
            24,
            self._drawn,
            self._ended,
            self._bell,
            self._titled,
            self._dropped,
            on_status=self._reported,
            on_outdated=self._outdated,
        )
        self._theme = themes.read(themes.DEFAULT)
        self._colours: dict[str, QColor] = {}
        self._font = qt_font(FALLBACK_FONT)
        self._scale = 1.0
        self._fonts: dict[tuple[bool, bool], QFont] = {}
        self._cell = (8.0, 16)
        self._ascent = 12.0
        self._cursor = (0, 0)
        self._selection: _Selection | None = None
        self._selecting = False
        self._pressed: int | None = None
        """The button whose press went to the program, so that its release does too."""
        self._scrolled = 0.0
        """A touchpad's pixels, or a wheel's angle, not yet a whole click."""
        self._pointer: QPointF | None = None
        """Where the pointer is, while it is over the terminal."""
        self._held = Qt.KeyboardModifier.NoModifier
        """The keys held, as the last key or press had them: on Wayland, Qt's
        queryKeyboardModifiers() may say none while Shift is held, and a move or a release may come
        with the keys of before a key let go (R_headless_keys)."""
        self._link: Link | None = None
        """The link under the pointer, underlined."""
        self._clicked: _Click | None = None
        """The press on a link, which acts if the button is let go there."""
        self._followed: Link | None = None
        """The link that the last click acted on, if it acted."""
        self._popup = LinkPopup(self)
        self._popup.opened.connect(self.followed.emit)
        self._measure()

    @property
    def running(self) -> bool:
        return self._terminal.running

    @property
    def title(self) -> str:
        """See Terminal.title."""
        return self._terminal.title

    @property
    def status(self) -> Status | None:
        """See Terminal.status."""
        return self._terminal.status

    @property
    def at_line_start(self) -> bool:
        """Whether the cursor is at the start of a line."""
        return int(self._terminal.screen.cursor.x) == 0

    @property
    def scale(self) -> float:
        """How far the font is zoomed, 1 for 100 %."""
        return self._scale

    @property
    def cell_height(self) -> int:
        """A line's height in pixels."""
        return self._cell[1]

    @property
    def cell_width(self) -> float:
        """A column's width in pixels."""
        return self._cell[0]

    @property
    def font_description(self) -> str:
        """The font, unzoomed, as Pango describes it."""
        return describe_font(self._font)

    def select_all(self) -> None:
        """Selects all that the screen shows, for Ctrl+Shift+C to copy."""
        screen = self._terminal.screen
        self._selection = _Selection((0, 0), (screen.columns - 1, screen.lines - 1))
        self.update()

    def text(self) -> str:
        """What the screen shows, a line each, without the spaces at their ends."""
        lines = [line.rstrip() for line in self._terminal.screen.display]
        return "\n".join(lines).rstrip("\n")

    def start(self, argv: list[str]) -> None:
        """Runs `argv` in the terminal. Raises OSError if it can't."""
        self._terminal.start(argv)

    def hold_keys(self) -> None:
        """See Terminal.hold_keys."""
        self._terminal.hold_keys()

    def drop_keys(self) -> None:
        self._terminal.drop_keys()

    def feed(self, data: bytes) -> None:
        """Horda's own text, never a VM's."""
        self._terminal.feed(data)

    def reset(self) -> None:
        """See Terminal.reset."""
        self._terminal.reset()
        self.update()

    def hang_up(self) -> None:
        self._terminal.hang_up()

    def stop(self) -> None:
        """Hangs up on the program, and tells of nothing any more: the tab is closing."""
        self._terminal.close()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._colours.clear()
        self.update()

    def set_font(self, description: str) -> None:
        """As Pango describes it, such as `DejaVu Sans Mono 11`."""
        self._font = qt_font(description)
        self._measure()

    def zoom(self, level: float) -> None:
        """Scales the font, 1 for 100 %, as a code tab zooms its page."""
        self._scale = level
        self._measure()

    def copy(self) -> None:
        """What is selected, to the clipboard."""
        selected = self._selected_text()
        if selected:
            QGuiApplication.clipboard().setText(selected, QClipboard.Mode.Clipboard)

    def paste(self, mode: QClipboard.Mode = QClipboard.Mode.Clipboard) -> None:
        text = QGuiApplication.clipboard().text(mode)
        if text:
            self._type(paste_text(text, self._terminal.private_mode(2004)).encode())

    def sizeHint(self) -> QSize:
        width, height = self._cell
        return QSize(math.ceil(80 * width), 24 * height)

    def focusNextPrevChild(self, next: bool) -> bool:
        """Tab and Shift+Tab are the program's, never a move of the focus."""
        return False

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """A key closes the popup, if it is there; Escape does nothing else."""
        self._held = event.modifiers()
        if event.key() == Qt.Key.Key_Shift:
            self._held |= SHIFT
            self._hover()
        if self._popup.isVisible():
            self._popup.dismiss()
            if event.key() == Qt.Key.Key_Escape:
                return
        held = event.modifiers() & (SHIFT | ALT | CTRL)
        if held == CTRL | SHIFT and event.key() == Qt.Key.Key_C:
            self.copy()
        elif held == CTRL | SHIFT and event.key() == Qt.Key.Key_V:
            self.paste()
        else:
            sent = key_bytes(event, self._terminal.private_mode(1))
            if sent:
                self._type(sent)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        self._held = event.modifiers()
        if event.key() == Qt.Key.Key_Shift:
            self._held &= ~SHIFT
            self._hover()
        super().keyReleaseEvent(event)

    def inputMethodEvent(self, event: QInputMethodEvent) -> None:
        """What an input method or a dead key composed, such as `é`."""
        if event.commitString():
            self._type(event.commitString().encode())
        event.accept()

    def inputMethodQuery(self, query: Qt.InputMethodQuery) -> object:
        if query == Qt.InputMethodQuery.ImCursorRectangle:
            return self._cell_rect(*self._cursor_cell()).toRect()
        return super().inputMethodQuery(query)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self._focus_changed("\x1b[I")

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self._popup.dismiss()
        self._held = Qt.KeyboardModifier.NoModifier
        self._focus_changed("\x1b[O")

    def hideEvent(self, event: QHideEvent) -> None:
        self._popup.dismiss()
        super().hideEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Closes the popup, if it is there. A press on a link, which goes to the program, or
        starts a selection, as any other, acts if the button is let go there, see `_act`."""
        self._held = event.modifiers()
        self._popup.dismiss()
        self._clicked = None
        if event.button() == Qt.MouseButton.LeftButton:
            at, shift = event.position(), bool(self._held & SHIFT)
            link = self._link_at(at, shift)
            if link is not None:
                self._clicked = _Click(link, self._cell_at(at), shift)
        button = _BUTTONS.get(event.button())
        if button is not None and self._mouse_to_program(event):
            self._pressed = button
            self._send_mouse(button, event, pressed=True)
        elif event.button() == Qt.MouseButton.LeftButton:
            cell = self._cell_at(event.position())
            self._selection = _Selection(cell, cell)
            self._selecting = True
            self.update()
        elif event.button() == Qt.MouseButton.MiddleButton:
            self.paste(QClipboard.Mode.Selection)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """A press like any other: tmux tells a double click by the time between them. But a link
        acts once, if the first click acted on it: a double click selects a word."""
        self.mousePressEvent(event)
        if self._clicked is not None and self._clicked.link == self._followed:
            self._clicked = None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._pointer = event.position()
        if self._clicked is not None and self._cell_at(event.position()) != self._clicked.cell:
            self._clicked = None  # a drag, which selects, also from a link
        if self._pressed is not None:
            if self._terminal.private_mode(1002) or self._terminal.private_mode(1003):
                self._send_mouse(self._pressed, event, pressed=True, moved=True)
        elif self._selecting and self._selection is not None:
            cell = self._cell_at(event.position())
            self._selection = _Selection(self._selection.anchor, cell)
            self.update()
        self._hover()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        clicked, self._clicked, self._followed = self._clicked, None, None
        if clicked is not None and (
            event.button() != Qt.MouseButton.LeftButton
            or self._link_at(event.position(), clicked.shift) != clicked.link
        ):
            clicked = None
        if self._pressed is not None and _BUTTONS.get(event.button()) == self._pressed:
            self._send_mouse(self._pressed, event, pressed=False)
            self._pressed = None
        elif self._selecting:
            self._selecting = False
            if clicked is not None:
                self._selection = None
                self.update()
            elif selected := self._selected_text():
                QGuiApplication.clipboard().setText(selected, QClipboard.Mode.Selection)
        if clicked is not None:
            self._followed = clicked.link
            self._act(clicked, event.position())
        self._hover()

    def leaveEvent(self, event: QEvent) -> None:
        self._pointer = None
        self._hover()
        super().leaveEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """To the program as clicks of the wheel, if it takes the mouse: a touchpad's as one click
        for every line's height of the finger, as VTE does from 0.84.4 on (R_touchpad_scrolling),
        which tmux scrolls back 5 lines. Without, nothing: there is nothing to scroll back."""
        if not self._mouse_to_program(event):
            event.ignore()
            return
        touchpad = event.phase() != Qt.ScrollPhase.NoScrollPhase
        if touchpad and not event.pixelDelta().isNull():
            self._scrolled += event.pixelDelta().y() / self._cell[1]
        else:
            self._scrolled += event.angleDelta().y() / 120
        clicks = int(self._scrolled)
        self._scrolled -= clicks
        for _ in range(abs(clicks)):
            self._send_mouse(64 if clicks > 0 else 65, event, pressed=True)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        screen = self._terminal.screen
        height = self._cell[1]
        painter.fillRect(event.rect(), self._colour("default", self._theme.background))
        first = max(0, event.rect().top() // height)
        last = min(screen.lines, event.rect().bottom() // height + 1)
        for line in range(first, last):
            self._paint_line(painter, line)
        self._paint_cursor(painter)
        painter.end()

    def _type(self, data: bytes) -> None:
        if self._selection is not None:
            self._selection = None
            self.update()
        self._terminal.write(data)

    def _focus_changed(self, report: str) -> None:
        self.update(self._cell_rect(*self._cursor_cell()).toAlignedRect())
        if self._terminal.private_mode(1004):
            self._terminal.write(report.encode())

    def _mouse_to_program(self, event: QMouseEvent | QWheelEvent) -> bool:
        return not event.modifiers() & SHIFT and self._takes_mouse()

    def _takes_mouse(self) -> bool:
        """Whether the program asked for the mouse, as tmux does."""
        return any(self._terminal.private_mode(mode) for mode in _MOUSE_MODES)

    def _send_mouse(
        self, button: int, event: QMouseEvent | QWheelEvent, pressed: bool, moved: bool = False
    ) -> None:
        """In xterm's SGR form, if the program asked for it (1006), as tmux does; else in X10's,
        which reaches 223 columns at most."""
        column, line = self._cell_at(event.position())
        held = event.modifiers()
        code = button + 4 * bool(held & SHIFT) + 8 * bool(held & ALT) + 16 * bool(held & CTRL)
        code += 32 if moved else 0
        if self._terminal.private_mode(1006):
            end = "M" if pressed else "m"
            self._terminal.write(f"\x1b[<{code};{column + 1};{line + 1}{end}".encode())
        elif column < 223 and line < 223:
            code = code if pressed else 3
            self._terminal.write(bytes([0x1B, 0x5B, 0x4D, 32 + code, 33 + column, 33 + line]))

    def _measure(self) -> None:
        """The cell, from the font: as wide as its letters, every style alike, and as high as its
        lines, in whole pixels so that the lines meet."""
        base = QFont(self._font)
        base.setPointSizeF(self._font.pointSizeF() * self._scale)
        base.setKerning(False)
        metrics = QFontMetricsF(base)
        width = metrics.horizontalAdvance("M")
        height = max(1, math.ceil(metrics.height()))
        self._fonts = {}
        for bold, italic in product((False, True), repeat=2):
            font = QFont(base)
            font.setBold(bold or base.bold())
            font.setItalic(italic or base.italic())
            off = width - QFontMetricsF(font).horizontalAdvance("M")
            if off:
                font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, off)
            self._fonts[bold, italic] = font
        self._cell = (width, height)
        self._ascent = metrics.ascent() + (height - metrics.height()) / 2
        self.updateGeometry()
        self._fit()

    def _fit(self) -> None:
        """As many cells as the widget holds."""
        width, height = self._cell
        columns = max(2, int(self.width() / width))
        lines = max(1, self.height() // height)
        screen = self._terminal.screen
        if (columns, lines) != (screen.columns, screen.lines):
            self._selection = None
            self._show_link(None)
            self._popup.dismiss()
            self._point()
            self._terminal.resize(columns, lines, self.width(), self.height())
        self.update()

    def _drawn(self) -> None:
        """Repaints the lines that changed, and where the cursor was and is."""
        if not shiboken6.isValid(self):
            return
        screen = self._terminal.screen
        lines = set(screen.dirty)
        screen.dirty.clear()
        cursor = self._cursor_cell()
        if cursor != self._cursor:
            lines |= {self._cursor[1], cursor[1]}
            self._cursor = cursor
        height = self._cell[1]
        for line in lines:
            self.update(QRect(0, line * height, self.width(), height))
        if self._pointer is not None:
            self._hover()  # what the screen shows under the pointer may have changed

    def _hover(self) -> None:
        """Underlines the link under the pointer, and shows a hand there: one that a program set,
        as qtermwidget does, and while Shift is held, an address that the text shows, as Alacritty
        does. Nothing while a button goes to the program or drags a selection, unless from a
        link."""
        link = None
        busy = (self._pressed is not None or self._selecting) and self._clicked is None
        if self._pointer is not None and not busy:
            link = self._link_at(self._pointer, bool(self._held & SHIFT))
        self._show_link(link)
        self._point()

    def _show_link(self, link: Link | None) -> None:
        if link == self._link:
            return
        height = self._cell[1]
        for shown in (self._link, link):
            for line, _, _ in shown.spans if shown is not None else ():
                self.update(QRect(0, line * height, self.width(), height))
        self._link = link

    def _point(self) -> None:
        """The pointer, as Alacritty shows it (R_alacritty): a hand over the link underlined; an
        arrow where a click goes to the program, as it takes the mouse and Shift isn't held, or
        a button already went to it; else an I-beam, where a drag selects."""
        if self._link is not None:
            shape = Qt.CursorShape.PointingHandCursor
        elif self._pressed is not None or (
            not self._selecting and not self._held & SHIFT and self._takes_mouse()
        ):
            shape = Qt.CursorShape.ArrowCursor
        else:
            shape = Qt.CursorShape.IBeamCursor
        if self.cursor().shape() != shape:
            self.setCursor(shape)

    def _link_at(self, at: QPointF, shift: bool) -> Link | None:
        """The link that a program set at this point, if any, or with `shift`, the address that the
        screen shows there; none below or right of its cells."""
        screen = self._terminal.screen
        width, height = self._cell
        if not (0 <= at.x() < screen.columns * width and 0 <= at.y() < screen.lines * height):
            return None
        column, line = self._cell_at(at)

        def row(y: int) -> list[str]:
            cells = screen.buffer[y]
            return [cells[x].data for x in range(screen.columns)]

        found = links.set_link_at(row, screen.link_at, screen.lines, column, line)
        if found is None and shift:
            found = links.link_at(row, screen.lines, column, line)
        return found

    def _act(self, clicked: _Click, at: QPointF) -> None:
        """The button let go on the link that it was pressed on: an address that the text shows,
        clicked with Shift, goes to `followed`, and so does a link that a program set, clicked with
        Shift, whose text is its very address, unless that is funny; the popup spells out any other
        link's address, or says what is funny about it (D_terminal_links)."""
        link = clicked.link
        funny = link.from_program and links.judge(link.address).funny is not None
        if clicked.shift and link.shown and not funny:
            self.followed.emit(link.address)
        else:
            self._popup.ask(link.address, at.toPoint(), self._cell[1])

    def _ended(self, status: int) -> None:
        if shiboken6.isValid(self):
            self._drawn()
            self.exited.emit(status)

    def _bell(self) -> None:
        if shiboken6.isValid(self):
            self.rang.emit()

    def _titled(self, title: str) -> None:
        if shiboken6.isValid(self):
            self.titled.emit(title)

    def _dropped(self) -> None:
        if shiboken6.isValid(self):
            self.dropped.emit()

    def _reported(self, status: Status | None) -> None:
        if shiboken6.isValid(self):
            self.reported.emit(status)

    def _outdated(self) -> None:
        if shiboken6.isValid(self):
            self.outdated.emit()

    def _cursor_cell(self) -> tuple[int, int]:
        screen = self._terminal.screen
        return min(screen.cursor.x, screen.columns - 1), min(screen.cursor.y, screen.lines - 1)

    def _cell_at(self, at: QPointF) -> tuple[int, int]:
        screen = self._terminal.screen
        column = min(max(int(at.x() / self._cell[0]), 0), screen.columns - 1)
        line = min(max(int(at.y() // self._cell[1]), 0), screen.lines - 1)
        return column, line

    def _cell_rect(self, column: int, line: int, columns: int = 1) -> QRectF:
        width, height = self._cell
        return QRectF(column * width, line * height, columns * width, height)

    def _colour(self, value: str, default: str) -> QColor:
        """A colour of pyte's: `default`, one of the theme's 16, or one of its own, `rrggbb`."""
        if value == "default":
            value = default
        elif value in _PALETTE:
            value = self._theme.palette[_PALETTE[value]]
        else:
            value = f"#{value}"
        colour = self._colours.get(value)
        if colour is None:
            colour = self._colours[value] = QColor(value)
        return colour

    def _colours_of(self, cell: Char, selected: bool) -> tuple[QColor, QColor]:
        theme = self._theme
        foreground = self._colour(cell.fg, theme.foreground)
        background = self._colour(cell.bg, theme.background)
        if cell.reverse:
            foreground, background = background, foreground
        if selected:
            if theme.selection is None:
                foreground, background = background, foreground
            else:
                background = self._colour("default", theme.selection)
                if theme.selection_text is not None:
                    foreground = self._colour("default", theme.selection_text)
        return foreground, background

    def _paint_line(self, painter: QPainter, line: int) -> None:
        """In runs of cells that look alike: a rectangle for their background, unless it is the
        terminal's, and their text. A character other than ASCII is drawn in its own cell, as a font
        that stands in for the terminal's may draw it wider."""
        screen = self._terminal.screen
        cells = screen.buffer[line]
        columns = screen.columns
        default = self._colour("default", self._theme.background)
        selected_from, selected_to = (
            self._selection.columns(line, columns) if self._selection else (0, 0)
        )
        width, height = self._cell
        top = line * height
        baseline = top + self._ascent
        column = 0
        while column < columns:
            cell = cells[column]
            selected = selected_from <= column < selected_to
            look = (*cell[1:], selected)
            end = column + 1
            while end < columns and (*cells[end][1:], selected_from <= end < selected_to) == look:
                end += 1
            foreground, background = self._colours_of(cell, selected)
            if background != default:
                painter.fillRect(self._cell_rect(column, line, end - column), background)
            painter.setFont(self._fonts[cell.bold, cell.italics])
            painter.setPen(foreground)
            run: list[str] = []
            run_from = column
            for at in range(column, end + 1):
                data = cells[at].data if at < end else ""
                if len(data) == 1 and " " <= data < "\x7f":
                    run.append(data)
                    continue
                text = "".join(run).rstrip()
                if text.strip():
                    painter.drawText(QPointF(run_from * width, baseline), text)
                run, run_from = [], at + 1
                if data.strip():
                    painter.drawText(QPointF(at * width, baseline), data)
            if cell.underscore:
                under = baseline + max(1.0, height / 16)
                painter.drawLine(QPointF(column * width, under), QPointF(end * width, under))
            if cell.strikethrough:
                middle = top + height / 2
                painter.drawLine(QPointF(column * width, middle), QPointF(end * width, middle))
            column = end
        for at, start, end in self._link.spans if self._link is not None else ():
            if at == line:
                # In the colour of its first letter.
                selected = selected_from <= start < selected_to
                painter.setPen(self._colours_of(cells[start], selected)[0])
                under = baseline + max(1.0, height / 16)
                painter.drawLine(QPointF(start * width, under), QPointF(end * width, under))

    def _paint_cursor(self, painter: QPainter) -> None:
        """A block in the cursor's colour, the character in it in the cursor's text colour; only
        its outline without the focus."""
        screen = self._terminal.screen
        if screen.cursor.hidden:
            return
        column, line = self._cursor_cell()
        cell = screen.buffer[line][column]
        foreground, background = self._colours_of(cell, False)
        cursor = self._colour("default", self._theme.cursor) if self._theme.cursor else foreground
        rect = self._cell_rect(column, line)
        if not self.hasFocus():
            painter.setPen(cursor)
            painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))
            return
        painter.fillRect(rect, cursor)
        if cell.data.strip():
            text = self._theme.cursor_text
            painter.setPen(self._colour("default", text) if text else background)
            painter.setFont(self._fonts[cell.bold, cell.italics])
            painter.drawText(QPointF(rect.left(), line * self._cell[1] + self._ascent), cell.data)

    def _selected_text(self) -> str:
        if self._selection is None:
            return ""
        screen = self._terminal.screen
        (_, top), (_, bottom) = self._selection.bounds()
        lines = []
        for line in range(top, bottom + 1):
            start, end = self._selection.columns(line, screen.columns)
            cells = screen.buffer[line]
            lines.append("".join(cells[column].data for column in range(start, end)).rstrip())
        return "\n".join(lines)
