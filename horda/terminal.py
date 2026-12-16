"""A program in a terminal of Horda's own, without the window: the pseudo-terminal it runs in,
`Program`, and the screen that what it prints draws, cell by cell, through pyte, `Terminal`. How
that screen is painted, and how keys and the mouse become bytes, is horda.ui.terminal_view's;
qtermwidget, which draws in C++ what a `Program` prints, is horda.ui.qterm_view's.

What the program prints is the VM's. It moves the cursor, colours the cells, rings the bell and
tells the window its title, and that is all: pyte has no clipboard, no links and no pictures, and
what it answers goes back to the program alone. See D_terminal_escapes, D_bell and R_pyte.
"""

import codecs
import fcntl
import logging
import os
import re
import signal
import struct
import termios
import unicodedata
from collections.abc import Callable

import pyte
from gi.repository import GLib, GLibUnix
from pyte import modes

TERM = "xterm-256color"
"""What the terminal says it is, as VTE does: a name that every VM's terminfo knows."""

PIECE = 16384
"""How much is read and drawn at a time: about 10 ms of pyte's work (R_pyte), so that the window
stays quick while a program prints without end. The rest waits for the main loop's next turn."""

MOST_HELD = 256
"""How long a sequence cut off at the end of a piece may grow while it waits for the rest."""

TITLE_LENGTH = 200
"""How much of a title is kept, in characters: a tooltip shows it whole."""

_HIDDEN = ("Cc", "Cf")
"""What a title loses: controls, and the marks that turn text around or hide it, such as U+202E,
which would make it read as other than it is."""

COLOURS = ("black", "red", "green", "brown", "blue", "magenta", "cyan", "white")
"""pyte's names of the 8 colours that SGR 30 to 37 give, `brown` for yellow. The bright ones, SGR
90 to 97, are `bright` and the name: see `_Screen.select_graphic_rendition`."""

_START = re.compile(r"[\x1b\x90\x98\x9b\x9e\x9f]")
"""Where a sequence may start: ESC, or a C1 control that starts a control sequence or a string."""
_CSI = re.compile(r"(?:\x1b\[|\x9b)([0-?]*)([ -/]*)[@-~]")
"""A whole control sequence: its parameter bytes, its intermediate bytes, its final byte."""
_STRING = re.compile(r"\x1b[PX^_]|[\x90\x98\x9e\x9f]")
"""The start of a DCS, SOS, PM or APC string, which runs to the string terminator."""
_TERMINATOR = re.compile(r"\x1b\\|\x9c")
_UNFINISHED = re.compile(r"(?:\x1b\[?|\x9b)[0-?]*[ -/]*")
"""A control sequence that a piece of output ends before its final byte."""
_READ_RIGHT = re.compile(r"\??[0-9;]*")
"""The parameters that pyte reads right: numbers, private or not."""


MOST_TITLE_BYTES = 4096
"""How long a title that a piece of output ends in the middle of may grow while it waits for the
rest, in bytes; a longer one is never seen."""

_TITLE = re.compile(rb"\x1b\][02];([^\x07\x1b]*)(?:\x07|\x1b\\)")
"""`OSC 0` or `OSC 2`, a title, ended by BEL or ST."""
_UNFINISHED_TITLE = re.compile(rb"\x1b\](?:[02](?:;[^\x07\x1b]*\x1b?)?)?")
"""What a piece of output may end in before the end of a title."""


def plain_title(title: str) -> str:
    """A title as a program set it, cut to TITLE_LENGTH, without what _HIDDEN names, and with its
    words one space apart, also where a tab or a line end was: one line, which reads as it is."""
    cut = title[:TITLE_LENGTH]
    kept = "".join(c for c in cut if c.isspace() or unicodedata.category(c) not in _HIDDEN)
    return " ".join(kept.split())


class TitleReader:
    """Reads the titles that a program sets, `OSC 0` and `OSC 2`, out of what it prints, a piece
    at a time, for a terminal that draws in C++ and keeps the title to itself, see
    horda.ui.qterm_view. A title that a piece ends in the middle of waits for the next piece."""

    def __init__(self) -> None:
        self._held = b""

    def __call__(self, data: bytes) -> str | None:
        """The last title that `data` set, as the program wrote it; None if it set none."""
        text, self._held = self._held + data, b""
        if b"\x1b]" not in text:
            if text.endswith(b"\x1b"):
                self._held = b"\x1b"
            return None
        title, end = None, 0
        for match in _TITLE.finditer(text):
            title, end = match.group(1).decode("utf-8", "replace"), match.end()
        at = text.rfind(b"\x1b]", end)
        if at >= 0 and len(text) - at <= MOST_TITLE_BYTES and _UNFINISHED_TITLE.fullmatch(text, at):
            self._held = text[at:]
        elif text.endswith(b"\x1b"):
            self._held = b"\x1b"
        return title


class Program:
    """A program in a pseudo-terminal of `columns` by `lines`, read on the main loop. What it
    prints goes to `on_output`, a piece at a time; its end to `on_exit`, after what it printed
    last, with its status as waitpid() gives it. It draws nothing: a terminal does, with what it
    printed.

    Keys written before the program starts wait in a pty made for them, see `hold_keys`; without
    one, as VTE does, they are lost.
    """

    def __init__(
        self,
        columns: int,
        lines: int,
        on_output: Callable[[bytes], None],
        on_exit: Callable[[int], None],
    ) -> None:
        self._on_output = on_output
        self._on_exit = on_exit
        self._pty: _Pty | None = None
        self._pid: int | None = None
        self._size = (columns, lines, 0, 0)
        """Columns, lines, and the width and height in pixels, as the pty gets them."""
        self._paused = False

    @property
    def running(self) -> bool:
        return self._pid is not None

    def hold_keys(self) -> None:
        """Makes the pty that the program will run in now, so that keys typed meanwhile wait
        there, unechoed, as the program shows them once it reads them (R_vte). Raises OSError."""
        if self._pty is None:
            self._pty = _Pty(self._size, self._readable, quiet=True)
            self._pty.pause(self._paused)

    def drop_keys(self) -> None:
        """Throws away the pty that holds keys typed ahead, with them, unless a program runs in
        it: the next program runs in a pty of its own."""
        if self._pty is not None and self._pid is None:
            self._pty.close()
            self._pty = None

    def start(self, argv: list[str]) -> None:
        """Runs `argv`, found on the PATH, in the pty that holds the keys typed ahead, or in a new
        one. Raises OSError if it can't."""
        assert self._pid is None
        if self._pty is None:
            self._pty = _Pty(self._size, self._readable)
            self._pty.pause(self._paused)
        pty = self._pty
        try:
            self._pid = pty.spawn(argv)
        except OSError:
            pty.close()
            self._pty = None
            raise
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, self._pid, self._ended, pty)

    def write(self, data: bytes) -> None:
        """Types `data` to the program; dropped if no pty is there for it."""
        if self._pty is not None:
            self._pty.write(data)

    def resize(self, columns: int, lines: int, width: int, height: int) -> None:
        """The pty's size, which tells the program."""
        self._size = (columns, lines, width, height)
        if self._pty is not None:
            self._pty.resize(self._size)

    def pause(self, paused: bool) -> None:
        """Whether what the program prints waits, while a terminal can't take more: in the pty,
        and the program with it, as a slow terminal makes it wait."""
        self._paused = paused
        if self._pty is not None:
            self._pty.pause(paused)

    def hang_up(self) -> None:
        """Ends the program as a lost terminal does: SIGHUP. `on_exit` tells of its end."""
        if self._pid is not None:
            try:
                os.kill(self._pid, signal.SIGHUP)
            except ProcessLookupError:
                logging.getLogger(__name__).debug("%d ended already", self._pid)

    def close(self) -> None:
        """Hangs up, and never calls back again."""
        self.hang_up()
        self._pid = None
        if self._pty is not None:
            self._pty.close()
            self._pty = None

    def _readable(self) -> bool:
        """Hands on a piece of what the program printed; False once the pty has no more."""
        if self._pty is None:
            return False
        data = self._pty.read()
        if data:
            self._on_output(data)
        return data is not None

    def _ended(self, pid: int, status: int, pty: "_Pty") -> None:
        if pty is not self._pty or pid != self._pid:
            return  # closed, and maybe started again, meanwhile
        while (data := pty.read()) is not None and data:
            self._on_output(data)
        pty.close()
        self._pty = None
        self._pid = None
        self._on_exit(status)


class Terminal:
    """A screen of `columns` by `lines`, and a program in a pseudo-terminal of that size, a
    `Program`.

    `on_drawn` is called once what the program printed changed the screen: `screen.dirty` says
    which lines. `on_bell` is called after it if the program rang the bell, BEL on its own, once
    however often it rang. `on_exit` is called once the program ended, after what it printed last
    is drawn, with its status as waitpid() gives it. `on_titled` is called with `title` once it
    changed. Every callback is on the main loop, GLib's, which is Qt's too.
    """

    def __init__(
        self,
        columns: int,
        lines: int,
        on_drawn: Callable[[], None],
        on_exit: Callable[[int], None],
        on_bell: Callable[[], None] | None = None,
        on_titled: Callable[[str], None] | None = None,
    ) -> None:
        self.screen = _Screen(columns, lines, self._answer, self._titled)
        self._stream = _Stream(self.screen)
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._filter = _Filter()
        self._program = Program(columns, lines, self._draw, self._exited)
        self._on_drawn = on_drawn
        self._on_exit = on_exit
        self._on_bell = on_bell
        self._on_titled = on_titled
        self._title = ""

    @property
    def running(self) -> bool:
        return self._program.running

    @property
    def title(self) -> str:
        """What the program last set as the terminal's title, `OSC 0` or `OSC 2`, as one line of
        plain text: the VM's words, see D_terminal_escapes. Empty if none, and once the program
        ended or the terminal was reset."""
        return self._title

    def private_mode(self, number: int) -> bool:
        """Whether the program switched on the private mode `CSI ? number h`, such as 1000 for the
        mouse or 2004 for bracketed paste."""
        return (number << 5) in self.screen.mode

    def hold_keys(self) -> None:
        """See Program.hold_keys."""
        self._program.hold_keys()

    def drop_keys(self) -> None:
        """See Program.drop_keys."""
        self._program.drop_keys()

    def start(self, argv: list[str]) -> None:
        """See Program.start."""
        self._program.start(argv)

    def write(self, data: bytes) -> None:
        """Types `data` to the program; dropped if no pty is there for it."""
        self._program.write(data)

    def feed(self, data: bytes) -> None:
        """Draws Horda's own text, never a VM's, as if the program had printed it."""
        self._draw(data)

    def resize(self, columns: int, lines: int, width: int, height: int) -> None:
        """The screen, and the pty, which tells the program."""
        self.screen.resize(lines, columns)
        self._program.resize(columns, lines, width, height)

    def reset(self) -> None:
        """Turns off what the program switched on, as a lost connection leaves it: a hidden
        cursor, the mouse sent to tmux, the title. What the screen shows stays, as VTE's reset
        keeps it."""
        self.screen.soft_reset()
        self._stream = _Stream(self.screen)
        self._decoder.reset()
        self._filter = _Filter()
        self._titled("")

    def hang_up(self) -> None:
        """See Program.hang_up."""
        self._program.hang_up()

    def close(self) -> None:
        """Hangs up, and never calls back again."""
        self._program.close()

    def _exited(self, status: int) -> None:
        self._titled("")  # the program's, which is gone
        self._on_exit(status)

    def _draw(self, data: bytes) -> None:
        text = self._filter(self._decoder.decode(data))
        try:
            self._stream.feed(text)
        except Exception as e:  # pyte's own bug, which would end its parser for good
            logging.getLogger(__name__).warning("pyte failed, and starts over: %r", e)
            self._stream = _Stream(self.screen)
        self._on_drawn()
        if self.screen.rang:
            self.screen.rang = False
            if self._on_bell is not None:
                self._on_bell()

    def _answer(self, data: str) -> None:
        """What pyte answers the program's questions, such as where the cursor is."""
        self.write(data.encode())

    def _titled(self, title: str) -> None:
        title = plain_title(title)
        if title != self._title:
            self._title = title
            if self._on_titled is not None:
                self._on_titled(title)


class _Pty:
    """A pseudo-terminal, read on the main loop, and the program in it."""

    def __init__(
        self, size: tuple[int, int, int, int], on_readable: Callable[[], bool], quiet: bool = False
    ) -> None:
        self._fd, program_side = os.openpty()
        self._program_side: int | None = program_side
        os.set_blocking(self._fd, False)
        self.resize(size)
        if quiet:
            settings = termios.tcgetattr(program_side)
            settings[3] &= ~termios.ECHO
            termios.tcsetattr(program_side, termios.TCSANOW, settings)
        self._unsent = bytearray()
        self._sending: int | None = None
        self._on_readable = on_readable
        self._reading: int | None = None
        self._read(True)

    def spawn(self, argv: list[str]) -> int:
        """Starts the program, in a session of its own, whose controlling terminal the pty is:
        opened by its name once the session is there, as setsid() comes before the file actions.
        Signals that Python ignores, the program gets as they are by default."""
        assert self._program_side is not None
        environment = dict(os.environ, TERM=TERM, COLORTERM="truecolor")
        actions: list[tuple[int | str, ...]] = [
            (os.POSIX_SPAWN_OPEN, 0, os.ttyname(self._program_side), os.O_RDWR, 0),
            (os.POSIX_SPAWN_DUP2, 0, 1),
            (os.POSIX_SPAWN_DUP2, 0, 2),
        ]
        closefrom = getattr(os, "POSIX_SPAWN_CLOSEFROM", None)  # Python 3.13
        if closefrom is not None:
            actions.append((closefrom, 3))
        pid = os.posix_spawnp(
            argv[0], argv, environment, file_actions=actions, setsid=True,
            setsigdef=(signal.SIGPIPE, signal.SIGXFSZ),
        )  # fmt: skip
        # Only the program holds it now: once it ends, the pty says so.
        os.close(self._program_side)
        self._program_side = None
        return pid

    def read(self) -> bytes | None:
        """A piece of what the program printed; empty if nothing is there now, None if nothing
        will come any more."""
        try:
            return os.read(self._fd, PIECE) or None
        except BlockingIOError:
            return b""
        except OSError:  # EIO: every program in the pty ended
            return None

    def write(self, data: bytes) -> None:
        self._unsent += data
        self._send()

    def resize(self, size: tuple[int, int, int, int]) -> None:
        columns, lines, width, height = size
        fcntl.ioctl(
            self._fd, termios.TIOCSWINSZ, struct.pack("HHHH", lines, columns, width, height)
        )

    def pause(self, paused: bool) -> None:
        """Whether what the program prints waits in the pty, and the program with it."""
        if self._fd >= 0:
            self._read(not paused)

    def close(self) -> None:
        for source in (self._reading, self._sending):
            if source is not None:
                GLib.source_remove(source)
        self._reading = self._sending = None
        if self._program_side is not None:
            os.close(self._program_side)
            self._program_side = None
        if self._fd >= 0:
            os.close(self._fd)
            self._fd = -1

    def _read(self, on: bool) -> None:
        if on and self._reading is None:
            condition = GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR
            self._reading = GLibUnix.fd_add_full(
                GLib.PRIORITY_DEFAULT, self._fd, condition, self._readable
            )
        elif not on and self._reading is not None:
            GLib.source_remove(self._reading)
            self._reading = None

    def _readable(self, fd: int, condition: GLib.IOCondition) -> bool:
        if self._on_readable():
            return self._reading is not None  # unless paused meanwhile
        self._reading = None
        return False

    def _send(self) -> bool:
        """As much as the pty takes; the rest once it takes more."""
        while self._unsent and self._fd >= 0:
            try:
                sent = os.write(self._fd, self._unsent)
            except BlockingIOError:
                if self._sending is None:
                    self._sending = GLibUnix.fd_add_full(
                        GLib.PRIORITY_DEFAULT, self._fd, GLib.IOCondition.OUT, self._writable
                    )
                return True
            except OSError as e:
                logging.getLogger(__name__).info("keys lost, as the pty is gone: %s", e)
                self._unsent.clear()
            else:
                del self._unsent[:sent]
        return False

    def _writable(self, fd: int, condition: GLib.IOCondition) -> bool:
        if self._send():
            return True
        self._sending = None
        return False


class _Filter:
    """Takes out of what a program prints the sequences that pyte would misread, so that they do
    nothing, as in a terminal that doesn't know them: a control sequence whose parameters are other
    than numbers, private or not, such as `CSI > 4 ; 2 m`, which pyte reads as `CSI 4 ; 2 m` and
    underlines all; one with intermediate bytes, such as `CSI 2 SP q`; and the strings of DCS, SOS,
    PM and APC, which pyte would print. See R_pyte.

    A control sequence that a piece of output ends in the middle of waits for the next piece."""

    def __init__(self) -> None:
        self._held = ""
        self._in_string = False

    def __call__(self, text: str) -> str:
        text, self._held = self._held + text, ""
        kept: list[str] = []
        at = 0
        while at < len(text):
            if self._in_string:
                end = _TERMINATOR.search(text, at)
                if end is None:
                    self._held = "\x1b" if text.endswith("\x1b") else ""
                    break
                at, self._in_string = end.end(), False
                continue
            start = _START.search(text, at)
            if start is None:
                kept.append(text[at:])
                break
            kept.append(text[at : start.start()])
            at = start.start()
            if string := _STRING.match(text, at):
                at, self._in_string = string.end(), True
            elif csi := _CSI.match(text, at):
                parameters, intermediates = csi.groups()
                if not intermediates and _READ_RIGHT.fullmatch(parameters):
                    kept.append(csi.group())
                at = csi.end()
            elif _UNFINISHED.fullmatch(text, at):
                if len(text) - at <= MOST_HELD:
                    self._held = text[at:]
                break
            else:  # any other escape: pyte's
                kept.append(text[at])
                at += 1
        return "".join(kept)


class _Stream(pyte.Stream):
    """pyte's, with the scrolling that it lacks and tmux uses, see `_Screen.scroll_up`."""

    # pyte declares it an instance's, and never changes it.
    csi = {**pyte.Stream.csi, "S": "scroll_up", "T": "scroll_down"}  # noqa: RUF012


class _Screen(pyte.Screen):
    """pyte's screen, with what tmux needs that pyte lacks: SU and SD, and the background colour
    in the lines that scrolling brings in. Its answers to the program go to `answer`, and the
    titles it is given to `titled`. See R_pyte.
    """

    def __init__(
        self,
        columns: int,
        lines: int,
        answer: Callable[[str], None],
        titled: Callable[[str], None],
    ) -> None:
        super().__init__(columns, lines)
        self._answer = answer
        self._titled = titled
        self.rang = False
        """Whether the program rang the bell since `Terminal` last looked."""

    def write_process_input(self, data: str) -> None:
        self._answer(data)

    def bell(self, *args: object) -> None:
        """BEL on its own. The one that ends an OSC, such as a title, pyte takes as its end, and
        rings nothing (R_pyte)."""
        self.rang = True

    def set_title(self, param: str) -> None:
        """`OSC 0` or `OSC 2`, which tmux sends, see shell.attach."""
        self._titled(param)

    def set_icon_name(self, param: str) -> None:
        """Kept nowhere: pyte reads only the first digit of an OSC's number, so tmux's questions
        for the colours, `OSC 10 ; ?` and `OSC 11 ; ?`, come here as well (R_pyte)."""

    def select_graphic_rendition(self, *attrs: int, private: bool = False) -> None:
        """pyte's, but the bright colours, SGR 90 to 97 and 100 to 107, are this one's: pyte 0.8.0,
        Ubuntu's, makes them the normal colour and bold, also a bright background (R_pyte). In
        `38;5;n` and `38;2;r;g;b` the numbers are a colour's, never an attribute.

        `CSI ? … m` is no colour: pyte's own takes no `private`, and would fail."""
        if private:
            return
        pyte_s: list[int] = []
        at = 0
        while at < len(attrs):
            attr = attrs[at]
            if attr in (38, 48):
                kind = attrs[at + 1 : at + 2]
                taken = 3 if kind == (5,) else 5 if kind == (2,) else 1
                pyte_s += attrs[at : at + taken]
                at += taken
                continue
            if 90 <= attr <= 97 or 100 <= attr <= 107:
                # In their order: what comes before may reset them.
                if pyte_s:
                    super().select_graphic_rendition(*pyte_s)
                    pyte_s = []
                bright, attrs_now = f"bright{COLOURS[attr % 10]}", self.cursor.attrs
                if attr < 100:
                    self.cursor.attrs = attrs_now._replace(fg=bright)
                else:
                    self.cursor.attrs = attrs_now._replace(bg=bright)
            else:
                pyte_s.append(attr)
            at += 1
        if pyte_s or not attrs:
            super().select_graphic_rendition(*pyte_s)

    def report_device_status(self, mode: int = 0, private: bool = False) -> None:
        """`CSI ? 996 n`, tmux's question whether the screen is dark or light, stays unanswered,
        as by a terminal that doesn't know it: pyte's own takes no `private`, and would fail."""
        if not private:
            super().report_device_status(mode)

    def scroll_up(self, count: int | None = None) -> None:
        """SU, `CSI n S`: the lines between the margins go up by `count`, and blank ones come in
        below. The cursor stays."""
        self._from_top(self.delete_lines, count)

    def scroll_down(self, count: int | None = None) -> None:
        """SD, `CSI n T`: the lines between the margins go down by `count`, and blank ones come
        in above. The cursor stays."""
        self._from_top(self.insert_lines, count)

    def insert_lines(self, count: int | None = None) -> None:
        super().insert_lines(count)
        top, bottom = self._margins()
        if top <= self.cursor.y <= bottom:
            self._blank(range(self.cursor.y, min(self.cursor.y + (count or 1), bottom + 1)))

    def delete_lines(self, count: int | None = None) -> None:
        super().delete_lines(count)
        top, bottom = self._margins()
        if top <= self.cursor.y <= bottom:
            self._blank(range(max(bottom - (count or 1) + 1, self.cursor.y), bottom + 1))

    def index(self) -> None:
        """A line feed on the bottom margin scrolls, the new line blank in the background."""
        bottom = self._margins()[1]
        scrolls = self.cursor.y == bottom
        super().index()
        if scrolls:
            self._blank(range(bottom, bottom + 1))

    def resize(self, lines: int | None = None, columns: int | None = None) -> None:
        """As xterm does it: fewer lines drop those below the cursor first, and the top ones only
        once the cursor is on the last line, so that what was printed last stays in sight, as the
        last words of a session that is gone while a banner takes some of the height. pyte's own
        drops the top ones first. See R_pyte."""
        lines = lines or self.lines
        below = self.lines - 1 - self.cursor.y
        dropped = min(max(self.lines - lines, 0), max(below, 0))
        for y in range(self.lines - dropped, self.lines):
            self.buffer.pop(y, None)
        self.lines -= dropped
        super().resize(lines, columns)
        if dropped:
            self.dirty.update(range(self.lines))
            self.set_margins()

    def soft_reset(self) -> None:
        """Turns off what a program switched on, but keeps what the screen shows."""
        self.mode = {modes.DECAWM, modes.DECTCEM}
        self.margins = None
        self.cursor.attrs = self.default_char
        self.cursor.hidden = False
        self.charset = 0
        self.dirty.update(range(self.lines))

    def _margins(self) -> tuple[int, int]:
        return (self.margins.top, self.margins.bottom) if self.margins else (0, self.lines - 1)

    def _from_top(self, act: Callable[[int | None], None], count: int | None) -> None:
        x, y = self.cursor.x, self.cursor.y
        self.cursor.y = self._margins()[0]
        act(count)
        self.cursor.x, self.cursor.y = x, y

    def _blank(self, rows: range) -> None:
        """Lines that scrolling brought in take the background that is set now, as in xterm,
        whose `bce` tmux counts on: pyte leaves them in the default one."""
        if self.cursor.attrs.bg == "default":
            return
        blank = self.cursor.attrs._replace(data=" ")
        for y in rows:
            line = self.buffer[y]
            for x in range(self.columns):
                line[x] = blank
