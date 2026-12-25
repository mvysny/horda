"""A terminal in the window that qtermwidget draws, in C++: as horda.ui.terminal_view's, but with
an eighth of the processor, which lazygit's diff needs while it scrolls (R_qtermwidget,
D_qtermwidget)."""

import fcntl
import hashlib
import logging
import math
import os
import struct
import tempfile
import termios
import tty
from collections.abc import Callable
from pathlib import Path

import shiboken6
from PySide6.QtCore import (
    SIGNAL,
    QEvent,
    QObject,
    QPoint,
    QSocketNotifier,
    Qt,
    QUrl,
    Signal,
    SignalInstance,
)
from PySide6.QtGui import (
    QClipboard,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QGuiApplication,
    QHideEvent,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from horda import links, themes
from horda.links import Link
from horda.terminal import (
    ModeReader,
    Program,
    Status,
    StatusReader,
    TitleReader,
    WindowOpsFilter,
    plain_title,
    rectangle_text,
)
from horda.terminal_style import FALLBACK_FONT
from horda.themes import Theme
from horda.ui.link_popup import LinkPopup
from horda.ui.qtermwidget import HotSpot, QTermWidget
from horda.ui.terminal_font import describe_font, qt_font
from horda.ui.terminal_input import ALT, CTRL, ESCAPE, SHIFT, WheelClicks, key_bytes, paste_text

_SHIFTED = {
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_Left,
    Qt.Key.Key_Right,
    Qt.Key.Key_PageUp,
    Qt.Key.Key_PageDown,
    Qt.Key.Key_Home,
    Qt.Key.Key_End,
}
_FIRST_F_KEYS = {Qt.Key.Key_F1, Qt.Key.Key_F2, Qt.Key.Key_F3, Qt.Key.Key_F4}

MARGIN = 1
"""How far qtermwidget's cells are from its display's edges, in pixels."""

_REPCHAR = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefgjijklmnopqrstuvwxyz0123456789./+@"
"""What qtermwidget measures a column's width by, `TerminalDisplay::fontChange`'s, typo and all."""


VISIBLE = 16
"""How much darker than the blocks beside it, of 255, a line between them is seen."""


def fitted(font: QFont, cell_width: int, pixel_ratio: float) -> QFont:
    """The font as qtermwidget is to draw it, in cells as wide as it measured them. It hints a font
    fully, which rounds each glyph's advance to whole pixels, in bold other than in regular in Noto
    Sans Mono, Fedora's `Monospace`, so that a run of text ends pixels away from its cells for each
    character; and a glyph narrower than its cell leaves a line between block characters, U+2580 to
    U+259F, as in Claude Code's mascot (R_qtermwidget). So: hinted in height alone, stretched to
    fill the cell, and spaced to be as wide as it. Where a glyph's edge is soft, as on a display
    scaled to 150 % or with subpixels smoothed, it goes up to half a pixel of the screen's further,
    no more than the lines need, as letters widen too."""
    fits = QFont(font)
    fits.setHintingPreference(QFont.HintingPreference.PreferVerticalHinting)
    advance = _advance(fits)
    for overlap in (0, 0.25, 0.5):
        fits.setStretch(math.ceil(100 * (cell_width + overlap / pixel_ratio) / advance))
        fits.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
        fits.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, cell_width - _advance(fits))
        bold = QFont(fits)
        bold.setBold(True)
        if not any(_shows_lines(drawn, cell_width, pixel_ratio) for drawn in (fits, bold)):
            break
    return fits


def _advance(font: QFont) -> float:
    return QFontMetricsF(font).horizontalAdvance(_REPCHAR) / len(_REPCHAR)


def _shows_lines(font: QFont, cell_width: int, pixel_ratio: float) -> bool:
    """Whether a line is seen between block characters in this font, on a display of this scale."""
    blocks = _Blocks(font, cell_width)
    image = QImage(
        math.ceil(blocks.width() * pixel_ratio),
        math.ceil(blocks.height() * pixel_ratio),
        QImage.Format.Format_RGB32,
    )
    image.setDevicePixelRatio(pixel_ratio)
    blocks.render(image)
    middle = image.height() // 2
    inside = range(
        math.ceil((MARGIN + 1) * pixel_ratio),
        math.floor((blocks.width() - MARGIN - 1) * pixel_ratio),
    )
    colours = (image.pixelColor(x, middle) for x in inside)
    return any(min(c.red(), c.green(), c.blue()) < 255 - VISIBLE for c in colours)


class _Blocks(QWidget):
    """A few block characters, white on black, where qtermwidget would draw them; never shown. A
    widget, as Qt smooths subpixels in no picture that is painted without one (R_qtermwidget)."""

    COUNT = 8

    def __init__(self, font: QFont, cell_width: int) -> None:
        super().__init__()
        self._font = font
        self.resize(2 * MARGIN + self.COUNT * cell_width, QFontMetrics(font).height())

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        painter.setFont(self._font)
        painter.setPen(Qt.GlobalColor.white)
        painter.drawText(MARGIN, QFontMetrics(self._font).ascent(), "█" * self.COUNT)
        painter.end()


def own_key(event: QKeyEvent, extended_keys: bool) -> bytes | None:
    """What Horda sends for a key that qtermwidget's `default.keytab` sends other than xterm and
    VTE do, or other in one version than in another (R_qtermwidget), as TerminalView sends it:
    Backspace, `^?`, and `^H` with Ctrl; Ctrl+Space, NUL; Shift+Return, Return; F1 to F4 with
    modifiers; Shift with the arrows, the page keys, Home and End, also off the alternate screen,
    where qtermwidget would scroll a history that tmux keeps instead (D_terminal_tmux); and
    Escape, also as Ctrl+[, to a program that reads `extended_keys`, see key_bytes. None for the
    others, which qtermwidget sends."""
    key, held = event.key(), event.modifiers() & (SHIFT | ALT | CTRL)
    ours = (
        key == Qt.Key.Key_Backspace
        or (key == Qt.Key.Key_Space and held & CTRL)
        or (key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and held & SHIFT)
        or (key in _FIRST_F_KEYS and held)
        or (key in _SHIFTED and held & SHIFT)
    )
    sent = key_bytes(event, application_cursor=False, extended_keys=extended_keys)
    return sent if ours or (extended_keys and sent == ESCAPE) else None


RESET = (
    b"\x1b[0m\x1b7\x1b[r\x1b8\x1b[?25h\x1b[?1l\x1b>"
    b"\x1b[?9l\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1005l\x1b[?1006l\x1b[?1015l"
    b"\x1b[?1004l\x1b[?2004l"
)
"""What a lost connection leaves switched on, switched off, and the cursor where it is: the
colours, the margins, a hidden cursor, the cursor keys' and keypad's modes, the mouse sent to
the program, the focus reported to it, bracketed paste. What the screen shows stays."""

_schemes: tempfile.TemporaryDirectory[str] | None = None
"""The themes as qtermwidget reads them, for as long as Horda runs; made for the first."""


def colour_scheme(theme: Theme) -> Path:
    """The theme as a Konsole colour scheme, which qtermwidget reads, in a file named after what
    it holds: qtermwidget keeps a scheme by its name. Its bright foreground and background are the
    normal ones."""
    lines = ["[General]", f"Description=Horda {theme.id}", "Opacity=1", ""]
    entries = [("Foreground", theme.foreground), ("Background", theme.background)]
    entries += [("ForegroundIntense", theme.foreground), ("BackgroundIntense", theme.background)]
    entries += [(f"Color{i}", theme.palette[i]) for i in range(8)]
    entries += [(f"Color{i}Intense", theme.palette[i + 8]) for i in range(8)]
    for name, colour in entries:
        red, green, blue = (int(colour[at : at + 2], 16) for at in (1, 3, 5))
        lines += [f"[{name}]", f"Color={red},{green},{blue}", ""]
    text = "\n".join(lines)
    name = "horda-" + hashlib.sha256(text.encode()).hexdigest()[:16]
    global _schemes
    if _schemes is None:
        _schemes = tempfile.TemporaryDirectory(prefix="horda-colours-")
    path = Path(_schemes.name) / f"{name}.colorscheme"
    if not path.exists():
        path.write_text(text, encoding="utf-8")
    return path


def cursor_colour(theme: Theme) -> bytes:
    """What gives qtermwidget the theme's cursor colour, which a Konsole colour scheme can't:
    OSC 12. Without a colour, for a theme that names none, the cursor has that of the text again,
    as in TerminalView. qtermwidget 2.3.0 takes no notice (R_qtermwidget)."""
    return b"\x1b]12;%s\x07" % (theme.cursor or "").encode()


class QTermView(QWidget):
    """A program in a terminal that qtermwidget draws: what TerminalView is, to TerminalTab, but
    for the screen's cells, which qtermwidget keeps.

    The program runs in a pty of Horda's own, a `Program`, as in TerminalView; qtermwidget's pty
    runs nothing. What the program prints goes into qtermwidget's pty, and the keys and answers
    that qtermwidget writes there come out to the program: so Horda sees every byte, reads the
    title and what the program says it does out of them itself, makes xterm's window operations
    nothing, reads the modes that a paste, the wheel and a middle click depend on, and lets the
    program wait while qtermwidget can't take more. A link that a program sets, OSC 8, asks
    first, as in TerminalView, see `_released`; where qtermwidget can't say which hot spot is one,
    it has none (D_terminal_links). The path of a file, which qtermwidget doesn't look for, Horda
    finds in the text itself, see `_path_at`; the pointer alone shows it, as it is qtermwidget that
    underlines (D_open_paths). Horda pastes, not qtermwidget, and nothing dropped is typed
    (D_qtermwidget). A drag with Ctrl as well as Shift selects a rectangle, as in TerminalView: the
    rectangle is qtermwidget's, its text Horda's, see `_rectangle_text` (D_rectangle_copy). The
    program ends with qtermwidget's widget, however that goes. Raises RuntimeError if qtermwidget
    can't draw here.
    """

    exited = Signal(int)
    rang = Signal()
    titled = Signal(str)
    followed = Signal(str)
    pointed = Signal(object)
    """See TerminalView."""
    dropped = Signal()
    """The program reads nothing, and keys typed to it were dropped, see horda.terminal.Program."""
    reported = Signal(object)
    """What the program in tmux's pane says it does, a Status, or None, see StatusReader."""
    outdated = Signal()
    """tmux passes on nothing of what that program says, see StatusReader."""

    def __init__(self) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._native = QTermWidget()
        native = self._native
        native.set_history_size(0)  # tmux keeps what scrolled off, see D_terminal_tmux
        if not native.knows_hot_spots:
            native.turn_off_links_of_programs()  # it couldn't tell one from an address
        native.set_size_hint(False)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.addWidget(native.widget)
        self.setFocusProxy(native.widget)
        self._display = native.display
        self._display.setAcceptDrops(False)  # qtermwidget would type the text unbracketed
        self._popup = LinkPopup(self._display)
        self._popup.opened.connect(self.followed.emit)
        self._fd = native.slave_fd
        try:
            if self._fd < 0:
                raise OSError("it has no pty")
            tty.setraw(self._fd)  # bytes as they are, and nothing echoed
            os.set_blocking(self._fd, False)
            columns, lines = self._size()
        except (OSError, termios.error) as e:
            raise RuntimeError(f"qtermwidget's pty doesn't work: {e}") from e
        self._unsent = bytearray()
        self._at_line_start = True
        self._titles = TitleReader()
        self._window_ops = WindowOpsFilter()
        self._modes = ModeReader()
        self._title = ""
        self._stopped = False
        self._theme = themes.read(themes.DEFAULT)
        self._font = qt_font(FALLBACK_FONT)
        self._scale = 1.0
        self._cell = (1, 1)
        """A cell's width and height, as qtermwidget measured them, see `_apply_font`."""
        self._pixel_ratio = 1.0
        """The display's scale that the font was made to fit the cells at."""
        self._wheel_clicks = WheelClicks()
        self._passing = False
        """An event on its way to qtermwidget, which it takes as it is: a wheel's click, or the
        release that ends a rectangle, see `_end_rectangle`."""
        self._dragging_rectangle = False
        """Whether the left button is down, pressed with Ctrl, for a selection: a rectangle's."""
        self._rectangle = False
        """Whether what qtermwidget shows selected is a rectangle that a drag with Ctrl made."""
        self._middle_pasted = False
        """A middle button pressed, which pasted: its release is no click of the program's."""
        self._pressed: tuple[Qt.KeyboardModifier, QPoint, HotSpot | None] | None = None
        """The keys held at the left button's press, where, and the hot spot there, see `_link`."""
        self._activated: str | None = None
        """The address that qtermwidget handed on at that press, followed at the release."""
        self._path: Link | None = None
        """The path under the pointer at that press, if Shift was held."""
        self._pointer: QPoint | None = None
        """Where the pointer is on qtermwidget's display, while it is over it."""
        self._display.installEventFilter(self)
        self._point(Qt.KeyboardModifier.NoModifier)
        dropped = self._unless_stopped(self.dropped)
        self._program = Program(columns, lines, self._printed, self._exited, dropped)
        reported, outdated = (
            self._unless_stopped(self.reported),
            self._unless_stopped(self.outdated),
        )
        self._statuses = StatusReader(self._program.write, reported, outdated)
        # Also without `stop`: nothing writes into the pty that Qt closed with the widget.
        native.widget.destroyed.connect(self._program.close)
        self._typed = QSocketNotifier(self._fd, QSocketNotifier.Type.Read, self)
        self._typed.activated.connect(self._read_keys)
        self._writable = QSocketNotifier(self._fd, QSocketNotifier.Type.Write, self)
        self._writable.setEnabled(False)
        self._writable.activated.connect(self._flush)
        rang = self._unless_stopped(self.rang)
        QObject.connect(native.widget, SIGNAL("bell(QString)"), lambda _message: rang())
        QObject.connect(native.widget, SIGNAL("urlActivated(QUrl,bool)"), self._link)
        QObject.connect(self._display, SIGNAL("changedContentSizeSignal(int,int)"), self._fit)
        self.set_theme(self._theme)
        self._apply_font()

    @property
    def running(self) -> bool:
        return self._program.running

    @property
    def title(self) -> str:
        """See Terminal.title."""
        return self._title

    @property
    def status(self) -> Status | None:
        """See Terminal.status."""
        return self._statuses.status

    @property
    def at_line_start(self) -> bool:
        """Whether the cursor is at the start of a line, as far as Horda can tell: whether what
        was drawn last, if anything, ended a line. qtermwidget keeps the cursor to itself."""
        return self._at_line_start

    @property
    def scale(self) -> float:
        """How far the font is zoomed, 1 for 100 %."""
        return self._scale

    @property
    def font_description(self) -> str:
        """The font, unzoomed, as Pango describes it."""
        return describe_font(self._font)

    @property
    def cell_height(self) -> int:
        """A line's height in pixels, as qtermwidget measures its font."""
        return self._cell[1]

    @property
    def cell_width(self) -> float:
        """A column's width in pixels, as qtermwidget measures its font: the mean advance of the
        letters, digits and marks of its `REPCHAR`, rounded."""
        return self._cell[0]

    @property
    def screen_size(self) -> tuple[int, int]:
        """The columns and lines of the screen that qtermwidget draws."""
        return self._native.screen_size()

    def select_all(self) -> None:
        """Selects all that the screen shows, for Ctrl+Shift+C to copy."""
        self._rectangle = False
        self._native.select_all()

    def text(self) -> str:
        """What the screen shows, a line each, without the spaces at their ends."""
        lines = [line.rstrip() for line in self._native.text().splitlines()]
        return "\n".join(lines).rstrip("\n")

    def start(self, argv: list[str]) -> None:
        """Runs `argv` in the terminal. Raises OSError if it can't."""
        self._fit()
        self._program.start(argv)

    def hold_keys(self) -> None:
        """See Program.hold_keys."""
        self._fit()
        self._program.hold_keys()

    def drop_keys(self) -> None:
        self._program.drop_keys()

    def feed(self, data: bytes) -> None:
        """Horda's own text, never a VM's."""
        self._draw(data)

    def reset(self) -> None:
        """See Terminal.reset."""
        self._window_ops = WindowOpsFilter()  # what the lost connection cut off never went on
        self._draw(RESET + cursor_colour(self._theme), line=False)
        self._titles = TitleReader()
        self._set_title("")
        self._statuses.restart()

    def hang_up(self) -> None:
        self._program.hang_up()

    def stop(self) -> None:
        """Hangs up on the program, and tells of nothing any more, nor writes into qtermwidget's
        pty: the tab is closing."""
        self._stopped = True
        self._typed.setEnabled(False)
        self._writable.setEnabled(False)
        self._unsent.clear()
        self._program.close()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        try:
            self._native.set_colour_scheme(colour_scheme(theme))
        except OSError as e:
            logging.getLogger(__name__).warning(
                "the colours of %s stay as they were: %s", theme.id, e
            )
            return
        # Past the filter: a sequence of the VM's that a piece cut in two waits in it, whole.
        self._unsent += cursor_colour(theme)
        self._flush()

    def set_font(self, description: str) -> None:
        """As Pango describes it, such as `DejaVu Sans Mono 11`."""
        self._font = qt_font(description)
        self._apply_font()

    def zoom(self, level: float) -> None:
        """Scales the font, 1 for 100 %, as a code tab zooms its page."""
        self._scale = level
        self._apply_font()

    def copy(self) -> None:
        """What is selected, to the clipboard: a rectangle as `_rectangle_text` has it, the rest as
        qtermwidget copies it."""
        text = self._rectangle_text() if self._rectangle else None
        if text is None:
            self._native.copy()
        elif text:
            QGuiApplication.clipboard().setText(text, QClipboard.Mode.Clipboard)

    def paste(self, mode: QClipboard.Mode = QClipboard.Mode.Clipboard) -> None:
        """The clipboard, typed after the keys before it, as TerminalView pastes it: qtermwidget's
        own paste, before 2.5.0, lets the text end bracketed paste early (R_qtermwidget)."""
        text = QGuiApplication.clipboard().text(mode)
        if text:
            self._native.send(paste_text(text, self._modes.bracketed_paste))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Of qtermwidget's display: Ctrl+Shift+C and Ctrl+Shift+V copy and paste, as in
        TerminalView, where qtermwidget would send ^C and ^V; the keys of `own_key` go to the
        program as Horda sends them, through qtermwidget, which writes its pty when it can, so
        that they come after the keys typed before. As in TerminalView, the wheel goes to a program
        that takes the mouse, a touchpad's as whole clicks, where qtermwidget makes each of its
        events one, and else nowhere, where qtermwidget would type arrows into the shell; a middle
        click that doesn't go to the program pastes what is selected, Horda's way. The left
        button's press keeps its keys and the hot spot under it, before qtermwidget activates
        that, and its release follows the address, see `_link`. A press that selects, with Ctrl
        held, gets Alt as well, with which qtermwidget selects a rectangle, and its release ends
        that, see `_end_rectangle`; qtermwidget's own Ctrl alone would copy the lines as one
        (R_qtermwidget). A key, a press, the focus gone or a resize closes the popup; the key
        Escape does nothing else. The pointer is TerminalView's, see `_point`. On a display of
        another scale, the font is made to fit again."""
        if self._passing:
            return False
        if (
            event.type() in (QEvent.Type.DevicePixelRatioChange, QEvent.Type.Show)
            and self._display.devicePixelRatioF() != self._pixel_ratio
        ):
            self._apply_font()
        kind = event.type()
        self._watch_pointer(event)
        closing = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)
        if kind in (*closing, QEvent.Type.KeyPress, QEvent.Type.FocusOut, QEvent.Type.Resize):
            shown = self._popup.isVisible()
            self._popup.dismiss()
            escape = isinstance(event, QKeyEvent) and event.key() == Qt.Key.Key_Escape
            if shown and kind == QEvent.Type.KeyPress and escape:
                return True
        if kind == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            held = event.modifiers() & (SHIFT | ALT | CTRL)
            if held == CTRL | SHIFT and event.key() == Qt.Key.Key_C:
                self.copy()
                return True
            if held == CTRL | SHIFT and event.key() == Qt.Key.Key_V:
                self.paste()
                return True
            own = own_key(event, self._program.extended_keys)
            if own is not None:
                self._native.send(own.decode())
                return True
        elif kind == QEvent.Type.Wheel and isinstance(event, QWheelEvent):
            if self._mouse_to_program(event):
                self._wheel(event)
            return True
        elif isinstance(event, QMouseEvent) and event.button() == Qt.MouseButton.LeftButton:
            if kind == QEvent.Type.MouseButtonPress:
                held = event.modifiers()
                at = event.position().toPoint()
                self._pressed = (held, at, self._native.hot_spot_at(at.x(), at.y()))
                self._activated = None
                self._path = self._path_at(at) if held & SHIFT else None
                if not self._mouse_to_program(event):
                    self._rectangle = False  # qtermwidget lets go of what was selected
                    self._dragging_rectangle = bool(held & CTRL)
                    if held & CTRL:
                        event.setModifiers(held | ALT)
            elif kind == QEvent.Type.MouseButtonRelease:
                rectangle, self._dragging_rectangle = self._dragging_rectangle, False
                self._released(event)
                if rectangle:
                    self._end_rectangle(event)
                    return True
        elif isinstance(event, QMouseEvent) and event.button() == Qt.MouseButton.MiddleButton:
            pressed = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)
            if kind in pressed and not self._mouse_to_program(event):
                self._middle_pasted = True
                self.paste(QClipboard.Mode.Selection)
                return True
            if kind == QEvent.Type.MouseButtonRelease and self._middle_pasted:
                self._middle_pasted = False
                return True
        return False

    def hideEvent(self, event: QHideEvent) -> None:
        self._popup.dismiss()
        super().hideEvent(event)

    def _mouse_to_program(self, event: QMouseEvent | QWheelEvent) -> bool:
        """Whether the program takes the mouse, and Shift isn't held, as in TerminalView."""
        return self._modes.mouse and not event.modifiers() & SHIFT

    def _watch_pointer(self, event: QEvent) -> None:
        """Shows the pointer as `_point` says, again whenever what it depends on may have
        changed: Shift, where the pointer is, what the screen shows under it, and the pointer
        that qtermwidget sets itself."""
        kind = event.type()
        if kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and isinstance(event, QKeyEvent):
            if event.key() == Qt.Key.Key_Shift:
                held = event.modifiers()
                self._point(held | SHIFT if kind == QEvent.Type.KeyPress else held & ~SHIFT)
        elif kind in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease) and isinstance(
            event, QMouseEvent
        ):
            self._pointer = event.position().toPoint()
            self._point(event.modifiers())
        elif kind == QEvent.Type.Leave:
            self._pointer = None
            self._point(Qt.KeyboardModifier.NoModifier)
        elif kind in (QEvent.Type.Paint, QEvent.Type.CursorChange):
            self._point(QGuiApplication.queryKeyboardModifiers())

    def _point(self, held: Qt.KeyboardModifier) -> None:
        """The pointer, as TerminalView shows it: a hand while no button is down over a link that
        a program set, or an address or a path while Shift is held, where a click acts on it; an
        arrow where a click goes to the program, as it takes the mouse and Shift isn't held; else an
        I-beam, where a drag selects. qtermwidget shows no hand, and an arrow or an I-beam as the
        program takes the mouse or lets it go, which this sets again (R_qtermwidget)."""
        at = self._pointer
        kind = None
        if at is not None and QGuiApplication.mouseButtons() == Qt.MouseButton.NoButton:
            if self._native.knows_hot_spots:
                spot = self._native.hot_spot_at(at.x(), at.y())
                kind = spot.kind if spot is not None else None
            elif self._native.hot_spot_there(at.x(), at.y()):
                kind = "address"  # a qtermwidget without the links that programs set
            if kind is None and held & SHIFT and self._path_at(at) is not None:
                kind = "path"
        if kind == "link" or (kind is not None and held & SHIFT):
            shape = Qt.CursorShape.PointingHandCursor
        elif self._modes.mouse and not held & SHIFT:
            shape = Qt.CursorShape.ArrowCursor
        else:
            shape = Qt.CursorShape.IBeamCursor
        if self._display.cursor().shape() != shape:
            self._display.setCursor(shape)

    def _wheel(self, event: QWheelEvent) -> None:
        """As TerminalView's wheelEvent, see WheelClicks."""
        clicks = self._wheel_clicks(event, QFontMetricsF(self._scaled()).height())
        for _ in range(abs(clicks)):
            click = QWheelEvent(
                event.position(),
                event.globalPosition(),
                QPoint(),
                QPoint(0, 120 if clicks > 0 else -120),
                event.buttons(),
                event.modifiers(),
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            self._passing = True
            try:
                QGuiApplication.sendEvent(self._display, click)
            finally:
                self._passing = False

    def _scaled(self) -> QFont:
        font = QFont(self._font)
        font.setPointSizeF(self._font.pointSizeF() * self._scale)
        return font

    def _apply_font(self) -> None:
        """qtermwidget measures its cells by the font that `set_font` gives it, and draws with its
        display's, which is then made to fit them, see `fitted`."""
        self._native.set_font(self._scaled())
        measured = self._display.font()
        metrics = QFontMetrics(measured)
        width = round(metrics.horizontalAdvance(_REPCHAR) / len(_REPCHAR))
        self._cell = max(width, 1), metrics.height()
        self._pixel_ratio = self._display.devicePixelRatioF()
        self._display.setFont(fitted(measured, self._cell[0], self._pixel_ratio))

    def _size(self) -> tuple[int, int]:
        """Columns and lines, as qtermwidget gave its pty."""
        packed = fcntl.ioctl(self._fd, termios.TIOCGWINSZ, b"\0" * 8)
        lines, columns, _, _ = struct.unpack("HHHH", packed)
        return max(columns, 2), max(lines, 1)

    def _fit(self, *_: int) -> None:
        """The program's pty, the size of qtermwidget's, which tells the program."""
        if shiboken6.isValid(self) and not self._native.gone:
            columns, lines = self._size()
            self._program.resize(columns, lines, self.width(), self.height())

    def _printed(self, data: bytes) -> None:
        """What the program printed, the VM's: into qtermwidget's pty, and its title, if it set
        one, to `titled`, as plain text (D_terminal_escapes). qtermwidget ignores OSC 7501, which
        Horda reads."""
        title = self._titles(data)
        self._statuses(data)
        self._draw(data)
        if title is not None:
            self._set_title(title)

    def _draw(self, data: bytes, line: bool = True) -> None:
        """What the program printed, or Horda's own text, into qtermwidget's pty, with xterm's
        window operations made nothing, see WindowOpsFilter; the modes read from it."""
        if self._stopped or self._native.gone:
            return
        passed = self._window_ops(data)
        if not passed:
            return
        self._modes(passed)
        self._unsent += passed
        if line:
            self._at_line_start = passed.endswith(b"\n")
        self._flush()

    def _flush(self) -> None:
        """As much as qtermwidget's pty takes; while it takes no more, the program waits."""
        if self._stopped or self._native.gone:
            return
        while self._unsent:
            try:
                sent = os.write(self._fd, self._unsent)
            except BlockingIOError:
                self._writable.setEnabled(True)
                self._program.pause(True)
                return
            except OSError as e:
                logging.getLogger(__name__).warning("what the program printed is lost: %s", e)
                self._unsent.clear()
                break
            del self._unsent[:sent]
        self._writable.setEnabled(False)
        self._program.pause(False)

    def _read_keys(self) -> None:
        """The keys, the mouse and the answers that qtermwidget sends the program."""
        if self._stopped or self._native.gone:
            return
        try:
            while data := os.read(self._fd, 65536):
                self._program.write(data)
        except BlockingIOError:
            pass
        except OSError as e:
            logging.getLogger(__name__).warning("keys lost: %s", e)

    def _set_title(self, title: str) -> None:
        title = plain_title(title)
        if title != self._title:
            self._title = title
            if not self._stopped and shiboken6.isValid(self):
                self.titled.emit(title)

    def _exited(self, status: int) -> None:
        if not self._stopped and shiboken6.isValid(self):
            self._set_title("")  # the program's, which is gone
            self._statuses.ended()
            self.exited.emit(status)

    def _unless_stopped(self, signal: SignalInstance) -> Callable[..., None]:
        """Emits `signal` with what it is called with, unless the tab is closing, see `stop`, or
        Qt deleted the widget meanwhile."""

        def emit(*args: object) -> None:
            if not self._stopped and shiboken6.isValid(self):
                signal.emit(*args)

        return emit

    def _link(self, url: QUrl, from_menu: bool) -> None:
        """qtermwidget hands on every link and address clicked, as it handles the press, and the
        press goes on to the program that takes the mouse as well; Horda acts on it at the
        release, if that comes on the same hot spot, as in TerminalView: a press may become a drag
        (D_terminal_links). A qtermwidget that can't say which hot spot is under the pointer, and
        has no links that programs set, follows an address clicked with Shift at the press."""
        if from_menu or self._pressed is None or not shiboken6.isValid(self):
            return
        address = url.toString()
        if url.scheme() == "file":  # its name as it was written, for links.file_path to read
            address = url.toEncoded().toStdString()
        if self._native.knows_hot_spots:
            self._activated = address
        elif self._pressed[0] & SHIFT:
            self.followed.emit(address)

    def _released(self, event: QMouseEvent) -> None:
        """The left button let go on the hot spot that its press activated, see `_link`, not
        after a drag, which selects, also from a link: an address clicked with Shift is followed;
        a link that a program set, clicked with Shift, whose text is its very address, too, unless
        that is funny; the popup spells out any other link's address, or says what is funny about
        it (D_terminal_links). A path goes to `pointed`, see `_path_at`, and a link that a program
        set to a file is followed with Shift whatever its text says (D_open_paths). Shift as the
        press had it, which `eventFilter` kept: on Wayland, `queryKeyboardModifiers` may say none
        while it is held (R_headless_keys)."""
        pressed, activated, path = self._pressed, self._activated, self._path
        self._pressed = self._activated = self._path = None
        if pressed is None:
            return
        held, pressed_at, spot = pressed
        at = event.position().toPoint()
        if (at - pressed_at).manhattanLength() >= QApplication.startDragDistance():
            return
        if path is not None:
            if self._path_at(at) == path:
                self.pointed.emit(path.paths)
            return
        if activated is None or spot is None or self._native.hot_spot_at(at.x(), at.y()) != spot:
            return
        if spot.kind == "address":
            if held & SHIFT:
                self.followed.emit(activated)
            return
        funny = links.judge(activated).funny is not None
        file = links.file_path(activated) is not None
        if held & SHIFT and not funny and (file or self._shown(spot) == activated):
            self.followed.emit(activated)
        else:
            self._popup.ask(activated, at, self.cell_height)

    def _end_rectangle(self, event: QMouseEvent) -> None:
        """The release that ends a rectangle, to qtermwidget, which puts its own text of it in the
        primary selection; then Horda's in its place, see `_rectangle_text`."""
        self._passing = True
        try:
            QGuiApplication.sendEvent(self._display, event)
        finally:
            self._passing = False
        event.accept()
        self._rectangle = True
        text = self._rectangle_text()
        if text:
            QGuiApplication.clipboard().setText(text, QClipboard.Mode.Selection)

    def _rectangle_text(self) -> str | None:
        """The text of the rectangle that is selected, see rectangle_text, from the cells that the
        screen shows: qtermwidget's own copy keeps the spaces at the lines' ends, and runs a line
        that wrapped on into the next (R_qtermwidget). None where no more than a cell is selected,
        or where qtermwidget doesn't say for sure what its cells show, see QTermWidget.rows: there
        qtermwidget's copy is what there is."""
        corners = self._native.selected()
        rows = self._native.rows()
        if corners is None or rows is None:
            return None
        (top, left), (bottom, right) = corners
        return rectangle_text(row[left : right + 1] for row in rows[top : bottom + 1])

    def _path_at(self, at: QPoint) -> Link | None:
        """The path of a file that the screen shows at this point of qtermwidget's display, where
        qtermwidget found nothing to click itself; none where it doesn't say for sure what its
        cells show, see QTermWidget.rows."""
        if self._native.hot_spot_there(at.x(), at.y()):
            return None
        column = int((at.x() - MARGIN) // self.cell_width)
        line = (at.y() - MARGIN) // self.cell_height
        rows = self._native.rows()
        if rows is None or not (0 <= line < len(rows) and 0 <= column < len(rows[line])):
            return None
        return links.path_at(lambda y: rows[y], len(rows), column, line)

    def _shown(self, spot: HotSpot) -> str | None:
        """The text of the hot spot's cells, without the spaces around it; None where qtermwidget
        doesn't say for sure what its cells show, see QTermWidget.rows."""
        rows = self._native.rows()
        if rows is None or spot.end_line >= len(rows):
            return None
        text = ""
        for line in range(spot.line, spot.end_line + 1):
            start = spot.column if line == spot.line else 0
            end = spot.end_column if line == spot.end_line else len(rows[line])
            text += "".join(rows[line][start:end])
        return text.strip()
