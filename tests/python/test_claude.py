"""Claude Code's tabs, in the whole window: C in Alt+T's menu, and Claude Code in the VM that it
opens; and a terminal where Claude Code says it runs. See D_claude."""

from pathlib import Path

from horda.ui.terminal_tab import claude_icon, terminal_icon
from horda.ui.window import Window
from tests.python.test_terminal_tab import report
from tests.support.desktop import Desktop, wait_until
from tests.support.hosts import Hosts
from tests.support.window import (
    button,
    close,
    labels,
    new_terminal,
    open_folder,
    open_menu,
    page,
    prompted,
    tab,
    tab_order,
    takes_keys,
    terminal,
)


def open_shop(window: Window, desktop: Desktop) -> None:
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))


def open_claude(window: Window, desktop: Desktop) -> None:
    """Alt+T and then C, as a hand types them: held until the menu opens, see Desktop.press."""
    open_menu(window, desktop)
    desktop.press("c")


def started(vm: Path) -> list[list[str]]:
    """Where each stand-in for Claude Code started, its mark and its process number, a list each;
    empty before one did."""
    said = vm / "claude"
    return [line.split() for line in said.read_text().splitlines()] if said.exists() else []


def sessions(hosts: Hosts, vm: Path) -> list[str]:
    return hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").split()


def test_c_in_the_menu_opens_claude_code_in_the_folder_another_each_time_after_the_tab(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", claude=True)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_claude(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[✳ shop]"])
    wait_until(lambda: "claude in shop" in terminal(window))
    ((folder, mark, pid),) = started(vm)
    assert folder == str(vm / "home/work/shop")
    shown = window.tabs.selected()
    assert shown is not None and shown.tooltip == "web on tower\n~/work/shop\nClaude Code"
    assert shown.icon is claude_icon()
    # Claude Code itself is the session's program, with no shell around it, and the session is
    # marked as Claude Code's.
    assert hosts.tmux_in(vm, "list-panes", "-a", "-F", "#{pane_pid}").split() == [pid]
    assert sessions(hosts, vm) == [f"horda-claude-{mark}"]
    # A terminal from it comes right after it, and another Claude Code from the first one right
    # after that one, before the terminal.
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window)[1:] == ["shop", "✳ shop", "[>_ shop]"])
    wait_until(lambda: prompted(window))
    desktop.press("Alt+Left")
    wait_until(lambda: tab_order(window)[1:] == ["shop", "[✳ shop]", ">_ shop"])
    open_claude(window, desktop)
    wait_until(lambda: tab_order(window)[1:] == ["shop", "✳ shop", "[✳ shop]", ">_ shop"])
    wait_until(lambda: len(started(vm)) == 2)
    # Its end closes its tab, as Claude Code's own Ctrl+D does; the tab before it is shown.
    wait_until(lambda: "claude in shop" in terminal(window))
    desktop.press("Ctrl+d")
    wait_until(lambda: tab_order(window)[1:] == ["shop", "[✳ shop]", ">_ shop"])
    assert len(sessions(hosts, vm)) == 2


def test_says_when_the_vm_has_no_claude_and_tries_again(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_claude(window, desktop)
    wait_until(lambda: "web on tower has no claude where its login shell looks." in labels(window))
    assert tab_order(window) == ["Projects", "shop", "[✳ shop]"]
    assert hosts.tmux_in(vm, "list-sessions") == ""
    hosts.add_program(vm, "claude")
    button(window, "Try again").click()
    wait_until(lambda: "claude in shop" in terminal(window))
    wait_until(lambda: "has no claude" not in labels(window))


def test_a_claude_code_tab_is_claude_codes_again_once_horda_starts_again(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", claude=True)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_claude(window, desktop)
    wait_until(lambda: "claude in shop" in terminal(window))
    close(window)
    window = open_window()
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop", "✳ shop"], 10)
    assert len(started(vm)) == 1


def test_a_terminal_has_claude_codes_icon_while_claude_code_says_it_runs_there(
    hosts, open_window, desktop, code_server
):
    """As a Claude Code started by hand does, with OSC 7501; a program's name gives only an icon
    of Horda's own. See D_claude and D_program_status."""
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shown = tab(window, ">_ shop")
    assert shown.page.icon is terminal_icon()
    report(hosts, vm, "state=idle:app=make", 1)
    wait_until(lambda: "\nreported:1" in terminal(window))
    assert shown.page.icon is terminal_icon()
    report(hosts, vm, "state=working:app=claude-code", 2)
    wait_until(lambda: shown.page.icon is claude_icon())
    assert shown.status == "working"
    report(hosts, vm, "state=clear", 3)
    wait_until(lambda: shown.page.icon is terminal_icon())
