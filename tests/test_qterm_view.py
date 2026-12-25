"""Terminals that qtermwidget draws, in the whole window: what a terminal tab does, with
qtermwidget's widget in place of Horda's own. See D_qtermwidget and horda.ui.qterm_view."""

import ctypes
import time
import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import shiboken6
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QClipboard, QGuiApplication, QImage, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QWidget

from horda import themes
from horda.ui.qterm_view import VISIBLE, QTermView
from horda.ui.qtermwidget import LIBRARY, screen_rows
from horda.ui.window import Window
from tests.desktop import Desktop, wait_until
from tests.test_terminal_tab import (
    ARROW,
    BLOCK,
    HAND,
    SET_LINKS,
    TEXT,
    asks_before_a_link_opens,
    copied_rectangle,
    drag_rectangle,
    escape_comes_at_once,
    popup,
    report,
    ring,
    shift_click,
    slow_escape,
)
from tests.window import (
    cell_size,
    new_terminal,
    open_folder,
    open_menu,
    page,
    point_at_text,
    pointer,
    prompted,
    ringing,
    shown_terminal,
    tab,
    tab_order,
    terminal,
    tip,
)


def open_shell(window: Window, desktop: Desktop) -> QTermView:
    """Opens shop, and a terminal from it, which qtermwidget draws; waits for the prompt."""
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shown = shown_terminal(window)
    assert isinstance(shown, QTermView)
    return shown


def enter(desktop: Desktop, command: str) -> None:
    desktop.type(command)
    desktop.press("Enter")


def test_types_prints_copies_and_pastes_and_its_end_closes_the_tab(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("tower", "web", "work/shop"))
    window = open_window(qtermwidget=True)
    shown = open_shell(window, desktop)
    # Backspace takes a character back, as ^? does: qtermwidget's own keys would send ^H.
    desktop.type("echo hellx")
    desktop.press("Backspace")
    enter(desktop, "o")
    wait_until(lambda: "\nhello\n" in terminal(window))
    shown.select_all()
    desktop.press("Ctrl+Shift+c")
    clipboard = QGuiApplication.clipboard()
    wait_until(lambda: "hello" in clipboard.text())
    clipboard.setText("echo pasted")
    desktop.press("Ctrl+Shift+v")
    wait_until(lambda: terminal(window).rstrip().endswith("echo pasted"))
    desktop.press("Enter")
    wait_until(lambda: "\npasted\n" in terminal(window))
    enter(desktop, "exit")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])


def test_a_drag_with_ctrl_and_shift_copies_a_rectangle_without_its_margins(
    boxes, open_window, desktop, code_server
):
    """As in Horda's own terminal, where qtermwidget's own rectangle takes Ctrl+Alt+Shift, and
    Ctrl+Shift copies its lines as one; and its copy would keep the spaces at the lines' ends
    (R_qtermwidget). See D_rectangle_copy."""
    vm = boxes.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/block.txt").write_text(BLOCK)
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_shell(window, desktop)
    enter(desktop, "cat block.txt")
    wait_until(lambda: "\na4    make test\n" in terminal(window))
    drag_rectangle(window, desktop)
    copied_rectangle(desktop)


def test_the_title_goes_in_the_tab_as_text_and_a_bell_marks_it(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_shell(window, desktop)
    shown = tab(window, ">_ shop")
    assert shown.text == "shop"
    # Short enough to fit whole in any font the tests' window may have, see design/testing.md.
    enter(desktop, "printf '\\033]2;Fix <b>cart</b>\\007'")
    wait_until(lambda: shown.text == "Fix <b>cart</b>")
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    ring(boxes, vm)
    wait_until(lambda: ringing(window) == [">_ shop"])
    desktop.press("Alt+2")
    wait_until(lambda: ringing(window) == [])
    wait_until(lambda: "\n42" in terminal(window))


def test_the_tab_shows_what_the_program_says_it_does_and_qtermwidget_draws_none_of_it(
    boxes, open_window, desktop, code_server
):
    """OSC 7501, which Horda reads out of the bytes, as qtermwidget keeps nothing of it."""
    vm = boxes.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_shell(window, desktop)
    shown = tab(window, ">_ shop")
    report(boxes, vm, "state=blocked:kind=question:msg=WWVzPw", 1)
    wait_until(lambda: shown.status == "blocked")
    assert tip(shown).splitlines()[-1] == "Waiting for your answer: Yes?"
    wait_until(lambda: "\nreported:1\n" in terminal(window))
    report(boxes, vm, "state=clear", 2)
    wait_until(lambda: shown.status == "")


def started(vm: Path) -> list[str]:
    said = vm / "lazygit"
    return said.read_text().split() if said.exists() else []


def test_the_pointer_says_what_a_click_does_and_a_shift_click_opens_a_link(
    boxes, open_window, desktop, code_server
):
    # As in TerminalView: an arrow while tmux takes the mouse, an I-beam with Shift held, and a
    # hand over a link, which a click then opens; qtermwidget shows no hand of its own. See
    # D_terminal_links.
    vm = boxes.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/links.txt").write_text("Docs at https://example.com/docs\n")
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_shell(window, desktop)
    enter(desktop, "cat links.txt")
    wait_until(lambda: "\nDocs at" in terminal(window))
    shell = point_at_text(window, desktop, "example.com")
    wait_until(lambda: pointer(shell) == ARROW)
    shift_click(desktop, shell)
    opened = boxes.root / "opened"
    wait_until(opened.exists)
    assert opened.read_text() == "open https://example.com/docs\n"
    wait_until(lambda: pointer(shell) == ARROW)
    desktop.move(-15 * cell_size(shell)[0], 0, 1)  # onto "Docs at"
    with desktop.holding("Shift"):
        wait_until(lambda: pointer(shell) == TEXT)
    wait_until(lambda: pointer(shell) == ARROW)


def test_lazygit_runs_in_it_and_q_closes_it(boxes, open_window, desktop, code_server):
    vm = boxes.vm("tower", "web", "work/shop", lazygit=True)
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    open_menu(window, desktop)
    desktop.press("g")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[⎇ shop]"])
    wait_until(lambda: "lazygit in shop" in terminal(window))
    assert isinstance(shown_terminal(window), QTermView)
    assert started(vm)
    desktop.press("q")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])


def test_tmux_never_holds_escape_back(boxes, open_window, desktop, code_server):
    vm = boxes.vm("tower", "web", "work/shop")
    slow_escape(vm)
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_shell(window, desktop)
    escape_comes_at_once(window, desktop)


def pause(seconds: float) -> None:
    later = time.monotonic() + seconds
    wait_until(lambda: time.monotonic() > later)


def click(desktop: Desktop, shift: bool = False) -> None:
    """A click where the pointer is; with Shift held from a moment before, as from a hand: the
    compositor may send a click before a key sent earlier (R_headless_keys)."""
    if not shift:
        desktop.button(True)
        desktop.button(False)
        return
    with desktop.holding("Shift"):
        pause(0.3)
        desktop.button(True)
        desktop.button(False)


def test_shift_click_opens_a_link_in_the_normal_browser(boxes, open_window, desktop, code_server):
    # As in Horda's own terminal, on the release: Shift as the press had it, which on Wayland Qt
    # may not know of otherwise (R_headless_keys). See D_terminal_links.
    vm = boxes.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/links.txt").write_text("Docs at https://example.com/docs?a=1&b=2.\n")
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_shell(window, desktop)
    enter(desktop, "cat links.txt")
    wait_until(lambda: "\nDocs at" in terminal(window))
    shell = point_at_text(window, desktop, "example.com")
    opened = boxes.root / "opened"
    click(desktop)  # tmux's
    pause(0.5)
    assert not opened.exists()
    click(desktop, shift=True)
    wait_until(opened.exists)
    assert opened.read_text() == "open https://example.com/docs?a=1&b=2\n"
    # A drag from it selects, and opens nothing: from the l of example.com, 3 letters back.
    opened.unlink()
    with desktop.holding("Shift"):
        pause(0.3)
        desktop.button(True)
        desktop.move(-3 * shell.cell_width, 0, 3)
        desktop.button(False)
    pause(0.5)
    assert not opened.exists()


def test_a_link_that_a_program_set_spells_its_address_out_before_it_opens(
    boxes, open_window, desktop, code_server
):
    """As in Horda's own terminal. qtermwidget 2.3.0, Ubuntu's, has no links that programs set:
    it shows their text alone, and a click on it asks nothing (R_qtermwidget)."""
    vm = boxes.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/set-links.txt").write_text(SET_LINKS)
    code_server(vm)
    window = open_window(qtermwidget=True)
    open_shell(window, desktop)
    opened = boxes.root / "opened"
    if hasattr(ctypes.CDLL(LIBRARY), "_ZTIN7Konsole15HyperlinkFilter7HotSpotE"):
        asks_before_a_link_opens(window, desktop, opened, lambda shift: click(desktop, shift))
        # A hand over a link, with no key held, where a click goes to tmux elsewhere.
        shell = point_at_text(window, desktop, "PR #11")
        wait_until(lambda: pointer(shell) == HAND)
        return
    enter(desktop, "cat set-links.txt")
    wait_until(lambda: "\nsee PR #11 now\nand the docs below\nor https" in terminal(window))
    shell = point_at_text(window, desktop, "PR #11")
    wait_until(lambda: pointer(shell) == ARROW)
    click(desktop)
    click(desktop, shift=True)
    pause(0.5)
    assert not popup(window).isVisible() and not opened.exists()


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
def run() -> Iterator[Callable[[str], QTermView]]:
    """A QTermView of its own, shown, with a shell script running in it, without ssh or tmux in
    between: what it prints reaches qtermwidget as a VM's program may print it."""
    views: list[QTermView] = []

    def run_script(script: str) -> QTermView:
        view = QTermView()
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


def wheel(view: QTermView) -> None:
    """One click of the wheel, up."""
    at = QPointF(20, 20)
    click = QWheelEvent(
        at,
        at,
        QPoint(),
        QPoint(0, 120),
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


@pytest.mark.parametrize("bold", ["", "\\033[1m"], ids=["regular", "bold"])
@pytest.mark.parametrize("family", ["Monospace", "DejaVu Sans Mono", "Noto Sans Mono"])
def test_blocks_have_no_lines_between_them_and_text_ends_with_its_cells(run, family, bold):
    """At each size: a font is narrower than its cells at some, such as 10 and 12 points, and wider
    at others."""
    blocks, text = "█" * 40, "n" * 39 + "l"
    view = run(f"printf '{bold}\\033[38;2;255;0;0m{blocks}\\n{text}\\033[?25l'; sleep 60")
    view.resize(1000, 200)
    view.set_theme(themes.read("dracula"))
    background = themes.read("dracula").background
    wait_until(lambda: text in view.text())

    def line_between_blocks() -> int:
        """How far from the blocks' red, of 255, any pixel between them is."""
        image, middle = view.grab().toImage(), view.cell_height // 2
        assert image.devicePixelRatio() == 1
        colours = [image.pixelColor(x, middle) for x in range(3, 40 * view.cell_width - 1)]
        return max(max(255 - c.red(), c.green(), c.blue()) for c in colours)

    def text_ends() -> int:
        image, line = view.grab().toImage(), range(view.cell_height + 2, 2 * view.cell_height)
        inked = (
            x for x in reversed(range(image.width())) if any(is_ink(image, x, y) for y in line)
        )
        return next(inked, 0)

    def is_ink(image: QImage, x: int, y: int) -> bool:
        return image.pixelColor(x, y).name() != background

    # qtermwidget draws a moment after it took the text.
    for size in (9, 10, 11, 12, 13, 14):
        view.set_font(f"{family} {size}")
        wait_until(lambda: line_between_blocks() <= VISIBLE, 5, instead=line_between_blocks)
        end = 1 + 40 * view.cell_width
        assert end - view.cell_width <= text_ends() <= end + 1, f"at {size} points"


def cursor_of(view: QTermView, *colours: str) -> str:
    """The one of these colours, `#rrggbb`, that the first line shows; nothing if none does."""
    image = view.grab(QRect(0, 0, view.width(), view.cell_height)).toImage()
    places = ((x, y) for x in range(image.width()) for y in range(image.height()))
    seen = {image.pixelColor(x, y).name() for x, y in places}
    return next((colour for colour in colours if colour in seen), "")


@pytest.mark.skipif(
    not hasattr(ctypes.CDLL(LIBRARY), "_ZTIN7Konsole15HyperlinkFilter7HotSpotE"),
    reason="qtermwidget 2.3.0, Ubuntu's, takes no colour for its cursor (R_qtermwidget)",
)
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
