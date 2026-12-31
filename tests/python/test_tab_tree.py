"""The tabs' tree and its strip, in the whole window, on a real compositor and with real keys."""

import base64
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QLabel, QWidget

from horda import state
from horda.ui.action_menu import ActionMenu
from horda.ui.tab_tree import (
    BELL,
    STRIP_WIDTH,
    TREE_WIDTH,
    GroupLabel,
    Mark,
    under_font,
)
from tests.python.test_terminal_tab import enter, open_shop, report, ring
from tests.support.desktop import wait_until
from tests.support.window import (
    bands,
    button,
    click,
    close,
    close_with_x,
    crossed,
    drawn,
    focus,
    from_menu,
    has_keys,
    in_sight,
    label_of,
    marks,
    menu,
    menu_points_at,
    new_terminal,
    open_folder,
    open_menu,
    open_tabs,
    page,
    point_at,
    prompted,
    rows,
    shown_terminal,
    tab,
    tab_order,
    takes_keys,
    terminal,
    tip,
    titles,
    toasts,
    tree,
    widgets,
)

MANY = ("ant", "bee", "cat", "dog", "eel", "fox", "gnu", "hen", "jay")

LOW = 560
"""A height at which MANY don't fit; lower, the middle of the screen, where the tests' pointer
starts from, wouldn't be in the window."""


def pause(seconds: float) -> None:
    later = time.monotonic() + seconds
    wait_until(lambda: time.monotonic() > later)


def at_rest() -> None:
    """Waits until mutter has the window in its place, about a second after it opened or got another
    size: until then a pointer sent to it misses. See R_headless_keys."""
    pause(1.5)


class Resizes(QObject):
    """Counts how often a widget is resized."""

    kind = QEvent.Type.Resize

    def __init__(self, widget):
        super().__init__()
        self.count = 0
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        self.count += event.type() == self.kind
        return False


class Paints(Resizes):
    """And how often it is painted."""

    kind = QEvent.Type.Paint


def ring_later(desktop) -> None:
    """Has the terminal that is shown ring in a moment, when another tab is shown."""
    enter(desktop, "sleep 1; printf '\\a'")


def test_the_empty_parts_maximize_the_window_and_a_state_that_is_unusable_leaves_its_buttons(
    open_window, desktop, state_path
):
    state_path.parent.mkdir()
    state_path.write_text("<b>")
    window = open_window()
    size = window.size()
    at_rest()
    click(window, desktop, button(window, "Collapse Tabs"))
    wait_until(lambda: tree(window).width() == STRIP_WIDTH)
    click(window, desktop, button(window, "Maximize"))
    wait_until(window.isMaximized)
    at_rest()
    click(window, desktop, button(window, "Maximize"))
    wait_until(lambda: not window.isMaximized() and window.size() == size)
    at_rest()
    # Below the tabs, of which there are none: twice, for a double click.
    click(window, desktop, tree(window))
    pause(0.05)
    desktop.button(True)
    desktop.button(False)
    wait_until(window.isMaximized)


def test_the_strip_has_a_place_to_drag_the_window_by_and_the_edge_s_cursor_stays_at_the_edge(
    hosts, open_window, desktop
):
    hosts.vm("tower", "web")
    window = open_window()
    at_rest()
    point_at(window, desktop, window, QPoint(2, 300))
    assert window.cursor().shape() == Qt.CursorShape.SizeHorCursor
    point_at(window, desktop, tree(window), QPoint(20, 300))
    assert tree(window).cursor().shape() == Qt.CursorShape.ArrowCursor
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == STRIP_WIDTH)
    # Between the button that expands the tabs and the one that closes the window. A drag starts
    # where a double click maximizes.
    first, last = button(window, "Expand Tabs"), button(window, "Close")
    gap = last.y() - first.geometry().bottom() - 1
    assert gap >= 20
    point_at(window, desktop, tree(window), QPoint(STRIP_WIDTH // 2, last.y() - gap // 2))
    for _ in range(2):
        desktop.button(True)
        desktop.button(False)
        pause(0.05)
    wait_until(window.isMaximized)


def test_a_double_click_on_the_button_expands_the_tabs_and_leaves_the_window_as_large_as_it_is(
    hosts, open_window, desktop
):
    """The second click is on Horda's name, which came to where the strip has the button."""
    hosts.vm("tower", "web")
    window = open_window()
    window.showMaximized()
    wait_until(lambda: window.size() == window.screen().size())
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == STRIP_WIDTH)
    at_rest()

    def double_click(widget: QWidget) -> None:
        point_at(window, desktop, widget)
        for _ in range(2):
            desktop.button(True)
            desktop.button(False)
            pause(0.1)

    double_click(button(window, "Expand Tabs"))
    pause(0.5)
    assert tree(window).width() == TREE_WIDTH and window.isMaximized()
    # But on the name itself, it is the title bar's.
    horda = next(w for w in widgets(window) if isinstance(w, QLabel) and w.text() == "Horda")
    double_click(horda)
    wait_until(lambda: not window.isMaximized() and window.size() != window.screen().size())
    at_rest()
    double_click(horda)
    wait_until(window.isMaximized)


def test_alt_q_held_down_collapses_the_tabs_once(hosts, open_window, desktop):
    hosts.vm("tower", "web")
    window = open_window()
    resizes = Resizes(tree(window).parentWidget().tabs)
    with desktop.holding("Alt"), desktop.holding("q"):
        pause(1.5)
    assert tree(window).width() == STRIP_WIDTH and resizes.count == 1
    # From the menu too, whose key it may be that is held.
    open_menu(window, desktop)
    with desktop.holding("Alt"), desktop.holding("q"):
        pause(1.5)
    assert tree(window).width() == TREE_WIDTH and resizes.count == 2


def test_alt_q_the_button_and_the_menu_collapse_the_tabs_and_the_next_start_has_them_so(
    hosts, open_window, desktop, code_server, state_path
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    assert not state.read(state_path).tabs_collapsed
    wide = window.tabs.width()
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == STRIP_WIDTH)
    wait_until(lambda: window.tabs.width() == wide + TREE_WIDTH - STRIP_WIDTH)
    assert state.read(state_path).tabs_collapsed
    # The page got no key of it, and still has the keyboard.
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
    click(window, desktop, button(window, "Expand Tabs"))
    wait_until(lambda: tree(window).width() == TREE_WIDTH and window.tabs.width() == wide)
    desktop.type("y")
    wait_until(lambda: page(window) == "/home/work/shop:xy")
    # In the menu, Q alone.
    from_menu(window, desktop, "q")
    wait_until(lambda: tree(window).width() == STRIP_WIDTH)
    open_menu(window, desktop)
    assert "Expand Tabs Alt+Q" in menu(window)
    assert menu_points_at(window, "shop")
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == TREE_WIDTH and has_keys(window))
    desktop.press("Alt+q")
    wait_until(lambda: state.read(state_path).tabs_collapsed)
    close(window)
    window = open_window()
    assert tree(window).width() == STRIP_WIDTH


def test_the_tabs_collapse_also_when_it_can_not_be_kept(hosts, open_window, desktop, state_path):
    hosts.vm("tower", "web")
    window = open_window()
    state_path.with_suffix(".new").mkdir()
    desktop.press("Alt+q")
    wait_until(lambda: len(toasts(window)) == 1)
    assert toasts(window)[0].startswith("The tabs are collapsed only until Horda ends: [Errno 21]")
    assert tree(window).width() == STRIP_WIDTH
    # One toast at a time.
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == TREE_WIDTH)
    wait_until(lambda: len(toasts(window)) == 1)
    assert toasts(window)[0].startswith("The tabs are expanded only until Horda ends: [Errno 21]")


def test_a_terminal_gets_its_new_size_once_and_keeps_the_focus(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shown, focused = shown_terminal(window), focus()
    columns, lines = shown.screen_size
    resizes = Resizes(shown)
    desktop.press("Alt+q")
    wait_until(lambda: shown.screen_size[0] > columns + 10)
    assert shown.screen_size[1] == lines
    size = "#{pane_width} #{pane_height}"
    now = "{} {}\n".format(*shown.screen_size)
    wait_until(lambda: hosts.tmux_in(vm, "list-panes", "-a", "-F", size) == now)
    assert resizes.count == 1
    assert focus() is focused


def test_tabs_that_do_not_fit_scroll_and_the_one_shown_comes_into_sight(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", *(f"work/{name}" for name in MANY)))
    window = open_window()
    open_tabs(window, desktop, *MANY)
    window.resize(window.width(), LOW)
    wait_until(lambda: not in_sight(window, "jay"))
    assert in_sight(window, "Projects")
    for key, title in (("9", "jay"), ("1", "ant"), ("Left", "Projects")):
        desktop.press(f"Alt+{key}")
        wait_until(lambda title=title: in_sight(window, title))
    # The wheel scrolls them, and not the header.
    at_rest()
    horda = next(w for w in widgets(window) if isinstance(w, QLabel) and w.text() == "Horda")
    at = horda.mapTo(window, QPoint())
    click(window, desktop, label_of(window, "ant"))
    wait_until(lambda: tab_order(window)[1] == "[ant]")
    desktop.wheel(20)
    wait_until(lambda: in_sight(window, "jay") and not in_sight(window, "ant"))
    assert horda.mapTo(window, QPoint()) == at and in_sight(window, "jay")
    # Nothing scrolls them back but the user, or showing a tab: not another height, but the menu
    # does, to open beside it.
    window.resize(window.width(), LOW + 20)
    wait_until(lambda: tree(window).height() == LOW + 10)
    assert not in_sight(window, "ant")
    open_menu(window, desktop)
    assert in_sight(window, "ant") and menu_points_at(window, "ant")
    desktop.press("Escape")
    wait_until(lambda: has_keys(window))
    # The one that is shown stays in sight as the window gets lower.
    window.resize(window.width(), 850)
    desktop.press("Alt+9")
    wait_until(lambda: in_sight(window, "jay") and in_sight(window, "Projects"))
    # Beside a tab so low that the menu has no room under its top, it is only as much higher.
    open_menu(window, desktop)
    shown = next(w for w in widgets(window) if isinstance(w, ActionMenu)).geometry()
    top = tab(window, "jay").mapToGlobal(QPoint()).y()
    assert shown.top() < top < shown.bottom() - 100
    assert shown.bottom() <= window.screen().geometry().bottom()
    desktop.press("Escape")
    wait_until(lambda: has_keys(window))
    window.resize(window.width(), LOW)
    wait_until(lambda: not in_sight(window, "Projects"))
    assert in_sight(window, "jay")


def test_a_mark_at_the_end_says_that_a_tab_out_of_sight_there_wants_the_user(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", *(f"work/{name}" for name in MANY))
    code_server(vm)
    window = open_window()
    open_tabs(window, desktop, *MANY)
    desktop.press("Alt+9")
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.press("Alt+0")
    window.resize(window.width(), LOW)
    wait_until(lambda: in_sight(window, "Projects") and not in_sight(window, ">_ jay"))
    assert marks(window) == []
    ring(hosts, vm)
    wait_until(lambda: marks(window) == [">_ jay"])
    mark = next(w for w in widgets(window) if isinstance(w, Mark))
    assert tip(mark) == "web on tower\n~/work/jay"
    assert mark.mapTo(tree(window), QPoint()).y() > tree(window).height() / 2
    # Of both, that it waits is what it says.
    assert mark.text() == BELL
    asked = base64.b64encode(b"approve Bash").decode()
    report(hosts, vm, f"state=blocked:kind=permission:app=claude-code:msg={asked}", 1)
    wait_until(lambda: mark.text() == "?")
    at_rest()
    click(window, desktop, mark)
    wait_until(lambda: in_sight(window, ">_ jay"))
    # Only scrolled there.
    assert marks(window) == [] and tab_order(window)[0] == "[Projects]"
    # Seen, it rings no more, but waits for the user; also in the strip.
    desktop.press("Alt+9")
    desktop.press("Alt+Right")
    wait_until(lambda: not tab(window, ">_ jay").rings)
    assert tab(window, ">_ jay").status == "blocked"
    desktop.press("Alt+0")
    wait_until(lambda: marks(window) == [">_ jay"])
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == STRIP_WIDTH)
    wait_until(lambda: marks(window) == [">_ jay"] and in_sight(window, "Projects"))
    # Working on, it wants nothing.
    report(hosts, vm, "state=working:app=claude-code", 2)
    wait_until(lambda: marks(window) == [])


def test_the_tab_that_is_shown_is_under_no_mark_and_a_double_click_shows_no_other(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", *(f"work/{name}" for name in MANY))
    code_server(vm)
    window = open_window()
    open_tabs(window, desktop, *MANY)
    desktop.press("Alt+9")
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    ring_later(desktop)
    desktop.press("Alt+0")
    wait_until(lambda: tab(window, ">_ jay").rings)

    def cut(title: str, by: int) -> None:
        """Makes the window so low that this much of the tab is below the tabs' end, once the
        first tab is shown."""
        desktop.press("Alt+0")
        wait_until(lambda: in_sight(window, "Projects"))
        shown, area = tab(window, title), tree(window)._area
        bottom = shown.mapTo(area, QPoint(0, shown.height())).y()
        height = window.height() + bottom - by - area.height()
        window.resize(window.width(), height)
        wait_until(lambda: window.height() == height and marks(window) == [">_ jay"])

    def covered(title: str) -> bool:
        shown = tab(window, title)
        found = (w for w in widgets(window) if isinstance(w, Mark))
        at = QRect(shown.mapTo(window, QPoint()), shown.size())
        return any(at.intersects(QRect(w.mapTo(window, QPoint()), w.size())) for w in found)

    cut("hen", 0)
    assert covered("hen")
    desktop.press("Alt+8")
    wait_until(lambda: tab_order(window)[8] == "[hen]")
    assert in_sight(window, "hen") and not covered("hen")
    for width in (STRIP_WIDTH, TREE_WIDTH):
        desktop.press("Alt+q")
        wait_until(lambda width=width: tree(window).width() == width)
        assert in_sight(window, "hen") and not covered("hen")
    # The first click scrolls it up, past the mark, and the second is where another one is then.
    cut("hen", 10)
    at_rest()
    point_at(window, desktop, tab(window, "hen"), QPoint(30, 8))
    for _ in range(2):
        desktop.button(True)
        desktop.button(False)
        pause(0.1)
    pause(0.3)
    assert tab_order(window)[8] == "[hen]" and not window.isMaximized()


def test_what_a_tab_shows_is_drawn_in_the_tree_and_in_the_strip(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.press("Alt+1")
    desktop.away()
    ide, shell = tab(window, "shop"), tab(window, ">_ shop")
    assert ide.page.icon is not None and ide.page.icon.isNull()

    def looks() -> list[tuple[bool, bool, bool]]:
        """In the tree and in the strip, whether the terminal's status, bell and digit are drawn;
        and that what never changes is: the other's digit, the line at the edge of the one that is
        shown, and in the strip a text in place of the icons, which the tests have none of."""
        found = []
        for width in (TREE_WIDTH, STRIP_WIDTH):
            if tree(window).width() != width:
                desktop.press("Alt+q")
                wait_until(lambda width=width: tree(window).width() == width)
            # In the strip, only what is right of the text in place of the icon.
            left = 7 if width == STRIP_WIDTH else 0
            parts = [
                each.adjusted(left, 0, 0, 0) for each in (shell._status_at(), shell._bell_at())
            ]
            digits = [each._digit_at().adjusted(left // 2, 0, 0, 0) for each in (ide, shell)]
            edges = [QRect(0, each.height() // 2, 8, 2) for each in (ide, shell)]
            assert drawn(window, ide, digits[0])
            assert drawn(window, ide, edges[0]) and not drawn(window, shell, edges[1])
            if width == STRIP_WIDTH:
                assert drawn(window, ide, ide._icon_at()) and drawn(window, shell, shell._icon_at())
            found.append(
                (
                    drawn(window, shell, parts[0]),
                    drawn(window, shell, parts[1]),
                    drawn(window, shell, digits[1]),
                )
            )
        return found

    assert looks() == [(False, False, True)] * 2
    ring(hosts, vm)
    wait_until(lambda: shell.rings)
    # Both at the same place while there is but one.
    (_, in_tree, _), (_, in_strip, _) = looks()
    assert in_tree and in_strip
    report(hosts, vm, "state=blocked:kind=question:app=claude-code", 1)
    wait_until(lambda: shell.status == "blocked")
    assert all(status for status, _, _ in looks())
    assert looks()[0] == (True, True, True)


def test_a_title_that_looks_the_same_draws_nothing_anew(hosts, open_window, desktop, code_server):
    """A program may set many a second, and each time Qt puts the whole window together."""
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.away()
    shown = tab(window, ">_ shop")
    paints = Paints(shown)

    def paints_for(title: str) -> int:
        """How often the tab is painted for this title, whose tooltip has it whole."""
        pause(0.3)
        before = paints.count
        enter(desktop, f"printf '\\033]2;{title}\\007'")
        wait_until(lambda: tip(shown).endswith(title))
        pause(0.3)
        return paints.count - before

    long = "a title that is longer than the tree is wide"
    assert paints_for(f"{long} 1") > 0
    assert paints_for(f"{long} 2") == 0
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == STRIP_WIDTH)
    assert paints_for("another") == 0
    # And has it once expanded.
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == TREE_WIDTH and shown.text == "another")
    assert paints_for("a third") > 0


def test_only_the_tab_under_the_pointer_and_the_one_shown_have_their_x(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", *(f"work/{name}" for name in MANY)))
    window = open_window()
    open_tabs(window, desktop, *MANY)
    window.resize(window.width(), LOW)
    at_rest()
    horda = next(w for w in widgets(window) if isinstance(w, QLabel) and w.text() == "Horda")
    point_at(window, desktop, horda, QPoint(5, 5))
    # Tabs come to lie behind the header, under the pointer.
    for key in ("1", "9", *["Left"] * 8):
        desktop.press(f"Alt+{key}")
        pause(0.1)
        shown = next(each[1:-1] for each in tab_order(window) if each.startswith("["))
        assert crossed(window) == [shown], key
    # Scrolled under the pointer, which then leaves the tabs at once.
    desktop.press("Alt+0")
    point_at(window, desktop, tab(window, "cat"))
    wait_until(lambda: crossed(window) == ["cat"])
    desktop.wheel(1)
    wait_until(lambda: crossed(window) != ["cat"])
    desktop.move(400.0, 0.0, 1)
    wait_until(lambda: crossed(window) == [])


def test_the_strip_has_two_letters_for_a_group_and_its_tooltips_say_the_rest(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/online-shop/.git", "work/online-shop/.claude/worktrees")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "online-shop")
    wait_until(lambda: page(window) == "/home/work/online-shop:" and takes_keys(window))
    assert tip(tab(window, "online-shop")) == "web on tower\n~/work/online-shop"
    desktop.press("Alt+q")
    wait_until(lambda: tree(window).width() == STRIP_WIDTH)
    assert tip(tab(window, "online-shop")) == "web on tower\n~/work/online-shop\nIDE"
    assert tip(tab(window, "Projects")) == "Projects"
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "printf '\\033]2;Fix <b>cart</b>\\007'")
    said = "web on tower\n~/work/online-shop\nFix <b>cart</b>"
    wait_until(lambda: tip(tab(window, ">_ online-shop")) == said)
    step = base64.b64encode(b"Running <b>all</b> the tests").decode()
    report(hosts, vm, f"state=working:app=claude-code:msg={step}", 1)
    said += "\nWorking: Running <b>all</b> the tests"
    wait_until(lambda: tip(tab(window, ">_ online-shop")) == said)
    # A worktree by its own folder's name.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/online-shop:" and takes_keys(window))
    desktop.type("t")
    wait_until(lambda: any(each.startswith("online-shop/fix |") for each in bands(window)))
    labels = [w for w in widgets(window) if isinstance(w, GroupLabel)]
    assert {(label.text, tip(label)) for label in labels} == {
        ("os", "online-shop"),
        ("fi", "online-shop\nfix"),
    }


def test_the_window_can_be_narrow_whatever_the_names(hosts, open_window, desktop, code_server):
    names = ("shop-" * 30, "a" * 150)
    code_server(hosts.vm("tower", "web", *(f"work/{name}" for name in names)))
    window = open_window()
    for name in names:
        open_folder(window, desktop, name[:40])
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))
    desktop.press("Alt+1")
    window.resize(700, 500)
    wait_until(lambda: window.width() == 700 and window.tabs.width() < 700 - TREE_WIDTH)
    label = label_of(window, names[0])
    assert label.width() < TREE_WIDTH and tip(label) == names[0]


def test_what_a_program_is_at_takes_two_lines_at_the_most_and_its_row_never_shrinks(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shown = tab(window, ">_ shop")
    heights = [shown.height()]
    count = 0

    def under(message: str) -> list[str]:
        """The lines that the message takes, each no wider than its place in the row."""
        nonlocal count
        count += 1
        said = base64.b64encode(message.encode()).decode()
        report(hosts, vm, f"state=working:app=claude-code:msg={said}", count)
        wait_until(lambda: tip(shown).endswith(f"Working: {message}"))
        lines = shown.under.splitlines()
        metrics = QFontMetrics(under_font(shown.font()))
        room = shown.width() - shown._titles_at().left()
        assert all(metrics.horizontalAdvance(line) <= room for line in lines)
        wait_until(lambda: shown.height() >= heights[-1])
        heights.append(shown.height())
        return lines

    def places() -> list[int]:
        """Where in the row its icon, title, wheel, bell, button and digit are."""
        parts = (shown._icon_at(), shown._titles_at(), shown._status_at(), shown._bell_at())
        return [*(part.top() for part in parts), shown._cross.y(), shown._digit_at().top()]

    still = places()
    assert under("Reading") == ["Reading"]
    # Expanded again, it has the room that it needs, and not what so narrow a tab would.
    for width in (STRIP_WIDTH, TREE_WIDTH):
        desktop.press("Alt+q")
        wait_until(lambda width=width: tree(window).width() == width)
    wait_until(lambda: shown.width() > STRIP_WIDTH and shown.height() == heights[1])
    # At a word's end, whole if it fits, also under the wheel, the button and the digit.
    said = "Running the tests of the shop and of the cart"
    lines = under(said)
    assert len(lines) == 2 and " ".join(lines) == said
    widest = max(QFontMetrics(under_font(shown.font())).horizontalAdvance(line) for line in lines)
    assert shown._titles_at().left() + widest > shown._status_at().left()
    # Room for both, under the title.
    needs = QFontMetrics(shown.font()).height()
    needs += 2 * QFontMetrics(under_font(shown.font())).height()
    wait_until(lambda: shown.height() >= needs)
    tallest = shown.height()
    assert heights[0] < heights[1] < tallest
    # Inside a word that is longer than a line, and cut after two; also of wide characters, some
    # of two code points.
    for word in ("x" * 200, "\u7e41" * 200, "\U0001f44d\U0001f3fd" * 60):
        first, second = under(word)
        assert word.startswith(first) and len(first) > 5
        assert second.endswith("…") and word[len(first) :].startswith(second[:-1])
        assert shown.height() == tallest
    # Less to say, or nothing, leaves the room empty.
    assert under("Reading") == ["Reading"] and shown.height() == tallest
    report(hosts, vm, "state=clear", count + 1)
    wait_until(lambda: shown.under == "" and shown.status == "")
    assert shown.height() == tallest
    # Nothing in it moved meanwhile.
    assert places() == still
    # Also after the strip, where every tab is as tall.
    for width in (STRIP_WIDTH, TREE_WIDTH):
        desktop.press("Alt+q")
        wait_until(lambda width=width: tree(window).width() == width)
    wait_until(lambda: shown.height() == tallest)


def test_the_tabs_under_one_that_says_what_it_is_at_stay_where_they_are_once_it_ends(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))

    def place() -> int:
        return tab(window, "api").mapTo(window, QPoint()).y()

    before = place()
    at_rest()
    point_at(window, desktop, tab(window, "api"), QPoint(60, 3))
    wait_until(lambda: "api" in crossed(window))
    step = base64.b64encode(b"Running the tests").decode()
    report(hosts, vm, f"state=working:app=claude-code:msg={step}", 1)
    wait_until(lambda: tab(window, ">_ shop").under and place() > before)
    taller = place()
    # The pointer is on what came under it now.
    assert "api" not in crossed(window)
    report(hosts, vm, "state=clear", 2)
    wait_until(lambda: "\nreported:2" in terminal(window))
    wait_until(lambda: not tab(window, ">_ shop").under)
    assert place() == taller


def test_the_x_shows_under_the_pointer_also_as_the_tabs_move_up_under_it(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    for count in (2, 3, 4):
        new_terminal(window, desktop)
        wait_until(lambda: prompted(window))
        desktop.press("Alt+1")
        wait_until(lambda count=count: len(titles(window)) == count and takes_keys(window))
    # Again and again at one place, as a hand closes several.
    close_with_x(window, desktop, ">_ shop")
    wait_until(lambda: len(titles(window)) == 3)
    desktop.button(True)
    desktop.button(False)
    wait_until(lambda: len(titles(window)) == 2)
    assert tab_order(window) == ["Projects", "[shop]", ">_ shop"]
