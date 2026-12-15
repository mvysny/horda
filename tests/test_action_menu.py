"""Alt+A's menu, in the whole window: what can be done in the tab that is shown, with its keys."""

from horda.ui.window import Window
from tests.desktop import wait_until
from tests.window import (
    click,
    menu,
    menu_closed,
    menu_points_at,
    open_folder,
    open_tabs,
    page,
    prompted,
    searched,
    tab,
    tab_order,
    terminal,
    titles,
    widgets,
)

from gi.repository import Adw  # isort: skip - after horda.ui, which picks the versions


def preferences_open(window: Window) -> bool:
    return any(isinstance(w, Adw.PreferencesDialog) for w in widgets(window))


def in_preferences(window: Window) -> bool:
    """Whether the focus is in the preferences, as it is a moment after they open: before, Escape
    would go elsewhere."""
    focus = window.get_focus()
    return focus is not None and focus.get_ancestor(Adw.PreferencesDialog) is not None


def test_alt_a_shows_under_the_tab_what_can_be_done_there_with_its_keys(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    desktop.press("Alt+a")
    wait_until(lambda: menu(window))
    assert menu(window) == [
        "New Terminal <Alt>t (greyed)",
        "Open in code-server <Alt>i (greyed)",
        "Open in lazygit g (greyed)",
        "Close Tab <Control><Alt>w (greyed)",
        "Go to Projects <Alt>0 (greyed)",
        "Preferences comma",
    ]
    assert menu_points_at(window, "Projects")
    # Escape closes it, and the search has the keys again.
    desktop.press("Escape")
    menu_closed(window)
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+a")
    wait_until(lambda: menu(window))
    assert menu(window) == [
        "New Terminal <Alt>t",
        "Open in code-server <Alt>i (greyed)",
        "Open in lazygit g",
        "Close Tab <Control><Alt>w",
        "Go to Projects <Alt>0",
        "Preferences comma",
    ]
    assert menu_points_at(window, "shop")
    # Neither Alt+A nor Escape reached the page, which has the keys again.
    desktop.press("Escape")
    menu_closed(window)
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")


def test_a_right_click_shows_the_tab_and_the_menu_under_it(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api", "work/docs"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api", "docs")
    click(window, desktop, tab(window, "api"), "right")
    wait_until(lambda: menu(window))
    assert tab_order(window) == ["Projects", "shop", "[api]", "docs"]
    assert menu_points_at(window, "api")
    # The menu is the tab's: W closes it.
    desktop.press("w")
    wait_until(lambda: titles(window) == ["shop", "docs"])
    menu_closed(window)
    click(window, desktop, tab(window, "Projects"), "right")
    wait_until(lambda: menu(window))
    assert tab_order(window) == ["[Projects]", "shop", "docs"]
    assert menu_points_at(window, "Projects")
    desktop.press("Escape")
    menu_closed(window)
    # A click beside the menu closes it, and the tab still takes clicks; after GNOME's window
    # menu, closed so, it took none. See R_gtk_drag.
    click(window, desktop, tab(window, "shop"), "right")
    wait_until(lambda: menu(window))
    desktop.button(True)
    desktop.button(False)
    menu_closed(window)
    click(window, desktop, tab(window, "docs"))
    wait_until(lambda: page(window) == "/home/work/docs:")
    click(window, desktop, tab(window, "shop"))
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")


def test_a_key_in_the_menu_does_its_action_with_alt_or_without(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # Right after Alt+A, as a hand types it.
    desktop.press("Alt+a")
    desktop.press("t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]"])
    menu_closed(window)
    wait_until(lambda: prompted(window))
    desktop.press("Alt+a")
    wait_until(lambda: menu(window))
    assert menu(window)[1] == "Open in code-server <Alt>i"
    desktop.press("Alt+i")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", ">_ shop"])
    menu_closed(window)
    # The page got none of the keys.
    assert page(window) == "/home/work/shop:"
    desktop.press("Alt+a")
    desktop.press("w")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
    menu_closed(window)
    # Nor did the shell.
    desktop.type("pwd")
    desktop.press("Enter")
    wait_until(lambda: f"\n{vm / 'home/work/shop'}\n" in terminal(window))
    desktop.press("Alt+a")
    desktop.press("0")
    wait_until(lambda: tab_order(window) == ["[Projects]", ">_ shop"])


def test_horda_keys_in_the_menu_close_it_and_do_what_they_do_elsewhere(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Alt+a")
    desktop.press("Alt+PageUp")
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop"])
    menu_closed(window)
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # Another key does nothing, and the menu stays, also right after Alt+A, as the menu may have
    # the keyboard only a moment later. Alt+A again only closes it.
    desktop.press("Alt+a")
    desktop.press("x")
    wait_until(lambda: menu(window))
    desktop.press("Alt+a")
    menu_closed(window)
    desktop.type("y")
    wait_until(lambda: page(window) == "/home/work/shop:y")


def test_enter_picks_a_line_and_the_menu_opens_the_preferences(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    # On Projects, the first line that can be picked is the preferences'.
    desktop.press("Alt+a")
    wait_until(lambda: menu(window))
    desktop.press("Enter")
    wait_until(lambda: in_preferences(window))
    desktop.press("Escape")
    wait_until(lambda: not preferences_open(window))
    desktop.type("shop")
    wait_until(lambda: searched(window) == "shop")
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # From a page too, with their key.
    desktop.press("Alt+a")
    desktop.press(",")
    wait_until(lambda: in_preferences(window))
    desktop.press("Escape")
    wait_until(lambda: not preferences_open(window))
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
