"""A program in a terminal of Horda's own, without the window: the pseudo-terminal it runs in,
`Program`, and the screen that what it prints draws, cell by cell, through pyte, `Terminal`. How
that screen is painted, and how keys and the mouse become bytes, is horda.ui.terminal_view's;
qtermwidget, which draws in C++ what a `Program` prints, is horda.ui.qterm_view's.

What the program prints is the VM's. It moves the cursor, colours the cells, rings the bell, puts
a link behind its text, and tells the window its title and whether it works or waits, and that is
all: pyte has no clipboard and no pictures, a link is the address in its cells, which nothing opens
unasked, and what pyte answers goes back to the program alone. See D_terminal_escapes, D_bell,
D_terminal_links, D_program_status and R_pyte. For qtermwidget, which keeps what it reads
to itself, Horda reads the title and the modes out of the bytes, and makes the window operations
nothing: `TitleReader`, `ModeReader`, `WindowOpsFilter`. For both, `StatusReader` reads what the
program says it does, and `rectangle_text` makes the text that a rectangle of the screen copies.
"""

import base64
import binascii
import codecs
import fcntl
import logging
import os
import re
import signal
import struct
import termios
import unicodedata
from collections import namedtuple
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import pyte
from PySide6.QtCore import QSocketNotifier
from pyte import modes
from pyte.screens import Char

TERM = "xterm-256color"
"""What the terminal says it is, as VTE does: a name that every VM's terminfo knows."""

PIECE = 16384
"""How much is read and drawn at a time: about 10 ms of pyte's work (R_pyte), so that the window
stays quick while a program prints without end. The rest waits for the main loop's next turn."""

MOST_HELD = 256
"""How long a sequence cut off at the end of a piece may grow while it waits for the rest."""

MOST_UNSENT = 1 << 20
"""How much that is typed to a program may wait while it reads none of it, in bytes: keys, pastes
and a terminal's answers. ssh's and the pty's own buffers fill first, so that only a program that
stopped reading gets here."""

TITLE_LENGTH = 200
"""How much of a title is kept, in characters: a tooltip shows it whole."""

_HIDDEN = ("Cc", "Cf")
"""What a title loses: controls, and the marks that turn text around or hide it, such as U+202E,
which would make it read as other than it is."""

COLOURS = ("black", "red", "green", "brown", "blue", "magenta", "cyan", "white")
"""pyte's names of the 8 colours that SGR 30 to 37 give, `brown` for yellow. The bright ones, SGR
90 to 97, are `bright` and the name: see `_Screen.select_graphic_rendition`."""

_START = re.compile(r"[\x1b\x90\x98\x9b\x9d\x9e\x9f]")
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

_IN_OSC = r"(?:[^\x07\x1b\x9c]|\x1b[^\\])*"
"""What an OSC holds, as pyte reads one: anything up to BEL or ST, an ESC before another
character too."""
_LINK = re.compile(r"(?:\x1b\]|\x9d)8;(" + _IN_OSC + r")(?:\x07|\x1b\\|\x9c)")
"""`OSC 8 ; params ; address ST`, a link that the program sets, ended by BEL or ST."""
_UNFINISHED_LINK = re.compile(
    r"\x1b(?:\](?:8(?:;" + _IN_OSC + r"\x1b?)?)?)?|\x9d(?:8(?:;" + _IN_OSC + r"\x1b?)?)?"
)
"""What a piece of output may end in before the end of a link."""
_OSC_END = re.compile(r"\x07|\x1b\\|\x9c")

MOST_LINK = 8192
"""How long a link that a program sets may be, OSC 8 whole, in characters: more than
horda.links.MOST_ADDRESS, so that the popup says that one is too long. A longer one is dropped,
and its text drawn plain."""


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


def rectangle_text(rows: Iterable[Sequence[str]]) -> str:
    """What a rectangle of a terminal's cells copies, from each line's cells in it, a cell's text
    each, `""` for the right half of a wide character: each line without the spaces at its end and
    without the indent that every line with text shares, so that what is indented within it stays
    so, and no blank lines at its top or its bottom. A wide character that its left edge cuts in
    half is a space there, which keeps the lines' columns. See D_rectangle_copy."""
    lines = []
    for row in rows:
        cells = list(row)
        if cells and cells[0] == "":
            cells[0] = " "
        lines.append("".join(cells).rstrip())
    while lines and not lines[-1]:
        lines.pop()
    while lines and not lines[0]:
        lines.pop(0)
    indent = min((len(line) - len(line.lstrip(" ")) for line in lines if line), default=0)
    return "\n".join(line[indent:] for line in lines)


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


MOST_SEQUENCE_BYTES = 4096
"""How long a control sequence that a piece of output ends in the middle of may grow while it
waits for the rest, in bytes."""

_IN_CSI = rb"[\x00-\x17\x19\x1c-\x3f\x7f]"
"""What qtermwidget reads as still inside a control sequence, and some more: the parameter and
intermediate bytes; DEL, which it skips; and the controls, which it carries out where they are and
goes on, all but CAN, SUB and ESC, which end the sequence. Anything else ends it (R_qtermwidget)."""
_WINDOW_OP = re.compile(rb"((?:\x1b\[|\xc2\x9b)" + _IN_CSI + rb"*)t")
"""An xterm window operation, `CSI … t`; CSI also as U+009B, in UTF-8, which qtermwidget takes for
it."""
_NO_OP = rb"\1}"
"""A window operation as qtermwidget reads it as nothing: `}`, a final byte it has no meaning for,
whatever came before it (R_qtermwidget)."""
_INCOMPLETE = rb"(?:[\xc0-\xdf]|[\xe0-\xef][\x80-\xbf]?|[\xf0-\xf7][\x80-\xbf]{0,2})"
"""The start of a character that a piece cut in two."""
_UNFINISHED_CSI = re.compile(
    rb"(?:\x1b(?:\[" + _IN_CSI + rb"*)?|\xc2\x9b" + _IN_CSI + rb"*)" + _INCOMPLETE + rb"?|\xc2"
)
"""What a piece may end in before a control sequence's final byte, or before U+009B's second
byte."""
_MODE_CHANGE = re.compile(rb"(?:\x1b\[|\xc2\x9b)\?(" + _IN_CSI + rb"*)([hlrs])|\x1bc")
"""`CSI ? … h`, `l`, `s` or `r`, which set, reset, save and restore private modes, or RIS."""
_MOUSE_MODES = (1000, 1002, 1003)
"""The modes that make qtermwidget send the mouse to the program, as it sets them; turning off
1001 too turns the mouse off."""
BRACKETED_PASTE = 2004


class WindowOpsFilter:
    """Makes xterm's window operations, `CSI … t`, nothing, in what goes into qtermwidget:
    qtermwidget takes `CSI 8 ; lines ; columns t` as the size of its screen, up to 40959 by
    40959, so that a VM could make Horda take gigabytes; pyte ignores them all (R_qtermwidget).

    Each keeps its bytes, with `}` for its `t`: taken out, it would join what came before it with
    what comes after, into a sequence of its own. More is made nothing than qtermwidget would read
    as one, never less. A piece's end that may become one with the next piece waits for it; one
    longer than MOST_SEQUENCE_BYTES goes on, ended with `}`.
    """

    def __init__(self) -> None:
        self._held = b""

    def __call__(self, data: bytes) -> bytes:
        """What goes on of `data`, after what waited from before."""
        text, self._held = _WINDOW_OP.sub(_NO_OP, self._held + data), b""
        at = _unfinished(text)
        if at is None:
            return text
        if len(text) - at > MOST_SEQUENCE_BYTES:
            return text + b"}"
        self._held = text[at:]
        return text[:at]


def _unfinished(text: bytes) -> int | None:
    """Where `text` ends in the middle of a control sequence, or of U+009B, which starts one; None
    if it doesn't. The earliest such start is the one: a sequence holds no ESC or U+009B, but a
    character cut in two after it may start with U+009B's first byte."""
    for at in sorted({text.rfind(b"\x1b"), text.rfind(b"\xc2\x9b"), text.rfind(b"\xc2")}):
        if at >= 0 and _UNFINISHED_CSI.fullmatch(text, at):
            return at
    return None


class ModeReader:
    """Whether the program takes the mouse, and asked for bracketed paste, as qtermwidget sets
    them from what it is sent, and keeps to itself (R_qtermwidget): `CSI ? … h`, `l`, `s` and `r`
    with 1000, 1001, 1002, 1003 and 2004, and RIS. Reads what WindowOpsFilter passed on, which
    holds back a sequence that a piece cut in two, Horda's own text too.

    A program that wants them read wrong can have them so, as it could take the mouse anyway: the
    keys that a wheel or a paste then types go to it alone, and a paste never ends early, see
    horda.ui.terminal_input.paste_text.
    """

    def __init__(self) -> None:
        self.mouse = False
        """Whether a click or the wheel goes to the program, rather than to qtermwidget."""
        self.bracketed_paste = False
        self._on = dict.fromkeys((*_MOUSE_MODES, BRACKETED_PASTE), False)
        self._saved = dict(self._on)

    def __call__(self, data: bytes) -> None:
        for change in _MODE_CHANGE.finditer(data):
            action = change.group(2)
            if action is None:  # RIS: every mode off, also as saved
                self.mouse = self.bracketed_paste = False
                self._on = dict.fromkeys(self._on, False)
                self._saved = dict(self._on)
                continue
            for part in re.split(rb"[;:]", change.group(1)):
                # qtermwidget stops a number once it passes 4096: 5 digits, the first not 0
                digits = bytes(c for c in part if 0x30 <= c <= 0x39).lstrip(b"0")[:5]
                self._change(int(digits or b"0"), action)

    def _change(self, mode: int, action: bytes) -> None:
        if mode == 1001:  # which qtermwidget only turns off, and the mouse with it
            if action == b"l":
                self.mouse = False
            return
        if mode not in self._on:
            return
        if action == b"r":
            action = b"h" if self._saved[mode] else b"l"
        if action == b"s":
            self._saved[mode] = self._on[mode]
            return
        on = action == b"h"
        self._on[mode] = on
        if mode == BRACKETED_PASTE:
            self.bracketed_paste = on
        else:
            self.mouse = on


STATES = ("idle", "working", "done", "blocked", "error")
"""What a program may say it is, with OSC 7501 (R_program_status)."""

KINDS = ("permission", "question", "auth")
"""What a program that is `blocked` waits for: the user's leave, an answer, or a login."""

LASTING = ("done", "error")
"""The states that outlive the program, until the user has seen them."""

ANSWER = b"\x1b]7501;?\x1b\\"
"""The terminal's answer to the question whether it knows OSC 7501: the one thing it sends back,
in which nothing is the VM's."""

MOST_STATUS_BYTES = 4096
"""How long a report may be, from OSC to ST, as the spec has it; a longer one is never seen."""

MOST_KEY_BYTES, MOST_APP_BYTES = 16, 32
MOST_MESSAGE_BYTES, MOST_DECODED_BYTES = 2732, 2048
"""How long a message may be, in base64 and decoded."""

_STATUS = re.compile(rb"\x1b\]7501;([^\x07\x1b]*)(?:\x07|\x1b\\)|\x1b\[c")
"""A report, `OSC 7501 ; … ST`, or the question whether the terminal knows them, `OSC 7501 ; ?`;
or tmux's question what the terminal is, `CSI c`, the last that it asks as it attaches."""
_UNFINISHED_STATUS = re.compile(rb"\x1b(?:\](?:7(?:5(?:0(?:1(?:;[^\x07\x1b]*\x1b?)?)?)?)?)?|\[)?")
"""What a piece of output may end in before the end of one of _STATUS."""
_KEY = re.compile(r"[a-z]+")
_VALUE = re.compile(r"[A-Za-z0-9_.,+/=-]*")
_APP = re.compile(r"[A-Za-z0-9_.+-]{1,32}")
_CONTROLS = re.compile("[\x00-\x1f\x7f-\x9f]")
_SPACES = " \t\n\r\f\v"


@dataclass(frozen=True)
class Status:
    """What a program in the terminal says it does, with OSC 7501: one of STATES; while it is
    `blocked`, what for, one of KINDS, or empty; its name, `app`, such as `claude-code`, or empty;
    and its message, one line of plain text cut to TITLE_LENGTH, or empty. The VM's words, see
    D_program_status."""

    state: str
    kind: str = ""
    app: str = ""
    message: str = ""


def read_status(body: str) -> Status | None:
    """The status that a report says, its body as `state=blocked:kind=permission:msg=…`; None
    for one that clears it. Raises ValueError for one to ignore whole: one without a state, or
    with one not in STATES; one about a record of the program's other than its own, with `id`; one
    that breaks a limit; one whose message isn't text in base64, or holds a control. Pairs that
    aren't `key=value` are skipped, and so are values with what they may not hold."""
    pairs: dict[str, str] = {}
    for pair in body.split(":"):
        key, equals, value = pair.partition("=")
        key, value = key.strip(_SPACES), value.strip(_SPACES)
        if len(key) > MOST_KEY_BYTES:
            raise ValueError(f"a key of {len(key)} bytes")
        if key == "id":
            raise ValueError("a record other than the program's own")
        if equals and _KEY.fullmatch(key) and _VALUE.fullmatch(value):
            pairs[key] = value
    state = pairs.get("state", "")
    if state == "clear":
        return None
    if state not in STATES:
        raise ValueError(f"no state it knows: {state!r}")
    kind = pairs.get("kind", "")
    app = pairs.get("app", "")
    if len(app) > MOST_APP_BYTES:
        raise ValueError(f"a name of {len(app)} bytes")
    return Status(
        state,
        kind if state == "blocked" and kind in KINDS else "",
        app if _APP.fullmatch(app) else "",
        _message(pairs.get("msg", "")),
    )


def _message(encoded: str) -> str:
    """The message, decoded, as plain_title makes a title; ValueError if it can't be."""
    if len(encoded) > MOST_MESSAGE_BYTES:
        raise ValueError(f"a message of {len(encoded)} bytes")
    try:
        decoded = base64.b64decode(encoded + "=" * (-len(encoded) % 4), validate=True)
        text = decoded.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as e:
        raise ValueError(f"a message that isn't text in base64: {e}") from e
    if len(decoded) > MOST_DECODED_BYTES:
        raise ValueError(f"a message of {len(decoded)} bytes, decoded")
    if _CONTROLS.search(text):
        raise ValueError("a message with a control in it")
    return plain_title(text)


class StatusReader:
    """Reads what the program in the terminal says it does, OSC 7501, out of what it prints, a
    piece at a time, as TitleReader reads the title. The program is tmux, which passes on what the
    program in the session's pane says from 3.9 on (R_program_status, D_program_status). A report
    that a piece ends in the middle of waits for the next piece; one longer than MOST_STATUS_BYTES
    is never seen. Only a report that changes the status counts.

    tmux asks whether the terminal knows OSC 7501 as it attaches, and tells nothing until
    answered: `answer` gets ANSWER, to send it. `on_status` gets the status once it changed, a
    Status, or None once there is none. `on_outdated` is called once tmux asked what the terminal
    is, `CSI c`, the last of the questions that it asks as it attaches, without asking about OSC
    7501 before: a tmux before 3.9, which passes on nothing. Once a connection, see `restart`.
    """

    def __init__(
        self,
        answer: Callable[[bytes], None],
        on_status: Callable[[Status | None], None],
        on_outdated: Callable[[], None],
    ) -> None:
        self._answer = answer
        self._on_status = on_status
        self._on_outdated = on_outdated
        self._held = b""
        self._asked: bool | None = None
        """Whether tmux asked about OSC 7501 before `CSI c`; None until either came."""
        self.status: Status | None = None
        """What the program said last, as `on_status` got it."""

    def __call__(self, data: bytes) -> None:
        text, self._held = self._held + data, b""
        if b"\x1b" not in text:
            return
        end = 0
        for match in _STATUS.finditer(text):
            end, body = match.end(), match.group(1)
            if body is None:  # CSI c
                if self._asked is None:
                    self._asked = False
                    self._on_outdated()
            elif body == b"?":
                self._asked = True
                self._answer(ANSWER)
            else:
                self._report(body)
        for at in sorted({text.rfind(b"\x1b]", end), text.rfind(b"\x1b", end)}):
            if at >= 0 and _UNFINISHED_STATUS.fullmatch(text, at):
                if len(text) - at <= MOST_STATUS_BYTES:
                    self._held = text[at:]
                break

    def restart(self) -> None:
        """A new connection: tmux asks again, and tells what the program says now. Until then,
        what it said stays."""
        self._held = b""
        self._asked = None

    def ended(self) -> None:
        """The program, tmux, ended, and the connection with it: what it said goes, but for
        LASTING, which stays until the user has seen it."""
        if self.status is not None and self.status.state not in LASTING:
            self._set(None)

    def _report(self, body: bytes) -> None:
        try:
            status = read_status(body.decode("latin-1"))
        except ValueError as e:
            logging.getLogger(__name__).debug("a status ignored: %s", e)
            return
        self._set(status)

    def _set(self, status: Status | None) -> None:
        if status != self.status:
            self.status = status
            self._on_status(status)


_FIRST_QUESTION = re.compile(rb"\x1b\[>?c")
"""What the terminal is, DA or DA2: tmux asks one as it attaches, before it shows a pane."""
_ASKS_VERSION = re.compile(rb"(?:\x1b\[c)?\x1b\[>c\x1b\[>q")
"""How tmux's questions start from 3.2 on, the first that reads extended keys: XTVERSION, `CSI > q`,
right after DA2 (R_tmux_escape)."""
_MOST_ASKED = len(b"\x1b[c\x1b[>c\x1b[>q")
"""The bytes from the first question on that tell whether _ASKS_VERSION matches."""


class Program:
    """A program in a pseudo-terminal of `columns` by `lines`, read on the main loop. What it
    prints goes to `on_output`, a piece at a time; its end to `on_exit`, after what it printed
    last, with its status as waitpid() gives it. It draws nothing: a terminal does, with what it
    printed.

    Keys written before the program starts wait in a pty made for them, see `hold_keys`; without
    one, as VTE does, they are lost. Past MOST_UNSENT of them that the program doesn't read, they
    are dropped, and `on_dropped` is called, once for each pty.
    """

    def __init__(
        self,
        columns: int,
        lines: int,
        on_output: Callable[[bytes], None],
        on_exit: Callable[[int], None],
        on_dropped: Callable[[], None] | None = None,
    ) -> None:
        self._on_output = on_output
        self._on_exit = on_exit
        self._on_dropped = on_dropped
        self._pty: _Pty | None = None
        self._pid: int | None = None
        self._size = (columns, lines, 0, 0)
        """Columns, lines, and the width and height in pixels, as the pty gets them."""
        self._paused = False
        self.extended_keys = False
        """Whether the program reads a key as `CSI 27 ; 1 u`, Escape: whether it is a tmux whose
        questions start with _ASKS_VERSION. See horda.ui.terminal_input.key_bytes."""
        self._asked: bytes | None = b""
        """What it printed last, in which its first questions may be; None once they told. What
        comes later doesn't count: a program in a pane may ask the same through tmux."""

    @property
    def running(self) -> bool:
        return self._pid is not None

    def hold_keys(self) -> None:
        """Makes the pty that the program will run in now, so that keys typed meanwhile wait
        there, unechoed, as the program shows them once it reads them (R_pty). Raises OSError."""
        if self._pty is None:
            self._pty = _Pty(self._size, self._readable, self._on_dropped, quiet=True)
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
        self.extended_keys, self._asked = False, b""
        if self._pty is None:
            self._pty = _Pty(self._size, self._readable, self._on_dropped)
            self._pty.pause(self._paused)
        pty = self._pty
        try:
            self._pid = pty.spawn(argv)
        except OSError:
            pty.close()
            self._pty = None
            raise
        pid = self._pid
        _watch_child(pid, lambda status: self._ended(pid, status, pty))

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
            if self._asked is not None:
                self._read_questions(self._asked + data)
            self._on_output(data)
        return data is not None

    def _read_questions(self, printed: bytes) -> None:
        """Sets `extended_keys` by the first questions in `printed`, or keeps what may be of them
        for the next piece."""
        first = _FIRST_QUESTION.search(printed)
        if first is None:
            self._asked = printed[-3:]  # one byte less than the longest first question
            return
        asked = printed[first.start() :]
        self.extended_keys = _ASKS_VERSION.match(asked) is not None
        self._asked = None if self.extended_keys or len(asked) >= _MOST_ASKED else asked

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
    changed. `on_dropped` as in Program. `on_status` and `on_outdated` as in StatusReader. Every
    callback is on Qt's main loop.
    """

    def __init__(
        self,
        columns: int,
        lines: int,
        on_drawn: Callable[[], None],
        on_exit: Callable[[int], None],
        on_bell: Callable[[], None] | None = None,
        on_titled: Callable[[str], None] | None = None,
        on_dropped: Callable[[], None] | None = None,
        *,
        on_status: Callable[[Status | None], None] = lambda status: None,
        on_outdated: Callable[[], None] = lambda: None,
    ) -> None:
        self.screen = _Screen(columns, lines, self._answer, self._titled)
        self._stream = _Stream(self.screen)
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._filter = _Filter()
        self._program = Program(columns, lines, self._printed, self._exited, on_dropped)
        self._statuses = StatusReader(self.write, on_status, on_outdated)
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

    @property
    def status(self) -> Status | None:
        """What the program in tmux's pane said it does, see StatusReader."""
        return self._statuses.status

    @property
    def extended_keys(self) -> bool:
        """See Program.extended_keys."""
        return self._program.extended_keys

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
        cursor, the mouse sent to tmux, a link not yet ended, the title. What the screen shows
        stays, its links too, as VTE's reset keeps it."""
        self.screen.soft_reset()
        self._stream = _Stream(self.screen)
        self._decoder.reset()
        self._filter = _Filter()
        self._titled("")
        self._statuses.restart()

    def hang_up(self) -> None:
        """See Program.hang_up."""
        self._program.hang_up()

    def close(self) -> None:
        """Hangs up, and never calls back again."""
        self._program.close()

    def _exited(self, status: int) -> None:
        self._titled("")  # the program's, which is gone
        self._statuses.ended()
        self._on_exit(status)

    def _printed(self, data: bytes) -> None:
        """What the program printed, the VM's."""
        self._statuses(data)
        self._draw(data)

    def _draw(self, data: bytes) -> None:
        pieces = self._filter(self._decoder.decode(data))
        try:
            for piece in pieces:
                if isinstance(piece, str):
                    self._stream.feed(piece)
                else:
                    self.screen.set_link(piece.address)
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
        self,
        size: tuple[int, int, int, int],
        on_readable: Callable[[], bool],
        on_dropped: Callable[[], None] | None,
        quiet: bool = False,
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
        self._on_readable = on_readable
        self._on_dropped = on_dropped
        self._dropped = False
        # Read fires also once the pty hung up (R_pty).
        self._reading = QSocketNotifier(self._fd, QSocketNotifier.Type.Read)
        self._reading.activated.connect(self._readable)
        self._sending = QSocketNotifier(self._fd, QSocketNotifier.Type.Write)
        self._sending.setEnabled(False)
        self._sending.activated.connect(self._send)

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
        """Typed once the program reads; dropped while MOST_UNSENT waits, so that a program that
        reads nothing, and asks the terminal questions, can't make Horda keep the answers without
        end. The first drop is told of."""
        if len(self._unsent) + len(data) > MOST_UNSENT:
            if not self._dropped:
                self._dropped = True
                logging.getLogger(__name__).warning("the program reads nothing: keys dropped")
                if self._on_dropped is not None:
                    self._on_dropped()
            return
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
        # Before the fd closes: a number that another file may get next.
        self._reading.setEnabled(False)
        self._sending.setEnabled(False)
        if self._program_side is not None:
            os.close(self._program_side)
            self._program_side = None
        if self._fd >= 0:
            os.close(self._fd)
            self._fd = -1

    def _read(self, on: bool) -> None:
        self._reading.setEnabled(on)

    def _readable(self) -> None:
        if not self._on_readable():
            self._reading.setEnabled(False)  # the pty has no more

    def _send(self) -> None:
        """As much as the pty takes; the rest once it takes more."""
        while self._unsent and self._fd >= 0:
            try:
                sent = os.write(self._fd, self._unsent)
            except BlockingIOError:
                self._sending.setEnabled(True)
                return
            except OSError as e:
                logging.getLogger(__name__).info("keys lost, as the pty is gone: %s", e)
                self._unsent.clear()
            else:
                del self._unsent[:sent]
        self._sending.setEnabled(False)


_watched: set[QSocketNotifier] = set()
"""Each program's watch until it ended: one that nothing holds is collected, and never fires."""


def _watch_child(pid: int, on_end: Callable[[int], None]) -> None:
    """Calls `on_end` once the program ended, with its status as waitpid() gives it, and reaps it,
    also once nobody waits for its end any more. Through a pidfd, which is readable once the program
    ended (D_qt_not_glib, R_pty)."""
    pidfd = os.pidfd_open(pid)
    watch = QSocketNotifier(pidfd, QSocketNotifier.Type.Read)

    def ended() -> None:
        watch.setEnabled(False)
        _watched.discard(watch)
        os.close(pidfd)
        try:
            _, status = os.waitpid(pid, 0)  # at once: the program ended
        except ChildProcessError:
            logging.getLogger(__name__).warning("%d was reaped by somebody else", pid)
            return
        on_end(status)

    watch.activated.connect(ended)
    _watched.add(watch)


@dataclass(frozen=True)
class _Linked:
    """Where a link that the program sets, OSC 8, starts, with its `address`, or ends, None, among
    what it printed."""

    address: str | None


def _linked(body: str) -> _Linked | None:
    """What an OSC 8 says, its body `params ; address` as `_LINK` found it: a link to the address,
    or the end of one, if the address is empty or the whole is longer than MOST_LINK. None if it
    isn't OSC 8 as the spec has it, without the `;` after its params: it changes nothing."""
    _, semicolon, address = body.partition(";")
    if not semicolon:
        return None
    return _Linked(address if address and len(body) <= MOST_LINK else None)


class _Filter:
    """Takes out of what a program prints the sequences that pyte would misread, so that they do
    nothing, as in a terminal that doesn't know them: a control sequence whose parameters are other
    than numbers, private or not, such as `CSI > 4 ; 2 m`, which pyte reads as `CSI 4 ; 2 m` and
    underlines all; one with intermediate bytes, such as `CSI 2 SP q`; and the strings of DCS, SOS,
    PM and APC, which pyte would print. See R_pyte.

    And the links that the program sets, OSC 8, which pyte drops (R_pyte): each is handed on in
    its place among the text, a `_Linked`, for the screen to keep in the cells drawn after it.

    A control sequence or a link that a piece of output ends in the middle of waits for the next
    piece; a link longer than MOST_LINK ends the one before, and is skipped."""

    def __init__(self) -> None:
        self._held = ""
        self._skipping: re.Pattern[str] | None = None
        """The end of the string or the link that is skipped, if one is."""

    def __call__(self, text: str) -> list[str | _Linked]:
        """What goes on to pyte, a piece at a time, with the links in their places."""
        text, self._held = self._held + text, ""
        pieces: list[str | _Linked] = []
        kept: list[str] = []
        at = 0
        while at < len(text):
            if self._skipping is not None:
                end = self._skipping.search(text, at)
                if end is None:
                    self._held = "\x1b" if text.endswith("\x1b") else ""
                    break
                at, self._skipping = end.end(), None
                continue
            start = _START.search(text, at)
            if start is None:
                kept.append(text[at:])
                break
            kept.append(text[at : start.start()])
            at = start.start()
            if string := _STRING.match(text, at):
                at, self._skipping = string.end(), _TERMINATOR
            elif csi := _CSI.match(text, at):
                parameters, intermediates = csi.groups()
                if not intermediates and _READ_RIGHT.fullmatch(parameters):
                    kept.append(csi.group())
                at = csi.end()
            elif link := _LINK.match(text, at):
                linked = _linked(link.group(1))
                if linked is not None:
                    pieces += ["".join(kept), linked]
                    kept = []
                at = link.end()
            elif _UNFINISHED.fullmatch(text, at):
                if len(text) - at <= MOST_HELD:
                    self._held = text[at:]
                break
            elif _UNFINISHED_LINK.fullmatch(text, at):
                if len(text) - at <= MOST_LINK:
                    self._held = text[at:]
                else:
                    pieces += ["".join(kept), _Linked(None)]
                    kept = []
                    self._skipping = _OSC_END
                    self._held = "\x1b" if text.endswith("\x1b") else ""
                break
            else:  # any other escape: pyte's
                kept.append(text[at])
                at += 1
        pieces.append("".join(kept))
        return [piece for piece in pieces if piece != ""]


if TYPE_CHECKING:

    class Cell(Char):
        """A cell of the screen: what pyte keeps of it, a `Char`, and the address of the link that
        a program set on it, OSC 8, or None. pyte's fields are pyte's own, whichever pyte it is:
        0.8.2 has `blink`, 0.8.0 hasn't."""

        link: str | None

        def _replace(self, **changes: Any) -> "Cell": ...

else:
    Cell = namedtuple("Cell", [*Char._fields, "link"])


class _Stream(pyte.Stream):
    """pyte's, with the scrolling that it lacks and tmux uses, see `_Screen.scroll_up`."""

    # pyte declares it an instance's, and never changes it.
    csi = {**pyte.Stream.csi, "S": "scroll_up", "T": "scroll_down"}  # noqa: RUF012


class _Screen(pyte.Screen):
    """pyte's screen, with what tmux needs that pyte lacks: SU and SD, and the background colour
    in the lines that scrolling brings in. Its answers to the program go to `answer`, and the
    titles it is given to `titled`. See R_pyte.

    And the links that a program sets, OSC 8, which pyte lacks: each cell a `Cell`, which holds the
    link that was set when it was drawn, `set_link`, so that scrolling, inserting and deleting
    carry it as they carry the colours. SGR leaves it as it is; what is erased, and the lines that
    scrolling brings in, have none.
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

    @property
    def default_char(self) -> Cell:
        """pyte's, with no link."""
        cell: Cell = Cell._make((*super().default_char, None))  # Any where pyte has no types
        return cell

    def reset(self) -> None:
        """pyte's, but the cursor's attributes a Cell, where pyte's cursor starts with a Char."""
        super().reset()
        self.cursor.attrs = self.default_char

    def set_link(self, address: str | None) -> None:
        """A link that the program set, OSC 8, to the address, which the cells drawn from now on
        carry; or none, None."""
        self.cursor.attrs = self._attrs()._replace(link=address)

    def link_at(self, column: int, line: int) -> str | None:
        """The address of the link on this cell, if a program set one."""
        return cast(Cell, self.buffer[line][column]).link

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

        `CSI ? … m` is no colour: pyte's own takes no `private`, and would fail. The link stays,
        also through SGR 0, which resets all of pyte's."""
        if private:
            return
        link = self._attrs().link
        self._rendition(*attrs)
        if link is not None:
            self.set_link(link)

    def _rendition(self, *attrs: int) -> None:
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

    def erase_characters(self, count: int | None = None) -> None:
        with self._unlinked():
            super().erase_characters(count)

    def erase_in_line(self, how: int = 0, private: bool = False) -> None:
        with self._unlinked():
            super().erase_in_line(how, private)

    def erase_in_display(self, how: int = 0, *args: Any, **kwargs: Any) -> None:
        with self._unlinked():
            super().erase_in_display(how, *args, **kwargs)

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

    def _attrs(self) -> Cell:
        """The cursor's attributes, which the cells drawn next take: a Cell, see `reset`."""
        return cast(Cell, self.cursor.attrs)

    @contextmanager
    def _unlinked(self) -> Iterator[None]:
        """Erasing takes the cursor's attributes, but not its link."""
        attrs = self._attrs()
        if attrs.link is None:
            yield
            return
        self.cursor.attrs = attrs._replace(link=None)
        try:
            yield
        finally:
            self.cursor.attrs = attrs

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
        blank = self._attrs()._replace(data=" ", link=None)
        for y in rows:
            line = self.buffer[y]
            for x in range(self.columns):
                line[x] = blank
