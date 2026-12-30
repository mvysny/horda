"""What a project opens with, in the whole window: the preferences' choice. See D_first_tab."""

from PySide6.QtWidgets import QComboBox, QLabel, QScrollArea

from horda import state
from horda.first_tab import FirstTab, Kind
from horda.ui import preferences
from horda.ui.window import Window
from tests.support.desktop import Desktop, wait_until
from tests.support.window import (
    bands,
    button,
    close,
    focus,
    from_menu,
    has_keys,
    labels,
    loaded,
    new_terminal,
    open_folder,
    open_menu,
    page,
    preferences_closed,
    preferences_dialog,
    prompted,
    row,
    rows,
    tab_order,
    terminal,
    toasts,
    widgets,
)


def picker(window: Window, desktop: Desktop) -> QComboBox:
    """Opens the preferences from Projects and puts the focus on what a project opens with."""
    button(window, "Preferences").setFocus()
    desktop.press(" ")
    wait_until(lambda: preferences_dialog(window) is not None)
    dialog = preferences_dialog(window)
    assert dialog is not None
    wait_until(lambda: dialog.isActiveWindow() and dialog.isAncestorOf(focus() or window))
    desktop.press("Ctrl+Tab")
    wait_until(lambda: preferences.FIRST_TAB in labels(window))
    combos = (w for w in widgets(dialog) if isinstance(w, QComboBox))
    found = next(w for w in combos if w.findText("Claude Code") >= 0)
    found.setFocus()
    wait_until(lambda: focus() is found)
    return found


def test_with_claude_code_picked_a_project_opens_with_it_alone(
    hosts, open_window, desktop, code_server, state_path
):
    vm = hosts.vm("tower", "web", "work/shop", claude=True)
    server = code_server(vm)
    window = open_window()
    chosen = picker(window, desktop)
    assert chosen.currentText() == "IDE"
    desktop.press("Down")
    wait_until(lambda: state.read(state_path).first_tab == "terminal")
    desktop.press("Down")
    wait_until(lambda: state.read(state_path).first_tab == "claude")
    desktop.press("Escape")
    preferences_closed(window)
    open_folder(window, desktop, "shop")
    wait_until(lambda: tab_order(window) == ["Projects", "[✳ shop]"])
    wait_until(lambda: "claude in shop" in terminal(window))
    # Opened again, it is the same tab, not another Claude Code.
    desktop.press("Alt+0")
    open_folder(window, desktop, "shop")
    wait_until(lambda: tab_order(window) == ["Projects", "[✳ shop]"])
    assert len((vm / "claude").read_text().splitlines()) == 1
    # And so once Horda starts again: the project comes back without its code-server.
    close(window)
    window = open_window()
    wait_until(lambda: tab_order(window) == ["[Projects]", "✳ shop"], 10)
    assert not server.sockets.listed
    assert picker(window, desktop).currentText() == "Claude Code"
    desktop.press("Escape")
    preferences_closed(window)
    # The IDE is a key away, and then the project's first tab.
    desktop.press("Alt+1")
    wait_until(lambda: "claude in shop" in terminal(window))
    from_menu(window, desktop, "i")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+0")
    open_folder(window, desktop, "shop")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", "✳ shop"])


def test_with_terminal_picked_a_worktree_opens_with_one_but_code_servers_own_window_is_its(
    hosts, open_window, desktop, code_server, state_path
):
    FirstTab(state_path).set_kind(Kind.TERMINAL)
    vm = hosts.vm("tower", "web")
    hosts.repository(vm, "work/shop")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"] and prompted(window))
    open_menu(window, desktop)
    desktop.press("w")
    wait_until(lambda: "Open a worktree of shop" in labels(window) and not has_keys(window))
    desktop.type("fix")
    desktop.press("Enter")
    wait_until(lambda: tab_order(window) == ["Projects", ">_ shop", "[>_ fix]"], 10)
    wait_until(lambda: prompted(window) and has_keys(window))
    wait_until(lambda: bands(window) == ["shop | >_ shop", "shop/fix | [>_ fix]"])
    # A folder that code-server opens in a window of its own is asked for from the IDE.
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
    wait_until(lambda: "Delete the worktree fix" in labels(window) and not has_keys(window))
    desktop.press("Escape")
    wait_until(lambda: has_keys(window))
    from_menu(window, desktop, "i")
    wait_until(lambda: page(window) == "/home/work/shop:" and loaded(window))
    desktop.press("t")
    wait_until(lambda: page(window) == "/home/work/shop/.claude/worktrees/fix:")


def test_a_project_with_tabs_shows_its_first_whatever_it_opens_with(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.press("Alt+0")
    open_folder(window, desktop, "shop")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", ">_ shop"])
    # The IDE closed: it doesn't come back by itself.
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
    desktop.press("Alt+0")
    open_folder(window, desktop, "shop")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])


def test_a_project_of_a_paused_vm_gets_no_terminal_and_horda_says_why(
    hosts, open_window, desktop, state_path
):
    FirstTab(state_path).set_kind(Kind.CLAUDE)
    vm = hosts.vm("tower", "web", "work/shop", claude=True)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: "claude in shop" in terminal(window))
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["[Projects]"])
    (vm / "state").write_text("paused\n")
    wait_until(lambda: "paused" in rows(window).get("shop", ""))
    desktop.press("Alt+0")
    desktop.press("Tab")
    wait_until(lambda: focus() is row(window, "shop"), instead=focus)
    desktop.press("Enter")
    wait_until(
        lambda: "No terminal in web on tower: it is paused or shutting down" in toasts(window)
    )
    assert tab_order(window) == ["[Projects]"]


def test_the_preferences_cut_no_text_off(hosts, open_window, desktop):
    hosts.vm("tower", "web")
    window = open_window()
    picker(window, desktop)
    dialog = preferences_dialog(window)
    assert dialog is not None

    def cut_off() -> list[str]:
        texts = (w for w in widgets(dialog) if isinstance(w, QLabel) and w.wordWrap())
        return [w.text() for w in texts if w.height() < w.heightForWidth(w.width())]

    wait_until(lambda: not cut_off(), instead=cut_off)
    # All in sight at once, as the tests' screen has the room.
    area = next(w for w in widgets(dialog) if isinstance(w, QScrollArea))
    assert area.verticalScrollBar().maximum() == 0


def test_says_when_the_choice_can_not_be_kept(hosts, open_window, desktop, code_server, state_path):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 2 folders")
    state_path.with_suffix(".new").mkdir(parents=True)
    picker(window, desktop)
    desktop.press("Down")
    wait_until(lambda: "This is gone once Horda ends: [Errno 21]" in labels(window))
    desktop.press("Escape")
    preferences_closed(window)
    open_folder(window, desktop, "shop")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
