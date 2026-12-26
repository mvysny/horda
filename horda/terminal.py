"""A program in a pseudo-terminal, without the window, `Program`, and what Horda itself reads out of
what it prints. qtermwidget draws that, see horda.ui.qterm_view.

What the program prints is the VM's. It moves the cursor, colours the cells, rings the bell, puts
a link behind its text, and tells the window its title and whether it works or waits, and that is
all: see D_terminal_escapes, D_bell, D_terminal_links and D_program_status. qtermwidget keeps what
it reads to itself, so Horda reads the title, the modes and what the program says it does out of
the bytes, and makes the window operations nothing: `TitleReader`, `ModeReader`, `StatusReader`,
`WindowOpsFilter`. `rectangle_text` makes the text that a rectangle of the screen copies.
"""

import base64
import binascii
import fcntl
import logging
import os
import re
import signal
import struct
import termios
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QSocketNotifier

TERM = "xterm-256color"
"""What the terminal says it is, as VTE does: a name that every VM's terminfo knows."""

PIECE = 16384
"""How much is read and handed on at a time, so that the window stays quick while a program prints
without end. The rest waits for the main loop's next turn."""

MOST_UNSENT = 1 << 20
"""How much that is typed to a program may wait while it reads none of it, in bytes: keys, pastes
and a terminal's answers. ssh's and the pty's own buffers fill first, so that only a program that
stopped reading gets here."""

TITLE_LENGTH = 200
"""How much of a title is kept, in characters: a tooltip shows it whole."""

_HIDDEN = ("Cc", "Cf")
"""What a title loses: controls, and the marks that turn text around or hide it, such as U+202E,
which would make it read as other than it is."""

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
_OWN_SCREEN = (47, 1047, 1049)
"""The modes of a program that draws on a screen of its own, as an editor does; each sets the one
thing."""


class WindowOpsFilter:
    """Makes xterm's window operations, `CSI … t`, nothing, in what goes into qtermwidget:
    qtermwidget takes `CSI 8 ; lines ; columns t` as the size of its screen, up to 40959 by
    40959, so that a VM could make Horda take gigabytes (R_qtermwidget).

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


_CLEARS = re.compile(rb"\x1b\[2J")
_PAINTS = (b"\x1b[?47l\x1b[H", b"\n\n\x1b[H")
"""What comes before the two `CSI 2 J` of a paint of herdr-core's, before the history and after."""


class PaintFilter:
    """Makes a paint of herdr-core's, which draws the terminal anew at an attach, fit qtermwidget,
    in what goes into it, after WindowOpsFilter (R_herdr_core, R_qtermwidget):

    - CAN, which starts a paint to end any sequence cut off before it, is ST, which does that too:
      qtermwidget draws a CAN as `▒`.
    - Its `CSI 2 J` is `CSI J`, which clears as much, from the top: qtermwidget puts the screen into
      its history at a `CSI 2 J`, and a paint would leave a screen of blank lines there twice. A
      program's own, such as Ctrl+L's, still does, so that what it clears can be scrolled back to.
    """

    def __init__(self) -> None:
        self._before = b""

    def __call__(self, data: bytes) -> bytes:
        """`data`, in which no control sequence is cut in two, as WindowOpsFilter passes it on."""
        longest = max(len(each) for each in _PAINTS)

        def cleared(clear: re.Match[bytes]) -> bytes:
            at = clear.start()
            before = (self._before if at < longest else b"") + data[max(at - longest, 0) : at]
            return b"\x1b[J" if before.endswith(_PAINTS) else clear.group()

        passed = _CLEARS.sub(cleared, data)
        self._before = (self._before + data[-longest:])[-longest:]
        return passed.replace(b"\x18", b"\x1b\\")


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
    with 1000, 1001, 1002, 1003 and 2004, and RIS; and whether it draws on a screen of its own, 47,
    1047 and 1049. Reads what WindowOpsFilter passed on, which
    holds back a sequence that a piece cut in two, Horda's own text too.

    A program that wants them read wrong can have them so, as it could take the mouse anyway: the
    keys that a wheel or a paste then types go to it alone, and a paste never ends early, see
    horda.ui.terminal_input.paste_text.
    """

    def __init__(self) -> None:
        self.mouse = False
        """Whether a click or the wheel goes to the program, rather than to qtermwidget."""
        self.bracketed_paste = False
        self.own_screen = False
        """Whether the program draws on a screen of its own, which has no history."""
        self._on = dict.fromkeys((*_MOUSE_MODES, BRACKETED_PASTE, *_OWN_SCREEN), False)
        self._saved = dict(self._on)

    def __call__(self, data: bytes) -> None:
        for change in _MODE_CHANGE.finditer(data):
            action = change.group(2)
            if action is None:  # RIS: every mode off, also as saved
                self.mouse = self.bracketed_paste = self.own_screen = False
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
        elif mode in _OWN_SCREEN:
            self.own_screen = on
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

_STATUS = re.compile(rb"\x1b\]7501;([^\x07\x1b]*)(?:\x07|\x1b\\)|\x1b\[c|\x1b\[>q\x1b\[[0-9;]*H")
"""A report, `OSC 7501 ; … ST`, or the question whether the terminal knows them, `OSC 7501 ; ?`;
or what tmux prints as it attaches only after that question, if it asks it: `CSI c`, or for 3.2 and
3.3, which ask no `CSI c`, the cursor's place right after XTVERSION (R_tmux_escape)."""
_UNFINISHED_STATUS = re.compile(
    rb"\x1b(?:\](?:7(?:5(?:0(?:1(?:;[^\x07\x1b]*\x1b?)?)?)?)?)?"
    rb"|\[(?:>(?:q(?:\x1b(?:\[[0-9;]*)?)?)?)?)?"
)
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
    Status, or None once there is none. `on_outdated` is called once tmux printed what comes only
    after that question, see _STATUS, without asking it: a tmux before 3.9, which passes on
    nothing. Once a connection, see `restart`.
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
        """Whether tmux asked about OSC 7501 before what follows it; None until either came."""
        self.status: Status | None = None
        """What the program said last, as `on_status` got it."""

    def __call__(self, data: bytes) -> None:
        text, self._held = self._held + data, b""
        if b"\x1b" not in text:
            return
        end = 0
        for match in _STATUS.finditer(text):
            end, body = match.end(), match.group(1)
            if body is None:  # what follows the question
                if self._asked is None:
                    self._asked = False
                    self._on_outdated()
            elif body == b"?":
                self._asked = True
                self._answer(ANSWER)
            else:
                self._report(body)
        for at in sorted({text.rfind(start, end) for start in (b"\x1b]", b"\x1b[>q", b"\x1b")}):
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


_ASKS_VERSION = b"\x1b[>q"
"""XTVERSION, which tmux asks as it attaches, from 3.2 on, the first that reads extended keys."""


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
        """Whether the program reads a key as `CSI 27 ; 1 u`, Escape: whether it is a tmux that
        asked _ASKS_VERSION. See horda.ui.terminal_input.own_key."""
        self._end = b""
        """The last bytes that it printed, in which that question may have started."""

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
        self.extended_keys, self._end = False, b""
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
            if not self.extended_keys:
                printed = self._end + data
                self.extended_keys = _ASKS_VERSION in printed
                self._end = printed[1 - len(_ASKS_VERSION) :]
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
