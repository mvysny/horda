"""What a terminal is, a QTermView, without a tab around it: qtermwidget, and what Horda does about
it, see D_qtermwidget and horda.ui.qterm_view. Terminals in the whole window are
test_terminal_tab.py's."""

import shlex
import shutil
import subprocess
import tempfile
import time
import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import (
    QClipboard,
    QFont,
    QFontInfo,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QRawFont,
    QWheelEvent,
)
from PySide6.QtWidgets import QVBoxLayout, QWidget

from horda import shell, themes
from horda.terminal import Status
from horda.ui import qtermwidget
from horda.ui.block_font import BLOCKS
from horda.ui.qterm_view import QTermView
from horda.ui.qtermwidget import screen_rows
from horda.ui.terminal_input import own_key
from tests.support.desktop import wait_until
from tests.support.hosts import tmux_passes_status

SHIFT = Qt.KeyboardModifier.ShiftModifier
CTRL = Qt.KeyboardModifier.ControlModifier
ALT = Qt.KeyboardModifier.AltModifier


@pytest.mark.parametrize(
    ("key", "held", "sent"),
    [
        (Qt.Key.Key_Backspace, None, b"\x7f"),
        (Qt.Key.Key_Backspace, CTRL, b"\x08"),
        (Qt.Key.Key_Backspace, ALT, b"\x1b\x7f"),
        (Qt.Key.Key_Space, CTRL, b"\x00"),
        (Qt.Key.Key_Space, None, None),
        (Qt.Key.Key_Return, SHIFT, b"\r"),
        (Qt.Key.Key_Return, None, None),
        (Qt.Key.Key_F1, None, None),
        (Qt.Key.Key_F1, CTRL, b"\x1b[1;5P"),
        (Qt.Key.Key_F4, SHIFT | ALT, b"\x1b[1;4S"),
        (Qt.Key.Key_Up, None, None),
        (Qt.Key.Key_Up, CTRL, None),
        (Qt.Key.Key_Up, SHIFT, b"\x1b[1;2A"),
        (Qt.Key.Key_End, SHIFT | CTRL, b"\x1b[1;6F"),
        (Qt.Key.Key_PageUp, SHIFT, b"\x1b[5;2~"),
        (Qt.Key.Key_A, CTRL, None),
        (Qt.Key.Key_Escape, ALT, None),
    ],
)
def test_sends_as_xterm_does_the_keys_that_qtermwidget_does_not(key, held, sent):
    """None: qtermwidget sends it."""
    pressed = QKeyEvent(QEvent.Type.KeyPress, key, held or Qt.KeyboardModifier.NoModifier)
    assert own_key(pressed, extended_keys=True) == sent


def test_escape_is_an_extended_key_where_the_program_reads_them():
    escape = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    bracket = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_BracketLeft, CTRL, "\x1b")
    for pressed in (escape, bracket):
        assert own_key(pressed, extended_keys=True) == b"\x1b[27;1u"
        assert own_key(pressed, extended_keys=False) is None


def width(character: str) -> int:
    """As wcwidth has it, for the characters below."""
    if unicodedata.combining(character):
        return 0
    return 2 if unicodedata.east_asian_width(character) in "WF" else 1


def test_lays_the_cells_of_qtermwidgets_text_out_again():
    """3 lines of 4 columns, and the one below them, as QTermWidget.text has them (R_qtermwidget).
    A line that wraps goes on in the next one, a wide character is written once, and a mark that
    joins the character before it is the same cell's."""
    shown = [["a", "b", " ", " "], ["漢", "", "e\u0301", "y"], ["z", " ", " ", " "]]
    # The line below them empty, or full of spaces, as an erase leaves it.
    assert screen_rows("ab\n漢e\u0301yz\n\n", 4, 3, width) == shown
    assert screen_rows("ab\n漢e\u0301yz\n    ", 4, 3, width) == shown
    # Unsure: a line that wrapped onto one of spaces alone, which the text doesn't show; and a
    # wide character across a line's end, which there never is.
    assert screen_rows("abcd\nx\n\n", 4, 3, width) is None
    assert screen_rows("abc漢\nx\n\n", 4, 3, width) is None


RAW = "stty -echo -icanon; echo ready; exec cat -v"
"""Shows what is typed to it as it comes, ESC as `^[`."""


@pytest.fixture
def run() -> Iterator[Callable[..., QTermView]]:
    """A QTermView of its own, shown, with a shell script running in it, without ssh or tmux in
    between: what it prints reaches qtermwidget as a VM's program may print it."""
    views: list[QTermView] = []

    def run_script(script: str, history: int = 0) -> QTermView:
        view = QTermView(history)
        view.resize(640, 400)
        view.show()
        view.start(["sh", "-c", script])
        views.append(view)
        return view

    yield run_script
    for view in views:
        if shiboken6.isValid(view):
            view.stop()
            shiboken6.delete(view)


def display(view: QTermView) -> QWidget:
    """qtermwidget's own widget, which takes the mouse."""
    native = view.focusProxy()
    assert native is not None
    shown = native.focusProxy()
    assert shown is not None
    return shown


def wheel(view: QTermView, clicks: int = 1) -> None:
    """One click of the wheel, up, or down with -1."""
    at = QPointF(20, 20)
    click = QWheelEvent(
        at,
        at,
        QPoint(),
        QPoint(0, 120 * clicks),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QGuiApplication.sendEvent(display(view), click)


def middle_click(view: QTermView) -> None:
    at = QPointF(20, 20)
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        click = QMouseEvent(
            kind,
            at,
            at,
            Qt.MouseButton.MiddleButton,
            Qt.MouseButton.MiddleButton
            if kind == QEvent.Type.MouseButtonPress
            else Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QGuiApplication.sendEvent(display(view), click)


def typed(view: QTermView, text: str) -> None:
    """Pastes `text`, and waits until the program shows it."""
    QGuiApplication.clipboard().setText(text)
    view.paste()
    wait_until(lambda: text in view.text())


def peak_memory() -> int:
    """The most memory that this process held since `forget_peak`, in kB."""
    status = Path("/proc/self/status").read_text()
    return int(next(line for line in status.splitlines() if line.startswith("VmHWM:")).split()[1])


def forget_peak() -> None:
    Path("/proc/self/clear_refs").write_text("5")


def test_what_a_program_prints_can_not_make_the_screen_any_size(run):
    """qtermwidget would take `CSI 8 ; lines ; columns t` as the size of its screen, up to 40959
    by 40959, until the size of its widget takes over again: gigabytes, for a moment, 375 MB
    here. Also with CSI as U+009B, and cut between pieces."""
    resize = r"printf '\033[8;5000;5000t\302\2338;5000;'; sleep 0.2; printf '5000t'"
    view = run(f"sleep 0.5; {resize}; echo printed; sleep 30")
    forget_peak()
    before = peak_memory()
    wait_until(lambda: "printed" in view.text())
    assert peak_memory() - before < 100_000
    assert view.screen_size != (5000, 5000)


def test_a_paste_can_not_end_bracketed_paste_early(run):
    """The clipboard may hold what a page of another VM's put there."""
    view = run(r"printf '\033[?2004h'; " + RAW)
    wait_until(lambda: "ready" in view.text())
    QGuiApplication.clipboard().setText("one\x1b[201~two \x1b[201\x1b[201~~three")
    view.paste()
    wait_until(lambda: "^[[200~one[201~two [201[201~~three^[[201~" in view.text())


def test_the_wheel_goes_to_a_program_that_takes_the_mouse_and_types_no_arrows_else(run):
    view = run(RAW)
    wait_until(lambda: "ready" in view.text())
    wheel(view)
    typed(view, "after the wheel")
    assert "^[" not in view.text()
    taking = run(r"printf '\033[?1000h'; " + RAW)
    wait_until(lambda: "ready" in taking.text())
    wheel(taking)
    wait_until(lambda: "^[[M" in taking.text())


def held_key(view: QTermView, key: Qt.Key, held: Qt.KeyboardModifier) -> None:
    QGuiApplication.sendEvent(display(view), QKeyEvent(QEvent.Type.KeyPress, key, held))


def mouse(
    view: QTermView,
    kind: QEvent.Type,
    column: float,
    line: float,
    held: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
) -> None:
    """The left button, or a move with it down, in the middle of a cell of what the terminal shows;
    halfway between two with half a column."""
    at = QPointF(1 + (column + 0.5) * view.cell_width, 1 + (line + 0.5) * view.cell_height)
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    button = none if kind == QEvent.Type.MouseMove else left
    down = none if kind == QEvent.Type.MouseButtonRelease else left
    event = QMouseEvent(kind, at, display(view).mapToGlobal(at), button, down, held)
    QGuiApplication.sendEvent(display(view), event)


def drag(
    view: QTermView,
    start: tuple[float, float],
    end: tuple[float, float],
    held: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
) -> None:
    mouse(view, QEvent.Type.MouseButtonPress, *start, held)
    mouse(view, QEvent.Type.MouseMove, *end, held)
    mouse(view, QEvent.Type.MouseButtonRelease, *end, held)


def copied(view: QTermView) -> str:
    QGuiApplication.clipboard().setText("")
    view.copy()
    return QGuiApplication.clipboard().text()


def line_of(view: QTermView, text: str) -> int:
    """The line of what the terminal shows that is this text."""
    return view.text().split("\n").index(text)


HISTORY = 200


def test_a_terminal_with_a_history_scrolls_by_the_wheel_and_shift_with_the_page_keys(run):
    """As under herdr-core, which leaves that to the terminal: see D_herdr_core. While the program
    prints, it stays where it was scrolled to, and a key typed goes back to the end."""
    view = run("stty -echo -icanon; seq 1 300; head -c 1 >/dev/null; echo more; " + RAW, HISTORY)
    wait_until(lambda: view.text().endswith("\n300"))
    first = int(view.text().split()[0])
    wheel(view)
    assert view.text().split()[0] == str(first - 5)
    wheel(view, -1)
    assert view.text().split()[0] == str(first)
    lines = view.screen_size[1]
    held_key(view, Qt.Key.Key_PageUp, SHIFT)
    held_key(view, Qt.Key.Key_PageUp, SHIFT)
    assert view.text().split()[0] == str(first - 2 * lines)
    view._program.write(b"x")  # as the program goes on by itself: typed, a key would scroll
    later = time.monotonic() + 0.5
    wait_until(lambda: time.monotonic() > later)
    assert view.text().split()[0] == str(first - 2 * lines)
    held_key(view, Qt.Key.Key_PageDown, SHIFT)
    held_key(view, Qt.Key.Key_PageDown, SHIFT)
    held_key(view, Qt.Key.Key_PageDown, SHIFT)
    wait_until(lambda: "300\nmore\nready" in view.text())
    held_key(view, Qt.Key.Key_PageUp, SHIFT)
    typed(view, "typed")
    assert "more\nready\ntyped" in view.text()
    assert "^[" not in view.text()


def test_a_program_on_a_screen_of_its_own_gets_shift_with_the_page_keys(run):
    view = run(r"seq 1 100; printf '\033[?1049h\033[H'; " + RAW, HISTORY)
    wait_until(lambda: view.text() == "ready")
    held_key(view, Qt.Key.Key_PageUp, SHIFT)
    wheel(view)
    wait_until(lambda: view.text() == "ready\n^[[5;2~")


def test_the_key_that_would_detach_never_gets_to_the_program(run):
    """Typed or pasted, and only where it would: tmux takes it for any other key."""
    for history, came in ((HISTORY, "ab"), (0, "a^^b")):
        view = run(RAW, history)
        wait_until(lambda view=view: "ready" in view.text())
        QGuiApplication.clipboard().setText("a\x1eb")
        view.paste()
        wait_until(lambda view=view, came=came: came in view.text())
        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_6, CTRL | SHIFT, "\x1e")
        QGuiApplication.sendEvent(display(view), event)
        QGuiApplication.clipboard().setText("c")
        view.paste()
        wait_until(lambda view=view: view.text().endswith("c"))
        assert view.text().count("^^") == (0 if history else 2)


def test_escape_is_escape_to_a_program_in_herdr_core_that_asks_for_the_terminals_version(run):
    """Claude Code asks it too, and isn't tmux, which reads another form of the key."""
    view = run(r"printf '\033[>q'; " + RAW, HISTORY)
    wait_until(lambda: "ready" in view.text())
    held_key(view, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    typed(view, "after")
    assert "^[after" in view.text()


FAR = "echo; echo 'see src/shop.py:42 there'; printf 'x%.0s' $(seq 1 200); echo; echo a漢b; "
"""Some lines, and among them one that wraps: where the text alone doesn't say where a line is."""


def test_the_cells_are_told_for_sure_also_scrolled_back_and_nothing_stays_selected(run):
    view = run(f"seq 1 50; {FAR} seq 1 100; sleep 60", HISTORY)
    wait_until(lambda: view.text().endswith("\n100"))
    native = view._native
    columns, lines = view.screen_size
    for back in (0, 80, 1000):
        native.scroll(back)
        rows = native.rows()
        assert rows is not None and len(rows) == lines
        assert all(len(row) == columns for row in rows)
        assert native.selected() is None and copied(view) == ""
    native.scroll(-1000)
    native.scroll(90)
    rows = native.rows()
    assert rows is not None
    [wide] = [row for row in rows if row[1] == "漢"]
    assert wide[:5] == ["a", "漢", "", "b", " "]
    whole = [row for row in rows if set(row) == {"x"}]
    assert len(whole) == 200 // columns
    # Narrower, a line of the history is as long as it was, and shown cut off.
    view.resize(view.width() // 2, view.height())
    wait_until(lambda: view.screen_size[0] < columns)
    rows = native.rows()
    assert rows is not None and all(len(row) == view.screen_size[0] for row in rows)


def test_looks_for_no_line_that_went_with_the_history(run):
    """The display hasn't heard yet that the program emptied it, as at each attach to herdr-core:
    qtermwidget would crash."""
    view = run("seq 1 300; read go; sleep 60", HISTORY)
    wait_until(lambda: view.text().endswith("\n300"))
    native = view._native
    top = native.top
    assert top > 100
    view.feed(b"\x1b[H\x1b[J\x1b[3J")
    looked = []

    def emptied() -> bool:
        looked.append((native.top, native.rows()))
        return native.top == 0

    wait_until(emptied)
    assert native.cells(top, top + 5) is None
    assert native.cells(-1, 2) is None


def test_a_path_is_found_scrolled_back_and_what_is_selected_stays_until_a_press_elsewhere(run):
    view = run(f"seq 1 100; {FAR} seq 1 40; sleep 60", HISTORY)
    wait_until(lambda: view.text().endswith("\n40"))
    pointed: list[tuple[str, ...]] = []
    view.pointed.connect(pointed.append)
    view._native.scroll(30)
    at = line_of(view, "see src/shop.py:42 there")

    def click(column: int, line: int) -> None:
        mouse(view, QEvent.Type.MouseButtonPress, column, line, SHIFT)
        mouse(view, QEvent.Type.MouseButtonRelease, column, line, SHIFT)

    click(8, at)
    assert pointed == [("src/shop.py:42",)]
    # Running text, selected by a drag with no key held, as nothing takes the mouse.
    drag(view, (3.5, at + 1), (7.5, at + 1))
    assert copied(view) == "xxxx"
    # The pointer over the path with Shift held: what is selected stays, and there is no hand.
    display(view)
    assert view._path_at(QPoint(9 * int(view.cell_width), at * view.cell_height + 5)) is None
    assert copied(view) == "xxxx"
    # A press on the path lets go of it, as any press elsewhere does.
    later = time.monotonic() + 0.6  # not to make it a triple click
    wait_until(lambda: time.monotonic() > later)
    click(8, at)
    assert pointed == [("src/shop.py:42",)] * 2


def test_a_rectangle_is_copied_scrolled_back_and_stays_selected_while_paths_are_looked_for(run):
    lines = "echo '  one   |'; echo '    two |'; echo; echo '  three |'; "
    view = run(f"seq 1 100; {FAR} {lines} seq 1 60; sleep 60", HISTORY)
    wait_until(lambda: view.text().endswith("\n60"))
    view._native.scroll(55)
    at = line_of(view, "  one   |")
    drag(view, (1, at), (6, at + 3), CTRL)
    assert copied(view) == "one\n  two\n\nthree"
    path = QPoint(9 * int(view.cell_width), (at - 6) * view.cell_height + 5)
    view._path_at(path)
    assert copied(view) == "one\n  two\n\nthree"


def test_select_all_copies_what_is_shown_scrolled_back_too(run):
    view = run("seq 1 100; sleep 60", HISTORY)
    wait_until(lambda: view.text().endswith("\n100"))
    view._native.scroll(20)
    shown = view.text()
    drag(view, (0, 0), (0, 0))  # from the first press on, qtermwidget's copy keeps line breaks
    view.select_all()
    assert copied(view).split() == shown.split()


def test_a_middle_click_pastes_what_is_selected_and_nothing_is_dropped_in(run):
    view = run(r"printf '\033[?2004h'; " + RAW)
    wait_until(lambda: "ready" in view.text())
    assert not display(view).acceptDrops()  # qtermwidget would type it unbracketed
    clipboard = QGuiApplication.clipboard()
    if not clipboard.supportsSelection():
        pytest.skip("this desktop has no selection to paste")
    clipboard.setText("picked\x1b[201~", QClipboard.Mode.Selection)
    middle_click(view)
    wait_until(lambda: "^[[200~picked[201~^[[201~" in view.text())


def test_its_program_ends_with_qtermwidget_also_without_a_stop(run):
    """As when a tab goes before it was closed: what the program prints later would go into a pty
    that Qt closed, whose number may be another file's by then."""
    view = run("sleep 0.3; echo late; sleep 30")
    assert view.running
    shiboken6.delete(view)
    assert not view.running
    later = time.monotonic() + 0.6
    wait_until(lambda: time.monotonic() > later)


def test_a_terminal_is_no_leftover_that_pyside_keeps_for_its_address(monkeypatch):
    """PySide has an object there already, of what was there: see U_pyside_leftover_wrapper."""
    calls = qtermwidget._library().calls
    create, left = calls["create"], []

    def create_where_something_was(*args: object) -> int:
        part = create(*args)
        left.append(shiboken6.wrapInstance(qtermwidget._whole(part), QObject))
        return part

    monkeypatch.setitem(calls, "create", create_where_something_was)
    view = QTermView()
    assert left and view._native.widget is not left[0]
    assert isinstance(view._native.widget, QWidget)
    shiboken6.delete(view)


def test_a_terminal_that_is_gone_leaves_nothing_that_pyside_keeps_for_its_address():
    """Also once `findChildren` gave its widget, after which PySide takes the window that was asked
    for the owner, and doesn't hear that the widget is gone: see U_pyside_leftover_wrapper."""
    window = QWidget()
    view = QTermView()
    QVBoxLayout(window).addWidget(view)
    widget = view._native.widget
    assert widget in window.findChildren(QWidget)
    view.deleteLater()
    wait_until(lambda: not shiboken6.isValid(view))
    kept = shiboken6.isValid(widget)  # apart, as pytest would crash printing the widget
    assert not kept
    shiboken6.delete(window)


@pytest.mark.parametrize("bold", ["", "\\033[1m"], ids=["regular", "bold"])
@pytest.mark.parametrize("family", ["Monospace", "DejaVu Sans Mono", "Noto Sans Mono"])
def test_blocks_have_no_lines_between_them_and_text_ends_with_its_cells(run, family, bold):
    """At each size: a font's own blocks are narrower than the cells at some, such as 10 and 12
    points, and lower at others. See D_block_font."""
    blocks, text = "█" * 40, "n" * 39 + "l"
    lines = f"{blocks}\\n{blocks}\\n{blocks}\\n{text}"
    view = run(f"printf '{bold}\\033[38;2;255;0;0m{lines}\\033[?25l'; sleep 60")
    view.resize(1000, 300)
    view.set_theme(themes.read("dracula"))
    background = themes.read("dracula").background
    wait_until(lambda: text in view.text())

    def line_between_blocks() -> int:
        """How far from the blocks' red, of 255, any pixel within the three lines of them is."""
        image = view.grab().toImage()
        assert image.devicePixelRatio() == 1
        width, height = 40 * view.cell_width, 3 * view.cell_height
        across = [image.pixelColor(x, height // 2) for x in range(3, width - 1)]
        down = [image.pixelColor(width // 2, y) for y in range(3, height - 1)]
        return max(max(255 - c.red(), c.green(), c.blue()) for c in across + down)

    def text_ends() -> int:
        image = view.grab().toImage()
        line = range(3 * view.cell_height + 3, 4 * view.cell_height)
        inked = (
            x for x in reversed(range(image.width())) if any(is_ink(image, x, y) for y in line)
        )
        return next(inked, 0)

    def is_ink(image: QImage, x: int, y: int) -> bool:
        return image.pixelColor(x, y).name() != background

    # qtermwidget draws a moment after it took the text.
    for size in (9, 10, 11, 12, 13, 14):
        view.set_font(f"{family} {size}")
        wait_until(lambda: line_between_blocks() <= 2, 5, instead=line_between_blocks)
        end = 1 + 40 * view.cell_width
        assert end - view.cell_width <= text_ends() <= end + 1, f"at {size} points"


Tmux = Callable[..., str]


@pytest.fixture
def tmux(monkeypatch: pytest.MonkeyPatch) -> Iterator[Tmux]:
    """A tmux server of the test's own, with no config, ended after it; its folder short, as a
    socket's path can't be long."""
    folder = Path(tempfile.mkdtemp(prefix="horda-tmux-"))
    monkeypatch.setenv("TMUX_TMPDIR", str(folder))
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("SHELL", "/bin/sh")
    monkeypatch.setenv("ENV", "")

    def run_tmux(*args: str) -> str:
        return subprocess.run(["tmux", *args], check=True, capture_output=True, text=True).stdout

    yield run_tmux
    subprocess.run(["tmux", "kill-server"], capture_output=True)
    shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture
def attached(run: Callable[[str], QTermView], tmux: Tmux) -> QTermView:
    """A terminal that shows the session `t`, attached as Horda attaches. Its shell starts in `/`,
    so that its prompt is one line, wherever the tests run: the path of a worktree wraps it."""
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-c", "/")
    options = ["set", "status", "off", ";", "set", "mouse", "on", ";", "set", "set-titles", "on"]
    options += [";", "set", "set-titles-string", shell.TITLE]
    view = run(shlex.join(["exec", "tmux", "attach", "-t", "t", ";", *options]))
    wait_until(lambda: bool(view.text().strip()))
    return view


def enter(tmux: Tmux, command: str) -> None:
    tmux("send-keys", "-t", "t", "-l", command)
    tmux("send-keys", "-t", "t", "Enter")


def as_tmux_has_it(view: QTermView, tmux: Tmux, holds: str) -> None:
    """Waits until the pane holds `holds`, and the terminal shows its text as tmux has it."""

    def pane() -> str:
        lines = tmux("capture-pane", "-p", "-t", "t").splitlines()
        return "\n".join(line.rstrip() for line in lines).rstrip("\n")

    wait_until(lambda: holds in pane() and view.text() == pane(), instead=view.text)


def test_shows_what_tmux_shows_also_scrolled_and_after_a_resize(attached, tmux):
    enter(tmux, "printf 'a\\344\\270\\255\\346\\226\\207b \\342\\217\\272 ok\\n'")
    as_tmux_has_it(attached, tmux, "\na中文b ⏺ ok\n")
    enter(tmux, "clear; seq 1 3000")
    as_tmux_has_it(attached, tmux, "\n3000\n")
    # A region scrolled, which tmux does with SU and SD.
    enter(tmux, "clear; seq 1 11; printf '\\033[3;9r\\033[2S\\033[1T\\033[r'; echo scrolled")
    as_tmux_has_it(attached, tmux, "scrolled")
    columns, lines = attached.screen_size
    attached.resize(attached.width() - 100, attached.height() - 100)
    wait_until(lambda: attached.screen_size[0] < columns and attached.screen_size[1] < lines)
    size = "{} {}".format(*attached.screen_size)
    asked = ("display", "-p", "-t", "t", "#{window_width} #{window_height}")
    wait_until(lambda: tmux(*asked).strip() == size)
    enter(tmux, "clear; seq 1 30")
    as_tmux_has_it(attached, tmux, "\n30\n")


def test_tmux_passes_on_the_panes_title_but_never_the_host_name(attached, tmux):
    enter(tmux, "printf '\\033]2;%s\\007' 'Fix the cart'")
    wait_until(lambda: attached.title == "Fix the cart")
    # Every pane's title until a program sets one.
    host = tmux("display", "-p", "-t", "t", "#{host}").strip()
    tmux("select-pane", "-t", "t", "-T", host)
    wait_until(lambda: attached.title == "")
    enter(tmux, "printf '\\033]2;%s\\007' 'Tests pass'")
    wait_until(lambda: attached.title == "Tests pass")
    # The program's, which tmux is here: gone with it.
    tmux("kill-server")
    wait_until(lambda: not attached.running)
    assert attached.title == ""


def test_hears_through_tmux_what_the_panes_program_says_it_does(attached, tmux):
    """tmux 3.9 asks the terminal whether it knows OSC 7501, and then passes on what the program
    in the pane says. One before passes on only what it is given wrapped for it, with
    `allow-passthrough all`. See R_program_status."""
    if tmux_passes_status():
        enter(tmux, "printf '\\033]7501;%s\\033\\\\' state=working:app=make")
    else:
        tmux("set", "-g", "allow-passthrough", "all")
        wrapped = "printf '\\033Ptmux;\\033\\033]7501;%s\\033\\033\\\\\\033\\\\'"
        enter(tmux, f"{wrapped} state=working:app=make")
    wait_until(lambda: attached.status == Status("working", app="make"))
    tmux("kill-server")
    wait_until(lambda: not attached.running)
    assert attached.status is None


def colours_of(view: QTermView, line: int) -> set[str]:
    """The colours, `#rrggbb`, that the line shows."""
    height = view.cell_height
    image = view.grab(QRect(0, line * height, view.width(), height)).toImage()
    places = ((x, y) for x in range(image.width()) for y in range(image.height()))
    return {image.pixelColor(x, y).name() for x, y in places}


def test_the_text_has_the_colours_of_the_theme(run):
    """In whole blocks, as a letter's edges are blended with what is behind it."""
    blocks = "".join(f"\\033[{30 + i}m█\\033[{90 + i}m█" for i in range(8))
    view = run(f"stty -echo; printf '\\n\\n{blocks}\\033[0m█\\n'; sleep 60")
    for name in ("catppuccin_latte", "dracula"):
        theme = themes.read(name)
        view.set_theme(theme)
        meant = {colour.lower() for colour in (*theme.palette, theme.foreground, theme.background)}
        wait_until(lambda meant=meant: meant <= colours_of(view, 2))


def test_the_font_of_the_blocks_has_each_of_them_and_leaves_the_letters_bold(run):
    view = run("sleep 60")
    drawn = display(view).font()
    name, letters = drawn.families()
    blocks = QRawFont.fromFont(QFont(name))
    assert blocks.familyName() == name and letters == "Monospace"
    assert all(blocks.supportsCharacter(char) for char in BLOCKS)
    assert not blocks.supportsCharacter(ord("a"))
    # Qt takes the weight of the letters from the first font: the blocks' has a bold face too.
    drawn.setBold(True)
    assert QFontInfo(drawn).bold()


@pytest.mark.parametrize("family", ["Monospace", "DejaVu Sans Mono", "Noto Sans Mono"])
def test_an_address_is_underlined_below_its_letters_and_within_its_cells(run, family):
    """Where the first font has its underline, the blocks', see horda.ui.block_font.UNDERLINE."""
    view = run("printf '\\033[?25lxxxx'; sleep 60")
    wait_until(lambda: view.text() == "xxxx")
    background = view._theme.background

    def foot() -> int:
        image = view.grab(QRect(0, 0, 4 * view.cell_width, view.cell_height)).toImage()
        places = ((x, y) for x in range(image.width()) for y in range(image.height()))
        return max((y for x, y in places if image.pixelColor(x, y).name() != background), default=0)

    for size in range(8, 17):
        view.set_font(f"{family} {size}")
        metrics = QFontMetrics(display(view).font())
        line = view.cell_height - metrics.descent() + metrics.underlinePos()
        assert line <= view.cell_height, f"at {size} points"
        # qtermwidget draws a moment after it took the font.
        wait_until(lambda line=line: 0 < foot() <= line - 2, 5, instead=foot)


def cursor_of(view: QTermView, *colours: str) -> str:
    """The one of these colours, `#rrggbb`, that the first line shows; nothing if none does."""
    seen = colours_of(view, 0)
    return next((colour for colour in colours if colour in seen), "")


def test_the_cursor_has_the_colour_of_the_theme(run):
    # Nothing printed on the first line, so that the cursor alone has a colour there.
    view = run(
        "stty -echo; read go; printf '\\033]12;#ff0000\\007'; read go; printf '\\033[3';"
        " read go; printf '1mred'; sleep 60"
    )

    def enter() -> None:
        QGuiApplication.clipboard().setText("\n")
        view.paste()

    latte, macchiato, plain = (
        themes.read(name) for name in ("catppuccin_latte", "catppuccin_macchiato", "dracula")
    )
    assert latte.cursor and macchiato.cursor and plain.cursor is None
    colours = (latte.cursor, macchiato.cursor, plain.foreground, "#ff0000")
    wait_until(lambda: cursor_of(view, *colours) == latte.cursor)
    view.set_theme(macchiato)
    wait_until(lambda: cursor_of(view, *colours) == macchiato.cursor)
    # A theme that names none: the text's, not the last theme's.
    view.set_theme(plain)
    wait_until(lambda: cursor_of(view, *colours) == plain.foreground)
    # What a program made of it goes with a lost connection.
    view.set_theme(latte)
    enter()
    wait_until(lambda: cursor_of(view, *colours) == "#ff0000")
    view.reset()
    wait_until(lambda: cursor_of(view, *colours) == latte.cursor)
    # A theme picked in the middle of a sequence of the program's leaves the sequence whole.
    enter()
    later = time.monotonic() + 0.3
    wait_until(lambda: time.monotonic() > later)
    view.set_theme(macchiato)
    enter()
    wait_until(lambda: view.text() == "red")
    assert cursor_of(view, *colours) == macchiato.cursor
