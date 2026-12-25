"""A terminal of Horda's own, without the window: what tmux draws in it, cell by cell as tmux means
it, what pyte would misread, and the program's life in its pty."""

import base64
import os
import shutil
import signal
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from pyte import graphics
from pyte.screens import Char

from horda import shell
from horda.terminal import (
    ANSWER,
    MOST_LINK,
    MOST_SEQUENCE_BYTES,
    MOST_STATUS_BYTES,
    MOST_TITLE_BYTES,
    MOST_UNSENT,
    TITLE_LENGTH,
    ModeReader,
    Program,
    Status,
    StatusReader,
    Terminal,
    TitleReader,
    WindowOpsFilter,
    read_status,
    rectangle_text,
)
from tests.boxes import tmux_passes_status
from tests.desktop import wait_until

COLUMNS, LINES = 60, 12

Tmux = Callable[..., str]

_NAMES = ("black", "red", "green", "brown", "blue", "magenta", "cyan", "white")
_PALETTE = {name: i for i, name in enumerate(_NAMES)}
_PALETTE |= {f"bright{name}": i + 8 for i, name in enumerate(_NAMES)}
_PALETTE |= {graphics.FG_BG_256[i]: i for i in range(16)}
"""tmux draws colour 1 as `CSI 31 m`, which pyte names `red`; `capture-pane` as `CSI 38;5;1 m`."""


@pytest.fixture
def tmux(monkeypatch: pytest.MonkeyPatch) -> Iterator[Tmux]:
    """A tmux server of the test's own, with no config, ended after it; its folder short, as a
    socket's path can't be long."""
    folder = Path(tempfile.mkdtemp(prefix="horda-tmux-"))
    monkeypatch.setenv("TMUX_TMPDIR", str(folder))
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("SHELL", "/bin/sh")
    monkeypatch.setenv("ENV", "")

    def run(*args: str) -> str:
        return subprocess.run(["tmux", *args], check=True, capture_output=True, text=True).stdout

    yield run
    subprocess.run(["tmux", "kill-server"], capture_output=True)
    shutil.rmtree(folder, ignore_errors=True)


def attached(
    tmux: Tmux,
    *options: str,
    on_outdated: Callable[[], None] = lambda: None,
    client: tuple[str, ...] = (),
) -> Terminal:
    """A terminal that shows the session `t`, attached as Horda attaches; `options` are tmux's
    server's, `client` the client's own flags. Its shell starts in `/`, so that its prompt is one
    line, wherever the tests run: the path of a worktree wraps it."""
    size = ["-x", str(COLUMNS), "-y", str(LINES)]
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-c", "/", *size)
    for option in options:
        tmux("set", "-s", *option.split())
    terminal = Terminal(COLUMNS, LINES, lambda: None, lambda status: None, on_outdated=on_outdated)
    options_set = [";", "set", "status", "off", ";", "set", "mouse", "on"]
    options_set += [";", "set", "set-titles", "on", ";", "set", "set-titles-string", shell.TITLE]
    terminal.start(["tmux", *client, "attach", "-t", "t", *options_set])
    wait_until(lambda: terminal.screen.display[0].strip())
    return terminal


def run(tmux: Tmux, command: str) -> None:
    tmux("send-keys", "-t", "t", "-l", command)
    tmux("send-keys", "-t", "t", "Enter")


def differences(terminal: Terminal, tmux: Tmux) -> list[str]:
    """Where the terminal shows other than tmux has the pane, `capture-pane -e`, drawn into a
    screen of its own: text, colours and styles, and the cursor. A colour of the palette is the
    same however it is named; a blank's foreground, which no one sees, doesn't count."""
    screen = terminal.screen
    ours = Terminal(screen.columns, screen.lines, lambda: None, lambda status: None)
    captured = tmux("capture-pane", "-p", "-e", "-N", "-t", "t").split("\n")[: screen.lines]
    # Each line goes on in the colours that the one before it ended in.
    ours.feed(b"\x1b[0m")
    for y, line in enumerate(captured):
        ours.feed(f"\x1b[{y + 1};1H{line}".encode())
    found = []
    for y in range(screen.lines):
        for x in range(screen.columns):
            shown, meant = screen.buffer[y][x], ours.screen.buffer[y][x]
            if not _alike(shown, meant):
                found.append(f"({x}, {y}): {shown} where tmux has {meant}")
    cursor = tmux("display", "-p", "-t", "t", "#{cursor_x} #{cursor_y}").split()
    if [str(screen.cursor.x), str(screen.cursor.y)] != cursor:
        found.append(f"the cursor at {screen.cursor.x}, {screen.cursor.y}, tmux's at {cursor}")
    return found


def _alike(shown: Char, meant: Char) -> bool:
    def colour(value: str) -> str:
        return str(_PALETTE.get(value, value))

    styles = ("bold", "italics", "underscore", "strikethrough", "reverse")
    if shown.data != meant.data or colour(shown.bg) != colour(meant.bg):
        return False
    if any(getattr(shown, style) != getattr(meant, style) for style in styles):
        return False
    blank = not shown.data.strip() and not (shown.reverse or shown.underscore)
    return blank or colour(shown.fg) == colour(meant.fg)


def as_tmux_has_it(terminal: Terminal, tmux: Tmux) -> None:
    found: list[str] = []

    def alike() -> bool:
        found[:] = differences(terminal, tmux)
        return not found

    try:
        wait_until(alike)
    except AssertionError:
        pytest.fail("\n".join(found[:10]))


def test_draws_what_tmux_draws(tmux):
    terminal = attached(tmux)
    as_tmux_has_it(terminal, tmux)
    run(
        tmux,
        "printf '\\033[1;31mbold red\\033[0m \\033[4;92munder\\033[0m \\033[7mreverse\\033[0m\\n'",
    )
    run(tmux, "for i in 0 9 100 200 255; do printf '\\033[38;5;%sm%s ' $i $i; done; echo")
    run(tmux, "printf '\\033[38;2;255;100;0;48;2;0;0;128mtrue colour\\033[0m\\n'")
    run(tmux, "printf 'a\\344\\270\\255\\346\\226\\207b \\342\\217\\272 ok\\n'")  # 中文, ⏺
    as_tmux_has_it(terminal, tmux)
    run(tmux, "clear; seq 1 3000")
    as_tmux_has_it(terminal, tmux)
    terminal.close()


def test_scrolls_as_tmux_does_with_the_background_that_is_set(tmux):
    """tmux scrolls a region with SU and SD, which pyte lacks, and counts on the background colour
    filling the lines that come in, as xterm's does (`bce`)."""
    terminal = attached(tmux)
    run(tmux, "clear; seq 1 11; printf '\\033[44m\\033[3;9r\\033[2S\\033[1T\\033[r\\033[0m'")
    as_tmux_has_it(terminal, tmux)
    run(tmux, "clear; printf '\\033[44m'; seq 1 20; printf '\\033[0m'")
    as_tmux_has_it(terminal, tmux)
    terminal.close()


def test_a_config_that_asks_for_extended_keys_underlines_nothing(tmux):
    """tmux then sends `CSI > 4 ; 2 m`, which pyte would read as SGR 4."""
    terminal = attached(tmux, "extended-keys always")
    run(tmux, "echo plain")
    as_tmux_has_it(terminal, tmux)
    terminal.close()


def test_a_resize_reaches_the_program(tmux):
    terminal = attached(tmux)
    run(tmux, "seq 1 30")
    terminal.resize(40, 8, 400, 160)
    wait_until(
        lambda: tmux("display", "-p", "-t", "t", "#{window_width} #{window_height}") == "40 8\n"
    )
    as_tmux_has_it(terminal, tmux)
    terminal.close()


def test_tmux_passes_on_the_panes_title_but_never_the_host_name(tmux):
    terminal = attached(tmux)
    run(tmux, "printf '\\033]2;%s\\007' 'Fix the cart'")
    wait_until(lambda: terminal.title == "Fix the cart")
    # Every pane's title until a program sets one.
    host = tmux("display", "-p", "-t", "t", "#{host}").strip()
    tmux("select-pane", "-t", "t", "-T", host)
    wait_until(lambda: terminal.title == "")
    run(tmux, "printf '\\033]2;%s\\007' 'Tests pass'")
    wait_until(lambda: terminal.title == "Tests pass")
    # The program's, which tmux is here: gone with it.
    tmux("kill-server")
    wait_until(lambda: not terminal.running)
    assert terminal.title == ""


def test_hears_through_tmux_what_the_panes_program_says_it_does(tmux):
    """tmux 3.9 asks the terminal whether it knows OSC 7501, and then passes on what the program
    in the pane says. One before asks only what the terminal is, and passes on only what it is
    given wrapped for it, with `allow-passthrough on`. See R_program_status."""
    outdated: list[bool] = []
    terminal = attached(tmux, on_outdated=lambda: outdated.append(True))
    run(tmux, "echo ready")
    wait_until(lambda: "ready" in text(terminal).splitlines()[-2:])
    if tmux_passes_status():
        assert not outdated
        run(tmux, "printf '\\033]7501;%s\\033\\\\' state=working:app=make")
    else:
        assert outdated == [True]
        tmux("set", "-g", "allow-passthrough", "on")
        wrapped = "printf '\\033Ptmux;\\033\\033]7501;%s\\033\\033\\\\\\033\\\\'"
        run(tmux, f"{wrapped} state=working:app=make")
    wait_until(lambda: terminal.status == Status("working", app="make"))
    tmux("kill-server")
    wait_until(lambda: not terminal.running)
    assert terminal.status is None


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
    """For both terminals, see horda.ui.qterm_view. Only a change counts."""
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


def text(terminal: Terminal) -> str:
    return "\n".join(line.rstrip() for line in terminal.screen.display).strip()


def test_keeps_the_title_as_one_line_that_reads_as_it_is():
    """The VM's words: without controls, without what turns the text around, and not too long."""
    titles: list[str] = []
    terminal = Terminal(20, 3, lambda: None, lambda status: None, on_titled=titles.append)
    terminal.feed("\x1b]2;  ✳ Fix\tthe <b>cart</b>‮\r\n\x07".encode())
    assert terminal.title == "✳ Fix the <b>cart</b>"
    # The same again, as tmux sends it: nothing new.
    terminal.feed("\x1b]0;✳ Fix the <b>cart</b>\x1b\\".encode())
    # An icon's name, and tmux's questions for the colours, are no titles.
    terminal.feed(b"\x1b]1;icon\x07\x1b]10;?\x07\x1b]11;?\x1b\\")
    assert titles == ["✳ Fix the <b>cart</b>"]
    terminal.feed(b"\x1b]2;" + b"x" * 1000 + b"\x07")
    assert terminal.title == "x" * TITLE_LENGTH
    assert text(terminal) == ""
    terminal.reset()
    assert terminal.title == "" and titles[-1] == ""


def test_leaves_out_what_pyte_would_misread():
    terminal = Terminal(20, 3, lambda: None, lambda status: None)
    terminal.feed(b"a\x1b[>4;2mb\x1b[2 qc\x1bPq#0;2;0;0;0~\x1b\\d\x1b_Gf=24;AAAA\x1b\\e")
    # Cut anywhere, also in the middle of a sequence; the C1 terminator as UTF-8 has it.
    for piece in (b"f\x1b[", b">4;2", b"mg\x1bP", b"inside", b"\x1b", b"\\h\x1b", b"_x\xc2\x9ci"):
        terminal.feed(piece)
    assert text(terminal) == "abcdefghi"
    assert not any(terminal.screen.buffer[0][x].underscore for x in range(9))


def test_tells_of_the_bell_once_a_piece_but_not_of_the_end_of_a_title():
    rang: list[None] = []
    terminal = Terminal(20, 3, lambda: None, lambda status: None, lambda: rang.append(None))
    terminal.feed(b"\x1b]2;title\x07\x1b]0;and icon\x07drawn")
    assert not rang
    terminal.feed(b"\x07\x07")
    assert len(rang) == 1
    terminal.feed(b"\x07")
    assert len(rang) == 2
    assert text(terminal) == "drawn"


def test_a_question_of_a_private_kind_breaks_nothing():
    """pyte's own handlers of these take no `private`, and its parser would end for good."""
    terminal = Terminal(20, 3, lambda: None, lambda status: None)
    terminal.feed(b"\x1b[?996n\x1b[?1;2m\x1b[?6nstill \x1b[1mdrawn")
    assert text(terminal) == "still drawn"
    assert terminal.screen.buffer[0][6].bold


def test_bright_colours_are_bright_never_bold():
    """pyte 0.8.0, Ubuntu's, makes SGR 90 to 97 the normal colour and bold; 0.8.2 doesn't."""
    terminal = Terminal(20, 3, lambda: None, lambda status: None)
    terminal.feed(b"\x1b[91;104mX\x1b[0;38;5;91;48;2;97;100;107mY\x1b[1;92;22;0;93mZ")
    x, y, z = (terminal.screen.buffer[0][column] for column in range(3))
    assert (x.fg, x.bg, x.bold) == ("brightred", "brightblue", False)
    assert (y.fg, y.bg, y.bold) == (graphics.FG_BG_256[91], "61646b", False)
    assert (z.fg, z.bold) == ("brightbrown", False)


def test_lines_scrolled_in_take_the_background():
    terminal = Terminal(4, 4, lambda: None, lambda status: None)
    terminal.feed(b"1\r\n2\r\n3\r\n4\x1b[44m\x1b[2S")
    assert [terminal.screen.buffer[y][0].bg for y in range(4)] == ["default"] * 2 + ["blue"] * 2
    assert text(terminal) == "3\n4"
    terminal.feed(b"\x1b[1T")
    assert terminal.screen.buffer[0][0].bg == "blue" and text(terminal).strip() == "3\n4"
    terminal.feed(b"\x1b[0m\x1b[4;1H\x1b[42m\n")
    assert terminal.screen.buffer[3][3].bg == "green"


PR = "https://example.com/pull/11"


def linked(terminal: Terminal, line: int) -> list[str | None]:
    screen = terminal.screen
    return [screen.link_at(x, line) for x in range(screen.columns)]


def test_keeps_a_link_in_its_cells_as_they_move_but_not_where_it_is_erased():
    """A link that a program sets, OSC 8, as Claude Code sets one, behind a text of its own."""
    terminal = Terminal(16, 4, lambda: None, lambda status: None)
    osc8 = f"\x1b]8;id=7;{PR}\x1b\\".encode()
    terminal.feed(b"\r\nsee " + osc8 + b"\x1b[34mPR\x1b[0m #11\x1b]8;;\x1b\\ now")
    assert text(terminal) == "see PR #11 now"
    assert linked(terminal, 1) == [None] * 4 + [PR] * 6 + [None] * 6
    # SGR 0 reset the colour, not the link.
    assert (
        terminal.screen.buffer[1][4].fg == "blue" and terminal.screen.buffer[1][7].fg == "default"
    )
    terminal.feed(b"\x1b[2;1H\x1b[2@")  # two cells inserted before it
    assert linked(terminal, 1) == [None] * 6 + [PR] * 6 + [None] * 4
    terminal.feed(b"\x1b[4;1H\n")  # a line scrolled in below
    assert linked(terminal, 0) == [None] * 6 + [PR] * 6 + [None] * 4
    terminal.feed(b"\x1b[1;9H\x1b[K")
    assert linked(terminal, 0) == [None] * 6 + [PR] * 2 + [None] * 8
    # Erasing while a link is set, and the lines that scroll in, have none.
    terminal.feed(b"\x1b]8;;https://example.com/b\x07\x1b[44m\x1b[2J\x1b[4;1H\nx")
    assert linked(terminal, 3) == ["https://example.com/b"] + [None] * 15
    assert not any(any(linked(terminal, y)) for y in range(3))
    # A lost connection leaves no link set.
    terminal.reset()
    terminal.feed(b"y")
    assert linked(terminal, 3)[:2] == ["https://example.com/b", None]


def test_reads_a_link_cut_between_pieces_and_drops_one_too_long():
    terminal = Terminal(20, 3, lambda: None, lambda status: None)
    for piece in (b"a\x1b", b"]8", b";;https://exa", b"mple.com/c\x1b", b"\\b\x1b]8;;", b"\x07c"):
        terminal.feed(piece)
    # OSC as C1, in UTF-8; and one without the `;` after its params, which changes nothing.
    terminal.feed(b"\xc2\x9d8;;https://example.com/d\xc2\x9cd\x1b]8;https://example.com/e\x07e")
    assert text(terminal) == "abcde"
    assert (
        linked(terminal, 0)[:5]
        == [None, "https://example.com/c", None] + ["https://example.com/d"] * 2
    )
    # Too long to keep: it ends the one before, and leaves nothing on the screen.
    terminal.feed(b"\x1b]8;;https://example.com/f" + b"x" * MOST_LINK)
    terminal.feed(b"x" * 100 + b"\x07f")
    assert text(terminal) == "abcdef"
    assert linked(terminal, 0)[5] is None


def test_tmux_passes_a_link_on_to_a_terminal_that_says_it_has_them(tmux):
    """As `shell.attach` says it, `-T hyperlinks`; else tmux drops the link (R_tmux)."""
    terminal = attached(tmux, client=("-T", "hyperlinks"))
    run(tmux, f"printf 'see \\033]8;;{PR}\\033\\\\PR #11\\033]8;;\\033\\\\ now\\n'")
    wait_until(lambda: any(PR in linked(terminal, y) for y in range(LINES)))
    line = next(y for y in range(LINES) if PR in linked(terminal, y))
    assert terminal.screen.display[line].rstrip() == "see PR #11 now"
    assert linked(terminal, line)[:12] == [None] * 4 + [PR] * 6 + [None] * 2
    terminal.close()


def test_fewer_lines_drop_those_below_the_cursor_first():
    """As a banner above the terminal takes some of its height: the screen keeps what it shows."""
    terminal = Terminal(10, 5, lambda: None, lambda status: None)
    terminal.feed(b"last\r\nwords")
    terminal.resize(10, 3, 100, 30)
    assert text(terminal) == "last\nwords"
    terminal.resize(10, 5, 100, 50)
    assert text(terminal) == "last\nwords"
    # With the cursor on the last line, the top ones go, as pyte has it.
    terminal.feed(b"\r\n1\r\n2\r\n3")
    terminal.resize(10, 3, 100, 30)
    assert text(terminal) == "1\n2\n3"


def started(
    argv: list[str], columns: int = COLUMNS, lines: int = LINES
) -> tuple[Terminal, list[int]]:
    ended: list[int] = []
    terminal = Terminal(columns, lines, lambda: None, ended.append)
    terminal.start(argv)
    return terminal, ended


def test_ends_after_drawing_what_it_printed_last():
    terminal, ended = started(["sh", "-c", "printf 'last words'; exit 3"])
    wait_until(lambda: ended)
    assert os.waitstatus_to_exitcode(ended[0]) == 3
    assert text(terminal) == "last words"
    assert not terminal.running


def test_hanging_up_ends_it():
    terminal, ended = started(["sleep", "30"])
    terminal.hang_up()
    wait_until(lambda: ended)
    assert os.waitstatus_to_exitcode(ended[0]) == -signal.SIGHUP


def test_the_program_of_a_closed_terminal_is_reaped_all_the_same():
    """Else it stays a zombie for as long as Horda runs. A zombie keeps its folder in /proc."""
    terminal, ended = started(["sh", "-c", "echo $$; exec sleep 30"])
    wait_until(lambda: text(terminal).strip().isdigit())
    pid = int(text(terminal))
    terminal.close()
    wait_until(lambda: not Path(f"/proc/{pid}").exists())
    assert ended == []


def test_keys_typed_before_the_program_wait_for_it():
    ended: list[int] = []
    terminal = Terminal(COLUMNS, LINES, lambda: None, ended.append)
    terminal.hold_keys()
    terminal.write(b"typed ahead\r")
    terminal.start(["sh", "-c", 'sleep 0.3; read line; echo "got $line"'])
    wait_until(lambda: ended)
    assert text(terminal) == "got typed ahead"


def test_knows_a_tmux_that_reads_extended_keys_by_its_question_also_cut_in_two():
    """tmux before 3.2 doesn't ask, and gets a plain ESC for Escape."""
    asks = "printf '\\033[>c\\033[>'; sleep 0.2; printf 'q'"
    for script, reads in ((asks, True), ("printf '\\033[>c\\033[c'", False)):
        terminal, _ = started(["sh", "-c", f"{script}; echo asked; sleep 60"])
        wait_until(lambda terminal=terminal: "asked" in text(terminal))
        assert terminal.extended_keys == reads
        terminal.close()


def test_the_pty_is_the_programs_terminal_and_tells_it_of_a_resize():
    script = 'echo "$TERM"; ps -o tty= -p $$; trap "stty size" WINCH; echo ready'
    terminal, _ = started(["sh", "-c", f"{script}; while :; do sleep 0.05; done"])
    wait_until(lambda: "ready" in text(terminal))
    first, tty, _ = text(terminal).splitlines()
    assert first == "xterm-256color" and tty.startswith("pts/")
    terminal.resize(40, 10, 400, 200)
    wait_until(lambda: text(terminal).endswith("10 40"))
    terminal.close()
    wait_until(lambda: not terminal.running)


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
    program = Program(
        COLUMNS, LINES, lambda data: None, lambda status: None, lambda: dropped.append(True)
    )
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
