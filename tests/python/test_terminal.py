"""A program's life in its pty, and what Horda reads out of what it prints, without the window."""

import base64
import os
import signal
from pathlib import Path

import pytest

from horda.terminal import (
    ANSWER,
    MOST_SEQUENCE_BYTES,
    MOST_STATUS_BYTES,
    MOST_TITLE_BYTES,
    MOST_UNSENT,
    TITLE_LENGTH,
    ModeReader,
    Program,
    Status,
    StatusReader,
    TitleReader,
    WindowOpsFilter,
    plain_title,
    read_status,
    rectangle_text,
)
from tests.support.desktop import wait_until


def test_a_rectangle_copies_its_lines_without_the_margins_that_they_share():
    def rectangle(*lines: str) -> str:
        return rectangle_text([list(line) for line in lines])

    # The indent within stays, and the blank line between; the spaces at the ends, the indent
    # that all share and the blank lines around go.
    assert rectangle("   ", "  def f():  ", "      return 1", "   ", "  def g():", " ") == (
        "def f():\n    return 1\n\ndef g():"
    )
    assert rectangle("x  ", "  y") == "x\n  y"
    assert rectangle("   ", "  ") == ""
    assert rectangle_text([]) == ""
    # A wide character's right half, cut off at the left edge, is a space; a whole one is itself.
    assert rectangle_text([["", "a"], [" ", "界", "", "b"], [" ", " ", "c"]]) == "a\n界b\n c"


def test_reads_what_a_program_says_it_does_also_cut_between_pieces():
    """Only a change counts."""
    statuses: list[Status | None] = []
    read = StatusReader(lambda data: None, statuses.append, lambda: None)
    read(b"plain text, \x1b[1mbold\x1b[0m and a \x1b]2;title\x07")
    asked = base64.b64encode(b"Are you sure?").decode().rstrip("=")
    read(b"\x1b]7501;state=working:app=claude-code\x1b\\ and ")
    read(b"\x1b]7501;state=blocked:kind=question:msg=" + asked.encode() + b"\x07")
    read(b"\x1b]7501;state=blocked:kind=question:msg=" + asked.encode() + b"\x07")
    read(b"\x1b]7501;state=clear\x1b\\")
    assert statuses == [
        Status("working", app="claude-code"),
        Status("blocked", "question", message="Are you sure?"),
        None,
    ]
    # Cut anywhere, a report waits for the rest.
    whole = b"before \x1b]7501;state=done:app=pi\x1b\\ after"
    for cut in range(1, len(whole)):
        got: list[Status | None] = []
        read = StatusReader(lambda data: None, got.append, lambda: None)
        read(whole[:cut])
        read(whole[cut:])
        assert got == [Status("done", app="pi")]
    # One longer than the spec allows is dropped rather than held without end.
    got = []
    read = StatusReader(lambda data: None, got.append, lambda: None)
    read(b"\x1b]7501;state=working:msg=" + b"QUFB" * (MOST_STATUS_BYTES // 4))
    read(b"\x1b\\")
    assert got == []


def test_answers_tmuxs_question_and_tells_of_a_tmux_that_asks_none():
    """tmux asks its questions as it attaches; from 3.9 on, whether the terminal knows OSC 7501
    among them, before `CSI c`, and it tells nothing of it until answered."""
    answers: list[bytes] = []
    outdated: list[bool] = []
    read = StatusReader(answers.append, lambda status: None, lambda: outdated.append(True))
    read(b"\x1b[>c\x1b[>q\x1b[?2026$p\x1b]7501;?\x1b\\\x1b]10;?\x1b\\\x1b]11;?\x1b\\\x1b[c")
    assert (answers, outdated) == ([ANSWER], [])
    # One before 3.9 asks the rest alone; `CSI c` may come cut in two. Once a connection.
    read = StatusReader(answers.append, lambda status: None, lambda: outdated.append(True))
    read(b"\x1b[>c\x1b[>q\x1b]10;?\x1b\\\x1b[")
    read(b"c and drawn, \x1b[c")
    assert (answers, outdated) == ([ANSWER], [True])
    read.restart()
    read(b"\x1b[c")
    assert outdated == [True, True]


def test_tells_of_every_tmux_before_3_9_by_what_it_prints_as_it_attaches():
    """As each printed it, see R_tmux_escape: 3.2 and 3.3 ask no `CSI c`. Cut anywhere, too."""
    colours = b"\x1b]10;?\x1b\\\x1b]11;?\x1b\\"
    drawn = b"\x1b[2;1H\x1b[?25l\x1b[Hshown\x1b[K\r\n"
    for questions, old in (
        (b"\x1b[c\x1b[1337n\x1b(B\x1b[m", True),  # 3.1c
        (b"\x1b[>c\x1b[>q", True),  # 3.2a and 3.3a
        (b"\x1b[c\x1b[>c\x1b[>q" + colours, True),  # 3.4 to 3.6
        (b"\x1b[c\x1b[>c\x1b[>q\x1b[?2026$p" + colours, True),  # 3.8
        (b"\x1b[>c\x1b[>q\x1b[?2026$p\x1b]7501;?\x1b\\" + colours + b"\x1b[c", False),  # 3.9
    ):
        whole = b"\x1b[1;1H\x1b[1;24r" + questions + drawn
        for cut in range(len(whole)):
            outdated: list[bool] = []
            answers: list[bytes] = []
            read = StatusReader(answers.append, lambda _: None, lambda o=outdated: o.append(True))
            read(whole[:cut])
            read(whole[cut:])
            assert (outdated, answers) == (([True], []) if old else ([], [ANSWER])), (whole, cut)
        read.restart()
        outdated.clear()
        for at in range(len(whole)):
            read(whole[at : at + 1])
        assert outdated == ([True] if old else [])


def test_what_a_program_said_goes_with_tmux_but_for_done_or_error():
    """Which stay until the user has seen them, see TabView.report."""
    statuses: list[Status | None] = []
    read = StatusReader(lambda data: None, statuses.append, lambda: None)
    for state in ("working", "blocked", "done", "error"):
        read(f"\x1b]7501;state={state}\x07".encode())
        read.ended()
        assert read.status == (Status(state) if state in ("done", "error") else None)


def test_reads_a_report_as_the_spec_says_and_ignores_one_that_breaks_its_rules():
    """The VM's words: R_program_status has the rules."""

    def encoded(text: str) -> str:
        return base64.b64encode(text.encode()).decode()

    assert read_status("state=working") == Status("working")
    said = f" state = blocked : kind=auth : app=gh : bogus : =x : app=g!h : msg={encoded('Log in')}"
    assert read_status(said) == Status("blocked", "auth", "gh", "Log in")
    # A kind only while blocked, and only one it knows; a name only of the characters it may have.
    assert read_status("state=working:kind=auth") == Status("working")
    assert read_status("state=blocked:kind=coffee") == Status("blocked")
    assert read_status("state=done:app=claude code") == Status("done")
    # The last pair of a key; keys it doesn't know don't count.
    assert read_status("state=idle:state=error:progress=40:title=eA") == Status("error")
    assert read_status("state=clear:app=make") is None
    # The message as one line of plain text, which reads as it is, padded or not.
    message = encoded("Fixed \u202ethe <b>cart</b>  now")
    sneaky = read_status(f"state=done:msg={message}")
    assert sneaky == Status("done", message="Fixed the <b>cart</b> now")
    assert read_status("state=done:msg=b2s=") == read_status("state=done:msg=b2s")
    long = "x" * (TITLE_LENGTH + 50)
    cut = Status("done", message=long[:TITLE_LENGTH])
    assert read_status(f"state=done:msg={encoded(long)}") == cut
    for body in [
        "",
        "kind=auth",
        "state=sleeping",
        "state=working:id=build",
        "state=working:" + "k" * 17 + "=1",
        "state=working:app=" + "a" * 33,
        "state=working:msg=" + "QUFB" * 700,
        "state=working:msg=" + encoded("x" * 2049),
        "state=working:msg=QQ-_",
        "state=working:msg=" + encoded("two\nlines"),
        "state=working:msg=" + encoded("\x9b2J"),
        "state=working:msg=/w",
    ]:
        with pytest.raises(ValueError):
            read_status(body)


class Started:
    """A program, as `sh` runs `script`, in a pseudo-terminal, with what it printed and how it
    ended."""

    def __init__(self, script: str, typed_ahead: bytes = b"") -> None:
        self.printed = b""
        self.ended: list[int] = []
        self.program = Program(60, 12, self._took, self.ended.append)
        if typed_ahead:
            self.program.hold_keys()
            self.program.write(typed_ahead)
        self.program.start(["sh", "-c", script])

    def _took(self, data: bytes) -> None:
        self.printed += data

    @property
    def lines(self) -> list[str]:
        return self.printed.decode().splitlines()


def test_ends_after_handing_on_what_it_printed_last():
    started = Started("printf 'last words'; exit 3")
    wait_until(lambda: started.ended)
    assert os.waitstatus_to_exitcode(started.ended[0]) == 3
    assert started.printed == b"last words"
    assert not started.program.running


def test_hanging_up_ends_it():
    started = Started("exec sleep 30")
    started.program.hang_up()
    wait_until(lambda: started.ended)
    assert os.waitstatus_to_exitcode(started.ended[0]) == -signal.SIGHUP


def test_the_program_of_a_closed_terminal_is_reaped_all_the_same():
    """Else it stays a zombie for as long as Horda runs. A zombie keeps its folder in /proc."""
    started = Started("echo $$; exec sleep 30")
    wait_until(lambda: started.printed.endswith(b"\n"))
    pid = int(started.lines[0])
    started.program.close()
    wait_until(lambda: not Path(f"/proc/{pid}").exists())
    assert started.ended == []


def test_keys_typed_before_the_program_wait_for_it():
    started = Started('sleep 0.3; read line; echo "got $line"', typed_ahead=b"typed ahead\r")
    wait_until(lambda: started.ended)
    assert started.lines[-1] == "got typed ahead"


def test_knows_a_tmux_that_reads_extended_keys_by_its_question_also_cut_in_two():
    """tmux before 3.2 doesn't ask, and gets a plain ESC for Escape."""
    asks = "printf '\\033[>c\\033[>'; sleep 0.2; printf 'q'"
    for script, reads in ((asks, True), ("printf '\\033[>c\\033[c'", False)):
        started = Started(f"{script}; echo asked; sleep 60")
        wait_until(lambda started=started: b"asked" in started.printed)
        assert started.program.extended_keys == reads
        started.program.close()


def test_the_pty_is_the_programs_terminal_and_tells_it_of_a_resize():
    script = 'echo "$TERM"; ps -o tty= -p $$; trap "stty size" WINCH; echo ready'
    started = Started(f"{script}; while :; do sleep 0.05; done")
    wait_until(lambda: "ready" in started.lines)
    term, tty, _ = started.lines
    assert term == "xterm-256color" and tty.startswith("pts/")
    started.program.resize(40, 10, 400, 200)
    wait_until(lambda: started.lines[-1] == "10 40")
    started.program.close()
    assert not started.program.running


def test_keeps_a_title_as_one_line_that_reads_as_it_is():
    """The VM's words: without controls, without what turns the text around, and not too long."""
    assert plain_title("  ✳ Fix\tthe <b>cart</b>\u202e\r\n") == "✳ Fix the <b>cart</b>"
    assert plain_title("x" * 1000) == "x" * TITLE_LENGTH


def test_reads_the_titles_out_of_what_a_program_prints_also_cut_between_pieces():
    """For qtermwidget, which keeps the title to itself, see horda.ui.qterm_view."""
    read = TitleReader()
    assert read(b"plain text") is None
    assert read(b"\x1b]2;first\x07 and \x1b]0;second\x1b\\ after") == "second"
    # Cut anywhere, the title waits for the rest.
    whole = b"before \x1b]2;Fix the cart\x1b\\ after"
    for cut in range(1, len(whole)):
        read = TitleReader()
        assert (read(whole[:cut]), read(whole[cut:])) in (
            (None, "Fix the cart"),
            ("Fix the cart", None),
        )
    # Other OSCs, such as a question for the colours, are no title.
    assert TitleReader()(b"\x1b]11;?\x07\x1b]1;icon\x07") is None
    # A title longer than any shown is dropped rather than held without end.
    read = TitleReader()
    assert read(b"\x1b]2;" + b"x" * (MOST_TITLE_BYTES + 1)) is None
    assert read(b"\x07") is None


def test_keys_that_a_program_never_reads_are_dropped_past_a_limit_and_told_of_once():
    dropped: list[bool] = []
    program = Program(60, 12, lambda data: None, lambda status: None, lambda: dropped.append(True))
    program.start(["sleep", "30"])
    for _ in range(3):
        program.write(b"x" * MOST_UNSENT)
    assert len(dropped) == 1
    program.close()


def test_makes_the_window_operations_nothing_for_qtermwidget_also_cut_between_pieces():
    """A VM's `CSI 8 ; lines ; columns t` would make qtermwidget's screen as large, see
    horda.ui.qterm_view."""
    sift = WindowOpsFilter()
    assert sift(b"\x1b[1mbold\x1b[0m and text") == b"\x1b[1mbold\x1b[0m and text"
    assert sift(b"a\x1b[8;20000;20000tb") == b"a\x1b[8;20000;20000}b"
    # What qtermwidget reads in the middle of one: controls, which it carries out, DEL, which it
    # skips, `:` for `;`, `$`; and CSI as U+009B.
    for op in (
        b"\x1b[8;100\n;100t",
        b"\x1b[8;1\x7f00;100t",
        b"\x1b[8:100:100t",
        b"\x1b[8;100;100$t",
        b"\xc2\x9b8;100;100t",
    ):
        assert WindowOpsFilter()(op) == op[:-1] + b"}"
    # Kept whole, it joins nothing: qtermwidget ends `CSI 8` at U+009B, and prints what follows.
    joined = b"\x1b[8\xc2\x9b1t;9999;9999t"
    assert WindowOpsFilter()(joined) == b"\x1b[8\xc2\x9b1};9999;9999t"
    # Cut anywhere, it waits for the rest: also U+009B, cut between its bytes.
    whole = b"up \x1b[8;20000;20000t down \xc2\x9b8;9;9t end \xc2\xa0"
    made_nothing = b"up \x1b[8;20000;20000} down \xc2\x9b8;9;9} end \xc2\xa0"
    for cut in range(1, len(whole)):
        sift = WindowOpsFilter()
        assert sift(whole[:cut]) + sift(whole[cut:]) == made_nothing
    # A sequence longer than any is held no longer, but ended, so that what follows is text.
    sift = WindowOpsFilter()
    endless = b"\x1b[8;" + b"1" * MOST_SEQUENCE_BYTES
    assert sift(endless) == endless + b"}"
    assert sift(b";9;9t") == b";9;9t"


def test_reads_the_mouse_and_bracketed_paste_as_qtermwidget_sets_them():
    modes = ModeReader()
    modes(b"\x1b[?1000;1006h")
    assert modes.mouse and not modes.bracketed_paste
    modes(b"\x1b[?2004h\x1b[?1001l")  # turning off any of 1000 to 1003 turns the mouse off
    assert not modes.mouse and modes.bracketed_paste
    modes(b"\x1b[?1002h\x1b[?1002s\x1b[?1002l")
    assert not modes.mouse
    modes(b"\x1b[?1002r")
    assert modes.mouse
    modes(b"\x1b[?1002l\x1b[?1001h")  # which qtermwidget ignores
    assert not modes.mouse
    modes(b"\x1b[?1003h\x1b[?1003s\x1bc")  # RIS: all off, also as saved
    assert not modes.mouse and not modes.bracketed_paste
    modes(b"\x1b[?1003r")
    assert not modes.mouse
    modes(b"\xc2\x9b?2004h")
    assert modes.bracketed_paste
    modes(b"\x1b[?" + b"1" * 5000 + b"l")  # a number too long for int() breaks nothing
    assert modes.bracketed_paste
