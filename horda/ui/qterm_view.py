"""A terminal in the window, which qtermwidget draws, see D_qtermwidget."""

import fcntl
import hashlib
import logging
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
    QRect,
    QSocketNotifier,
    Qt,
    QUrl,
    Signal,
    SignalInstance,
)
from PySide6.QtGui import (
    QClipboard,
    QColor,
    QEnterEvent,
    QFont,
    QFontInfo,
    QFontMetrics,
    QFontMetricsF,
    QGuiApplication,
    QHideEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from horda import links, themes
from horda.herdr import DETACH_KEY
from horda.links import Link
from horda.terminal import (
    ModeReader,
    PaintFilter,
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
from horda.ui import block_font
from horda.ui.block_font import Cell
from horda.ui.link_popup import LinkPopup
from horda.ui.qtermwidget import HotSpot, QTermWidget
from horda.ui.terminal_font import describe_font, qt_font
from horda.ui.terminal_input import ALT, CTRL, SHIFT, WheelClicks, own_key, paste_text

MARGIN = 1
"""How far qtermwidget's cells are from its display's edges, in pixels."""

_REPCHAR = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefgjijklmnopqrstuvwxyz0123456789./+@"
"""What qtermwidget measures a column's width by, `TerminalDisplay::fontChange`'s, typo and all."""


OVERLAP = 0.75
"""How far a block goes past its cell, in the display's pixels: the least that leaves no line
between two of them at any scale, with subpixels smoothed or not (R_qtermwidget)."""


def fitted(font: QFont, cell_width: int, pixel_ratio: float) -> QFont:
    """The font as qtermwidget is to draw it, in cells as big as it measured them with `font`. It
    hints a font fully, which rounds each letter's advance to whole pixels, in bold other than in
    regular in Noto Sans Mono, Fedora's `Monospace`, so that a run of text ends pixels away from its
    cells for each letter (R_qtermwidget): so it is hinted in height alone, and spaced to be as wide
    as the cells. The block characters come from a font made for these cells, see D_block_font."""
    metrics = QFontMetrics(font)
    fits = QFont(font)
    fits.setHintingPreference(QFont.HintingPreference.PreferVerticalHinting)
    advance = QFontMetricsF(fits).horizontalAdvance(_REPCHAR) / len(_REPCHAR)
    fits.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, cell_width - advance)
    size, overlap = QFontInfo(font).pixelSize(), OVERLAP / pixel_ratio
    blocks = block_font.family(
        Cell(cell_width, metrics.height(), metrics.ascent(), size, advance, overlap)
    )
    if blocks is None:
        logging.getLogger(__name__).warning("Qt doesn't take the font of the block characters")
    else:
        fits.setFamilies([blocks, *font.families()])
    return fits


WHEEL_LINES = 5
"""How far a click of the wheel scrolls the terminal's own history: as far as tmux's, see
R_tmux_scrolling."""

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
    OSC 12. Without a colour, for a theme that names none, the cursor has that of the text again
    (R_qtermwidget)."""
    return b"\x1b]12;%s\x07" % (theme.cursor or "").encode()


class QTermView(QWidget):
    """A program in a terminal that qtermwidget draws, in the theme's colours and a monospace font,
    the size of the widget. The program is started by `start`; `exited` tells of its end, with its
    status as waitpid() gives it, `rang` that it rang the bell, and `titled` of the title that it
    set. What it prints is the VM's, see horda.terminal.

    The program runs in a pty of Horda's own, a `Program`; qtermwidget's pty runs nothing. What the
    program prints goes into qtermwidget's pty, and the keys and answers that qtermwidget writes
    there come out to the program: so Horda sees every byte, reads the title and what the program
    says it does out of them itself, makes xterm's window operations nothing, reads the modes that a
    paste, the wheel and a middle click depend on, and lets the program wait while qtermwidget
    can't take more. The program ends with qtermwidget's widget, however that goes.

    The mouse goes to the program when it asks for it, as tmux does; with Shift held, it selects
    instead, which Ctrl+Shift+C copies, and Ctrl+Shift+V pastes: Horda pastes, not qtermwidget, and
    nothing dropped is typed (D_qtermwidget). A drag with Ctrl as well as Shift selects a
    rectangle, qtermwidget's, whose text is Horda's, see `_rectangle_text` (D_rectangle_copy).
    With no `history`, there is no scrollback of its own: tmux keeps what scrolled off, see
    D_terminal_tmux.

    With one, of so many lines, the program is herdr-core, which passes on what the program in the
    terminal prints, and which leaves all else to the terminal, see D_herdr_core. The wheel, unless
    the program takes the mouse, and Shift with the page keys scroll back, unless it draws on a
    screen of its own; the mouse selects without Shift; and the key that would detach it is never
    sent, typed or pasted.

    A click with Shift on a web address that the screen shows gives it to `followed`. One on a link
    that a program set behind its text, OSC 8, with no key held, does so too where that text is its
    very address, and else spells the address out in a LinkPopup first, whose Open button gives it
    to `followed`, see `_released`; where qtermwidget can't say which hot spot is one, it has none
    (D_terminal_links). The path of a file, which qtermwidget doesn't look for, Horda finds in the
    text itself, see `_path_at`, and what it may read as goes to `pointed`; Horda underlines it too,
    see `_paint_underlined` (D_open_paths).

    Raises RuntimeError if qtermwidget can't draw here, saying why as the user reads it.
    """

    exited = Signal(int)
    rang = Signal()
    titled = Signal(str)
    followed = Signal(str)
    pointed = Signal(object)
    """The texts that a path clicked may read as, a tuple, see links.path_at."""
    dropped = Signal()
    """The program reads nothing, and keys typed to it were dropped, see horda.terminal.Program."""
    reported = Signal(object)
    """What the program in tmux's pane says it does, a Status, or None, see StatusReader."""
    outdated = Signal()
    """tmux passes on nothing of what that program says, see StatusReader."""

    def __init__(self, history: int = 0) -> None:
        super().__init__()
        self._scrolls = history > 0
        """Whether the terminal keeps what scrolled off, rather than tmux."""
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._native = QTermWidget()
        native = self._native
        native.set_history_size(history)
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
        self._paints = PaintFilter()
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
        """An event on its way to qtermwidget, which it takes as it is: a wheel's click, the release
        that ends a rectangle, see `_end_rectangle`, or a paint, see `_paint_underlined`."""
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
        self._underlined: QRect | None = None
        """The cells of the path under the pointer, on its line, while Shift is held."""
        self._display.installEventFilter(self)
        self._point(Qt.KeyboardModifier.NoModifier)
        dropped = self._unless_stopped(self.dropped)
        self._program = Program(columns, lines, self._printed, self._exited, dropped)
        reported, outdated = (
            self._unless_stopped(self.reported),
            # herdr-core passes it on without asking.
            (lambda: None) if self._scrolls else self._unless_stopped(self.outdated),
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
        """What the program last set as the terminal's title, `OSC 0` or `OSC 2`, as one line of
        plain text: the VM's words, see D_terminal_escapes. Empty if none, and once the program
        ended or the terminal was reset."""
        return self._title

    @property
    def status(self) -> Status | None:
        """What the program in tmux's pane said it does, see StatusReader."""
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
        """What the terminal shows, a line each, without the spaces at their ends."""
        rows = self._native.rows(self._rectangle) if self._scrolls else None
        if rows is not None:
            lines = ["".join(row).rstrip() for row in rows]
        else:  # with a history, only while text is selected, and then that comes before the screen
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
        """Turns off what the program switched on, as a lost connection leaves it, see RESET: a
        hidden cursor, the mouse sent to tmux, the title. What the screen shows stays, as VTE's
        reset keeps it."""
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
        """The clipboard, typed after the keys before it, see paste_text: qtermwidget's own paste,
        before 2.5.0, lets the text end bracketed paste early (R_qtermwidget)."""
        text = QGuiApplication.clipboard().text(mode)
        if text:
            self._native.send(paste_text(text, self._modes.bracketed_paste))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Of qtermwidget's display: Ctrl+Shift+C and Ctrl+Shift+V copy and paste, where qtermwidget
        would send ^C and ^V; the keys of `own_key` go to the program as Horda sends them, through
        qtermwidget, which writes its pty when it can, so that they come after the keys typed
        before. The wheel goes to a program that takes the mouse, a touchpad's as whole clicks,
        where qtermwidget makes each of its events one, and else nowhere, where qtermwidget would
        type arrows into the shell; a middle click that doesn't go to the program pastes what is
        selected, Horda's way. The left button's press keeps its keys and the hot spot under it,
        before qtermwidget activates that, and its release follows the address, see `_link`. A press
        that selects, with Ctrl held, gets Alt as well, with which qtermwidget selects a rectangle,
        and its release ends that, see `_end_rectangle`; qtermwidget's own Ctrl alone would copy the
        lines as one (R_qtermwidget). A key, a press, the focus gone or a resize closes the popup;
        the key Escape does nothing else. For the pointer, see `_point`. On a display of another
        scale, the font is made to fit again."""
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
        if isinstance(event, QPaintEvent) and self._underlined is not None:
            self._paint_underlined(event, self._underlined)
            return True
        if kind == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            held = event.modifiers() & (SHIFT | ALT | CTRL)
            if held == CTRL | SHIFT and event.key() == Qt.Key.Key_C:
                self.copy()
                return True
            if held == CTRL | SHIFT and event.key() == Qt.Key.Key_V:
                self.paste()
                return True
            if self._scrolls and held == SHIFT and not self._modes.own_screen:
                page = self._native.screen_size()[1]
                if event.key() in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
                    self._native.scroll(page if event.key() == Qt.Key.Key_PageUp else -page)
                    return True
            # herdr-core reads no key itself; a program in it that asks for tmux's version may.
            own = own_key(event, self._program.extended_keys and not self._scrolls)
            if own is not None:
                self._native.send(own.decode())
                return True
        elif kind == QEvent.Type.Wheel and isinstance(event, QWheelEvent):
            if self._mouse_to_program(event):
                self._wheel(event)
            elif self._scrolls and not self._modes.own_screen:
                self._native.scroll(self._clicks(event) * WHEEL_LINES)
            return True
        elif isinstance(event, QMouseEvent) and event.button() == Qt.MouseButton.LeftButton:
            if kind == QEvent.Type.MouseButtonPress:
                held = event.modifiers()
                at = event.position().toPoint()
                self._pressed = (held, at, self._native.hot_spot_at(at.x(), at.y()))
                if self._scrolls and not self._modes.mouse:
                    self._let_go(at)
                self._activated = None
                self._path = self._path_at(at) if held & SHIFT else None
                if not self._mouse_to_program(event):
                    self._rectangle = False  # qtermwidget lets go of what was selected
                    self._dragging_rectangle = bool(held & CTRL)
                    if self._scrolls and not self._modes.mouse:
                        held &= ~SHIFT  # which would go on from what was selected before
                    event.setModifiers(held | ALT if held & CTRL else held)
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
        """Whether the program takes the mouse, and Shift isn't held."""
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
        elif isinstance(event, QEnterEvent):  # also as a popup under it closes, with no move
            self._pointer = event.position().toPoint()
            self._point(QGuiApplication.queryKeyboardModifiers())
        elif kind == QEvent.Type.Leave:
            self._pointer = None
            self._point(Qt.KeyboardModifier.NoModifier)
        elif kind in (QEvent.Type.Paint, QEvent.Type.CursorChange):
            self._point(QGuiApplication.queryKeyboardModifiers())

    def _point(self, held: Qt.KeyboardModifier) -> None:
        """Shows the pointer that says what a click does: a hand while no button is down over a link
        that a program set, or an address or a path while Shift is held, where a click acts on it;
        an arrow where a click goes to the program, as it takes the mouse and Shift isn't held; else
        an I-beam, where a drag selects. qtermwidget shows no hand, and an arrow or an I-beam as the
        program takes the mouse or lets it go, which this sets again (R_qtermwidget). Such a path is
        underlined as well, as qtermwidget underlines a link and an address."""
        at = self._pointer
        kind = path = None
        if at is not None and QGuiApplication.mouseButtons() == Qt.MouseButton.NoButton:
            spot = self._native.hot_spot_at(at.x(), at.y())
            kind = spot.kind if spot is not None else None
            if kind is None and held & SHIFT:
                path = self._path_at(at)
                kind = "path" if path is not None else None
        self._underline(None if path is None or at is None else self._cells_of(path, at))
        if kind == "link" or (kind is not None and held & SHIFT):
            shape = Qt.CursorShape.PointingHandCursor
        elif self._modes.mouse and not held & SHIFT:
            shape = Qt.CursorShape.ArrowCursor
        else:
            shape = Qt.CursorShape.IBeamCursor
        if self._display.cursor().shape() != shape:
            self._display.setCursor(shape)

    def _cells_of(self, path: Link, at: QPoint) -> QRect | None:
        """The cells of the path on the line at this point of qtermwidget's display. Not those on
        other lines: whether the path goes on there only the VM knows, see links.path_at, and it
        would take in the first word of a sentence that goes on below a path."""
        width, height = self.cell_width, self.cell_height
        for line, start, end in path.spans:
            if line == (at.y() - MARGIN) // height:
                left, right = (MARGIN + round(column * width) for column in (start, end))
                return QRect(left, MARGIN + line * height, right - left, height)
        return None

    def _underline(self, cells: QRect | None) -> None:
        """Has these cells underlined, and no others."""
        if cells == self._underlined:
            return
        before, self._underlined = self._underlined, cells
        for changed in (before, cells):
            if changed is not None:
                self._display.update(changed)

    def _paint_underlined(self, event: QPaintEvent, cells: QRect) -> None:
        """qtermwidget paints, and then Horda the line under the path, where qtermwidget has that of
        an address: by the first font's metrics, see block_font.UNDERLINE."""
        self._passing = True
        try:
            QGuiApplication.sendEvent(self._display, event)
        finally:
            self._passing = False
        metrics = QFontMetrics(self._display.font())
        line = cells.bottom() - metrics.descent() + metrics.underlinePos()
        painter = QPainter(self._display)
        painter.setPen(QColor(self._theme.foreground))
        painter.drawLine(cells.left(), line, cells.right() - 1, line)
        painter.end()

    def _wheel(self, event: QWheelEvent) -> None:
        """To the program, as whole clicks of the wheel."""
        clicks = self._clicks(event)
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

    def _clicks(self, event: QWheelEvent) -> int:
        """See WheelClicks."""
        return self._wheel_clicks(event, QFontMetricsF(self._scaled()).height())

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
        if self._scrolls:
            passed = self._paints(passed)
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
                if self._scrolls:
                    data = data.replace(DETACH_KEY, b"")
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
        release, if that comes on the same hot spot: a press may become a drag
        (D_terminal_links)."""
        if from_menu or self._pressed is None or not shiboken6.isValid(self):
            return
        address = url.toString()
        if url.scheme() == "file":  # its name as it was written, for links.file_path to read
            address = url.toEncoded().toStdString()
        self._activated = address

    def _released(self, event: QMouseEvent) -> None:
        """The left button let go on the hot spot that its press activated, see `_link`, not
        after a drag, which selects, also from a link: an address clicked with Shift is followed;
        a link that a program set, whose text is its very address, too, with Shift or without,
        unless that is funny; the popup spells out any other link's address, or says what is funny
        about it (D_terminal_links). A path goes to `pointed`, see `_path_at`, and a link that a
        program set to a file is followed with Shift alone, whatever its text says (D_open_paths).
        A double click follows a link once: its second press sets no `_pressed`. Shift as the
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
        if links.file_path(activated) is not None:
            follows = bool(held & SHIFT)
        else:
            follows = self._shown(spot) == activated
        if follows and not funny:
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
        if corners is None:
            return None
        (top, left), (bottom, right) = corners
        rows = self._native.cells(top, bottom, rectangle=True)
        if rows is None:
            return None
        return rectangle_text(row[left : right + 1] for row in rows)

    def _path_at(self, at: QPoint) -> Link | None:
        """The path of a file that the screen shows at this point of qtermwidget's display, where
        qtermwidget found nothing to click itself; none where it doesn't say for sure what its
        cells show, see QTermWidget.rows."""
        if self._native.hot_spot_there(at.x(), at.y()):
            return None
        column = int((at.x() - MARGIN) // self.cell_width)
        line = (at.y() - MARGIN) // self.cell_height
        rows = self._native.rows(self._rectangle)
        if rows is None or not (0 <= line < len(rows) and 0 <= column < len(rows[line])):
            return None
        return links.path_at(lambda y: rows[y], len(rows), column, line)

    def _let_go(self, at: QPoint) -> None:
        """Lets go of what is selected, unless this point of qtermwidget's display is in it: a press
        there does so in any case, but only later, and until then the terminal can't say what it
        shows, see QTermWidget.cells."""
        selected = self._native.selected()
        if selected is None:
            return
        (top, left), (bottom, right) = selected
        line = (at.y() - MARGIN) // self.cell_height + self._native.top
        column = int((at.x() - MARGIN) // self.cell_width)
        inside = (top, left) <= (line, column) <= (bottom, right)
        if self._rectangle:
            inside = top <= line <= bottom and left <= column <= right
        if not inside:
            self._native.let_go()

    def _shown(self, spot: HotSpot) -> str | None:
        """The text of the hot spot's cells, without the spaces around it; None where qtermwidget
        doesn't say for sure what its cells show, see QTermWidget.rows."""
        rows = self._native.rows(self._rectangle)
        if rows is None or spot.end_line >= len(rows):
            return None
        text = ""
        for line in range(spot.line, spot.end_line + 1):
            start = spot.column if line == spot.line else 0
            end = spot.end_column if line == spot.end_line else len(rows[line])
            text += "".join(rows[line][start:end])
        return text.strip()
