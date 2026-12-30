"""lazygit's tabs, in the whole window: G in Alt+T's menu, and lazygit in the VM that it opens."""

from pathlib import Path

from horda.ui.window import Window
from tests.support.desktop import Desktop, wait_until
from tests.support.window import (
    button,
    close,
    labels,
    new_terminal,
    open_folder,
    open_menu,
    page,
    prompted,
    tab_order,
    takes_keys,
    terminal,
)


def open_shop(window: Window, desktop: Desktop) -> None:
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))


def open_lazygit(window: Window, desktop: Desktop) -> None:
    """Alt+T and then G, as a hand types them: held until the menu opens, see Desktop.press."""
    open_menu(window, desktop)
    desktop.press("g")


def started(vm: Path) -> list[str]:
    """Where the stand-in for lazygit started, its mark and its process number; empty before it
    did."""
    said = vm / "lazygit"
    return said.read_text().split() if said.exists() else []


def test_g_in_the_menu_opens_lazygit_in_the_folder_right_after_the_tab_and_q_closes_it(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", lazygit=True)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    # Alt+G alone is the page's.
    desktop.press("Alt+g")
    open_lazygit(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[⎇ shop]"])
    wait_until(lambda: "lazygit in shop" in terminal(window))
    folder, mark, pid = started(vm)
    assert folder == str(vm / "home/work/shop")
    shown = window.tabs.selected()
    assert shown is not None and shown.tooltip == "web on tower\n~/work/shop\nlazygit"
    # lazygit itself is the session's program, with no shell around it, and the session is marked.
    assert hosts.tmux_in(vm, "list-panes", "-a", "-F", "#{pane_pid}").split() == [pid]
    assert hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").split() == [
        f"horda-git-{mark}"
    ]
    desktop.press("q")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    assert hosts.tmux_in(vm, "list-sessions") == ""


def test_lazygit_from_a_terminal_starts_where_its_shell_is_and_a_terminal_from_it_too(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop/src", lazygit=True)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.type("cd src")
    desktop.press("Enter")
    open_lazygit(window, desktop)
    # Right after the tab it came from, as a terminal.
    wait_until(lambda: tab_order(window)[1:] == ["shop", ">_ shop", "[⎇ shop]"])
    wait_until(lambda: "lazygit in src" in terminal(window))
    assert started(vm)[0] == str(vm / "home/work/shop/src")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window)[1:] == ["shop", ">_ shop", "⎇ shop", "[>_ shop]"])
    wait_until(lambda: prompted(window))
    desktop.type("pwd")
    desktop.press("Enter")
    wait_until(lambda: f"\n{vm / 'home/work/shop/src'}\n" in terminal(window))


def test_says_when_the_vm_has_no_lazygit_and_tries_again(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_lazygit(window, desktop)
    wait_until(lambda: "web on tower has no lazygit where its login shell looks." in labels(window))
    assert tab_order(window) == ["Projects", "shop", "[⎇ shop]"]
    assert hosts.tmux_in(vm, "list-sessions") == ""
    hosts.add_lazygit(vm)
    button(window, "Try again").click()
    wait_until(lambda: "lazygit in shop" in terminal(window))
    wait_until(lambda: "has no lazygit" not in labels(window))


def test_a_lazygit_that_fails_leaves_what_it_said_in_sight_and_its_tab_closes_without_asking(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", lazygit=True)
    (vm / "broken").touch()
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_lazygit(window, desktop)
    wait_until(lambda: "Pane is dead (status 1" in terminal(window))
    # Not scrolled out of sight by tmux's line.
    assert "shop is not a git repository" in terminal(window)
    assert tab_order(window) == ["Projects", "shop", "[⎇ shop]"]
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    assert hosts.tmux_in(vm, "list-sessions") == ""


def test_a_lazygit_tab_is_lazygit_again_once_horda_starts_again(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", lazygit=True)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_lazygit(window, desktop)
    wait_until(lambda: "lazygit in shop" in terminal(window))
    before = started(vm)
    close(window)
    window = open_window()
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop", "⎇ shop"], 10)
    desktop.press("Alt+2")
    wait_until(lambda: "lazygit in shop" in terminal(window))
    assert started(vm) == before
    desktop.press("q")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
