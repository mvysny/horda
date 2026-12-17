"""Alt+A's menu, in the whole window: what can be done in the tab that is shown, with its keys."""

from horda.ui.window import Window
from tests.desktop import Desktop, wait_until
from tests.window import (
    button,
    click,
    focus,
    labels,
    menu,
    menu_closed,
    menu_points_at,
    open_folder,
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
    titles,
)


def open_menu(window: Window, desktop: Desktop) -> None:
    """Alt+A, held until the menu is open, as a hand holds it; see Desktop.press."""
    desktop.press("Alt+a", until=lambda: menu(window))


def in_preferences(window: Window) -> bool:
    """Whether the focus is in the preferences, as it is a moment after they open: before, Escape
    would go elsewhere."""
    shown = preferences_dialog(window)
    focused = focus()
    return shown is not None and focused is not None and shown.isAncestorOf(focused)


def test_alt_a_shows_under_the_tab_what_can_be_done_there_with_its_keys(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_menu(window, desktop)
    assert menu(window) == [
        "New Terminal Alt+T (greyed)",
        "Open in code-server Alt+I (greyed)",
        "Open in lazygit G (greyed)",
        "Open in Claude Code C (greyed)",
        "Close Tab Ctrl+Alt+W (greyed)",
        "Close Project P (greyed)",
        "Go to Projects Alt+0 (greyed)",
        "Preferences ,",
    ]
    assert menu_points_at(window, "Projects")
    # Escape closes it, and the search has the keys again.
    desktop.press("Escape")
    menu_closed(window)
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    open_menu(window, desktop)
    assert menu(window) == [
        "New Terminal Alt+T",
        "Open in code-server Alt+I (greyed)",
        "Open in lazygit G",
        "Open in Claude Code C",
        "Close Tab Ctrl+Alt+W",
        "Close Project P",
        "Go to Projects Alt+0",
        "Preferences ,",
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
    # A click beside the menu closes it, and the tab still takes clicks.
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
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+2")
    wait_until(lambda: page(window) == "/home/work/api:")
    # Right after Alt+A, as a hand types it.
    open_menu(window, desktop)
    desktop.press("w")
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
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    open_menu(window, desktop)
    desktop.press("t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]"])
    menu_closed(window)
    wait_until(lambda: prompted(window))
    open_menu(window, desktop)
    assert menu(window)[1] == "Open in code-server Alt+I"
    desktop.press("Alt+i")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", ">_ shop"])
    menu_closed(window)
    # The page got none of the keys.
    assert page(window) == "/home/work/shop:"


def test_p_in_the_menu_closes_every_tab_of_the_project(boxes, open_window, desktop, code_server):
    """Each as its x does: a terminal asks first if something other than its shell runs."""
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_tabs(window, desktop, "shop", "api")
    desktop.press("Alt+1")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]", "api"])
    wait_until(lambda: prompted(window))
    desktop.type("sleep 600")
    desktop.press("Enter")
    open_menu(window, desktop)
    desktop.press("p")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]", "api"])
    wait_until(lambda: "Still running: sleep" in labels(window))
    button(window, "End the session").click()
    # The tab before the project's, not another project's after it.
    wait_until(lambda: tab_order(window) == ["[Projects]", "api"])


def test_t_in_the_menu_on_projects_opens_a_terminal_at_the_row_that_has_the_focus(
    boxes, open_window, desktop
):
    boxes.vm("local", "web", "work/shop")
    window = open_window()
    wait_until(lambda: rows(window).get("web") == "Running · 2 folders")
    desktop.press("Down")
    wait_until(lambda: focus() is row(window, "web"))
    open_menu(window, desktop)
    assert menu(window)[:3] == [
        "New Terminal Alt+T",
        "Open in code-server Alt+I (greyed)",
        "Open in lazygit G (greyed)",
    ]
    desktop.press("t")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ ~]"])
    menu_closed(window)
    wait_until(lambda: prompted(window))


def test_horda_keys_in_the_menu_close_it_and_do_what_they_do_elsewhere(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")
    open_menu(window, desktop)
    desktop.press("Alt+PageUp")
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop"])
    menu_closed(window)
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    # Another key does nothing, and the menu stays. Alt+A again only closes it.
    open_menu(window, desktop)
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
    wait_until(lambda: page(window) == "/home/work/shop:x")
