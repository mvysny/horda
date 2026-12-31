"""Alt+T's menu, in the whole window: what can be done in the tab that is shown, with its keys."""

import time
from dataclasses import replace

from PySide6.QtGui import QGuiApplication, QHideEvent, QKeyEvent, QShowEvent

from horda import state
from horda.recent import Opened
from horda.ui.action_menu import ActionMenu
from horda.ui.window import Window
from tests.support.desktop import wait_until
from tests.support.window import (
    button,
    click,
    focus,
    from_menu,
    labels,
    menu,
    menu_closed,
    menu_points_at,
    new_terminal,
    open_folder,
    open_menu,
    open_tabs,
    page,
    preferences_closed,
    preferences_dialog,
    prompted,
    row,
    rows,
    searched,
    tab,
    tab_order,
    takes_keys,
    terminal,
    titles,
)


def in_preferences(window: Window) -> bool:
    """Whether the focus is in the preferences, as it is a moment after they open: before, Escape
    would go elsewhere."""
    shown = preferences_dialog(window)
    focused = focus()
    return shown is not None and focused is not None and shown.isAncestorOf(focused)


def test_alt_t_shows_beside_the_tab_what_can_be_done_there_with_its_keys(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_menu(window, desktop)
    assert menu(window) == [
        "New Terminal T (greyed)",
        "Open in code-server I (greyed)",
        "Open in lazygit G (greyed)",
        "Open in Claude Code C (greyed)",
        "Open in Files F (greyed)",
        "Open Worktree… W (greyed)",
        "Open Skills S (greyed)",
        "Close Tab Ctrl+Alt+W (greyed)",
        "Close Project P (greyed)",
        "Delete Worktree… D (greyed)",
        "Go to Projects Alt+0 (greyed)",
        "Preferences ,",
        "Collapse Tabs Alt+Q",
    ]
    assert menu_points_at(window, "Projects")
    # Escape closes it, and the search has the keys again.
    desktop.press("Escape")
    menu_closed(window)
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    open_menu(window, desktop)
    assert menu(window) == [
        "New Terminal T",
        "Open in code-server I (greyed)",
        "Open in lazygit G",
        "Open in Claude Code C",
        "Open in Files F",
        "Open Worktree… W",
        "Open Skills S",
        "Close Tab Ctrl+Alt+W",
        "Close Project P",
        "Delete Worktree… D (greyed)",
        "Go to Projects Alt+0",
        "Preferences ,",
        "Collapse Tabs Alt+Q",
    ]
    assert menu_points_at(window, "shop")
    # Neither Alt+T nor Escape reached the page, which has the keys again.
    desktop.press("Escape")
    menu_closed(window)
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")


def test_a_right_click_shows_the_tab_and_the_menu_beside_it(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop", "work/api", "work/docs"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api", "docs")
    click(window, desktop, tab(window, "api"), "right")
    wait_until(lambda: menu(window))
    assert tab_order(window) == ["Projects", "shop", "[api]", "docs"]
    assert menu_points_at(window, "api")
    # The menu is the tab's: P closes its group, which is all there is of it.
    desktop.press("p")
    wait_until(lambda: titles(window) == ["shop", "docs"])
    menu_closed(window)
    click(window, desktop, tab(window, "Projects"), "right")
    wait_until(lambda: menu(window))
    assert tab_order(window) == ["[Projects]", "shop", "docs"]
    assert menu_points_at(window, "Projects")
    desktop.press("Escape")
    menu_closed(window)
    # A click beside the menu closes it, and the tab still takes clicks.
    click(window, desktop, tab(window, "shop"), "right")
    wait_until(lambda: menu(window))
    desktop.button(True)
    desktop.button(False)
    menu_closed(window)
    click(window, desktop, tab(window, "docs"))
    wait_until(lambda: page(window) == "/home/work/docs:")
    click(window, desktop, tab(window, "shop"))
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")


def test_a_key_in_the_menu_does_its_action_with_alt_or_without(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+2")
    wait_until(lambda: page(window) == "/home/work/api:")
    # Right after Alt+T, as a hand types it. All of these keys, as W alone opens a worktree.
    open_menu(window, desktop)
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    menu_closed(window)
    # The page got none of the keys.
    assert page(window) == "/home/work/shop:"
    open_menu(window, desktop)
    desktop.press("Alt+0")
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop"])
    menu_closed(window)
    desktop.type("shop")
    wait_until(lambda: searched(window) == "shop")


def test_t_in_the_menu_opens_a_terminal_and_alt_i_there_goes_back_to_the_page(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    open_menu(window, desktop)
    desktop.press("t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]"])
    menu_closed(window)
    wait_until(lambda: prompted(window))
    open_menu(window, desktop)
    assert menu(window)[1] == "Open in code-server I"
    desktop.press("Alt+i")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", ">_ shop"])
    menu_closed(window)
    # The page got none of the keys.
    assert page(window) == "/home/work/shop:"


def test_p_in_the_menu_closes_every_tab_of_the_project(hosts, open_window, desktop, code_server):
    """Each as its x does: a terminal asks first if something other than its shell runs."""
    vm = hosts.vm("tower", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]", "api"])
    wait_until(lambda: prompted(window))
    desktop.type("sleep 600")
    desktop.press("Enter")
    wait_until(lambda: "sleep" in hosts.tmux_in(vm, "list-panes", "-F", "#{pane_current_command}"))
    open_menu(window, desktop)
    desktop.press("p")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]", "api"])
    wait_until(lambda: "Still running: sleep" in labels(window))
    button(window, "End the session").click()
    # The tab before the project's, not another project's after it.
    wait_until(lambda: tab_order(window) == ["[Projects]", "api"])


def test_t_in_the_menu_on_projects_opens_a_terminal_at_the_row_that_has_the_focus(
    hosts, open_window, desktop
):
    hosts.vm("tower", "web", "work/shop")
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 2 folders")
    desktop.press("Down")
    wait_until(lambda: focus() is row(window, "web"))
    open_menu(window, desktop)
    assert menu(window)[:4] == [
        "New Terminal T",
        "Open in code-server I (greyed)",
        "Open in lazygit G (greyed)",
        "Open in Claude Code C (greyed)",
    ]
    desktop.press("t")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ ~]"])
    menu_closed(window)
    wait_until(lambda: prompted(window))
    # A VM is no folder: Recent has none.
    desktop.press("Alt+0")
    wait_until(lambda: list(rows(window)) == ["web"])


def test_a_picked_action_takes_the_row_that_had_the_focus_as_the_menu_opened(
    hosts, open_window, desktop
):
    """On a busy computer Qt may not have given the row its focus back yet as the action runs."""
    hosts.vm("tower", "web", "work/shop", claude=True)
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 2 folders")
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))
    desktop.press("Tab")
    wait_until(lambda: focus() is row(window, "shop"), instead=focus)
    open_menu(window, desktop)
    row(window, "shop").clearFocus()
    desktop.press("c")
    wait_until(lambda: tab_order(window) == ["Projects", "[✳ shop]"])


def test_c_and_i_in_the_menu_on_projects_open_the_folder_whose_row_has_the_focus(
    hosts, open_window, desktop, code_server
):
    """Without its code-server's tab first, so that no IDE starts before the user wants one."""
    code_server(hosts.vm("tower", "web", "work/shop", claude=True))
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 2 folders")

    def go_to_shop() -> None:
        desktop.press("Tab")
        wait_until(lambda: focus() is row(window, "shop"), instead=focus)
        open_menu(window, desktop)
        assert menu(window)[1:4] == [
            "Open in code-server I",
            "Open in lazygit G (greyed)",
            "Open in Claude Code C",
        ]

    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))
    go_to_shop()
    desktop.press("c")
    wait_until(lambda: tab_order(window) == ["Projects", "[✳ shop]"])
    menu_closed(window)
    wait_until(lambda: "claude in shop" in terminal(window))
    # It is a recent folder now, as if it had been opened with Enter.
    desktop.press("Alt+0")
    desktop.press("Escape")
    wait_until(lambda: list(rows(window)) == ["shop", "web"])
    go_to_shop()
    desktop.press("i")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", "✳ shop"])
    menu_closed(window)
    wait_until(lambda: page(window) == "/home/work/shop:")


def test_c_on_a_recent_folder_starts_its_vm_and_i_from_there_waits_with_it(
    hosts, open_window, desktop, code_server, state_path
):
    web = hosts.vm("tower", "web", "work/shop", state="off", claude=True)
    code_server(web)
    vm = f"{(web / 'uuid').read_text().strip()}@tower"
    state.update(state_path, lambda saved: replace(saved, recent=[Opened(vm, "work/shop")]))
    window = open_window()
    wait_until(lambda: rows(window).get("shop") == "~/work/shop · off [web on tower]")
    desktop.press("Tab")
    wait_until(lambda: focus() is row(window, "shop"), instead=focus)
    from_menu(window, desktop, "c")
    wait_until(lambda: tab_order(window) == ["Projects", "[✳ shop]"])
    wait_until(lambda: "claude in shop" in terminal(window), 10, lambda: labels(window))
    from_menu(window, desktop, "i")
    wait_until(lambda: page(window) == "/home/work/shop:", 10, lambda: labels(window))
    assert tab_order(window) == ["Projects", "[shop]", "✳ shop"]


def test_horda_keys_in_the_menu_close_it_and_do_what_they_do_elsewhere(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    open_menu(window, desktop)
    desktop.press("Alt+Left")
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop"])
    menu_closed(window)
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # Another key does nothing, and the menu stays.
    open_menu(window, desktop)
    desktop.press("x")
    wait_until(lambda: menu(window))
    desktop.press("Escape")
    menu_closed(window)
    desktop.type("y")
    wait_until(lambda: page(window) == "/home/work/shop:y")


def test_a_key_before_the_menu_has_the_keyboard_waits_for_it(
    hosts, open_window, desktop, code_server, monkeypatch
):
    """As typed quickly while Horda is busy. A menu closed before Qt's focus is there may leave the
    window without the keyboard: see U_qt_popup_focus."""
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    closed_with = []

    class Busy(ActionMenu):
        """Its key is typed as it shows, before it can have the keyboard."""

        def showEvent(self, event: QShowEvent) -> None:
            super().showEvent(event)
            desktop.press("0")
            time.sleep(0.2)

        def hideEvent(self, event: QHideEvent) -> None:
            closed_with.append(QGuiApplication.focusWindow() is self.windowHandle())
            super().hideEvent(event)

    monkeypatch.setattr("horda.ui.window.ActionMenu", Busy)
    desktop.press("Alt+t", until=lambda: closed_with)
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop"])
    assert closed_with == [True]
    menu_closed(window)
    desktop.type("web")
    wait_until(lambda: searched(window) == "web")


def test_a_key_that_waited_does_its_action_also_if_the_menu_is_closed_meanwhile(
    hosts, open_window, desktop, code_server, monkeypatch
):
    """As mutter closes one that it refuses the keyboard."""
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")

    class Refused(ActionMenu):
        def showEvent(self, event: QShowEvent) -> None:
            super().showEvent(event)
            desktop.press("0")
            time.sleep(0.2)

        def keyPressEvent(self, event: QKeyEvent) -> None:
            super().keyPressEvent(event)
            self.close()

    monkeypatch.setattr("horda.ui.window.ActionMenu", Refused)
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop"])


def test_alt_t_twice_opens_a_terminal_as_alt_t_and_then_t_does(
    hosts, open_window, desktop, code_server
):
    """Alt may stay held; where no terminal can open, as in the search, it only closes the menu.
    T held as the menu opens, its repeats pick nothing."""
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_menu(window, desktop)
    desktop.press("Alt+t")
    menu_closed(window)
    assert tab_order(window) == ["[Projects]"]
    desktop.type("shop")
    wait_until(lambda: searched(window) == "shop")
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # Held past the keyboard's repeat delay, as a hand slow to let go: the menu stays open.
    held = time.monotonic() + 1.5
    desktop.press("Alt+t", until=lambda: time.monotonic() > held)
    assert menu(window)
    assert tab_order(window) == ["Projects", "[shop]"]
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]"])
    menu_closed(window)
    wait_until(lambda: prompted(window))


def test_enter_picks_a_line_and_the_menu_opens_the_preferences(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    # On Projects, the first line that can be picked is the preferences'.
    open_menu(window, desktop)
    desktop.press("Enter")
    wait_until(lambda: in_preferences(window))
    desktop.press("Escape")
    preferences_closed(window)
    desktop.type("shop")
    wait_until(lambda: searched(window) == "shop")
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # From a page too, with their key.
    open_menu(window, desktop)
    desktop.press(",")
    wait_until(lambda: in_preferences(window))
    desktop.press("Escape")
    preferences_closed(window)
    desktop.type("x")
    # Once lost in CI, or taken as another key: the title says which. See design/testing.md.
    wait_until(lambda: page(window) == "/home/work/shop:x", instead=lambda: page(window))
