"""Terminal tabs, in the whole window: Alt+T and then T, and the shell in the VM that it opens."""

import base64
import errno
import os
import signal
import time
import tty
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QClipboard, QGuiApplication
from PySide6.QtWidgets import QFontComboBox, QListWidget, QPushButton, QWidget

from horda import folders, state
from horda.code_server import APP_PORTS, FIRST_APP_PORT, can_listen
from horda.colours import PALETTE
from horda.recent import Opened
from horda.terminal_style import FALLBACK_FONT
from horda.ui import qtermwidget
from horda.ui.link_popup import LinkPopup
from horda.ui.qterm_view import QTermView
from horda.ui.window import AWAY_SECONDS, Window
from tests.support.desktop import Desktop, wait_until
from tests.support.hosts import Hosts, tmux_passes_status
from tests.support.window import (
    bands,
    button,
    buttons,
    cell_size,
    click,
    close,
    drawing,
    fetch,
    focus,
    from_menu,
    has_keys,
    labels,
    menu,
    menu_closed,
    new_terminal,
    open_folder,
    open_menu,
    open_terminal,
    page,
    pick_colour,
    point_at_text,
    pointer,
    preferences_closed,
    preferences_dialog,
    prompted,
    ringing,
    row,
    rows,
    searched,
    shown_terminal,
    tab,
    tab_order,
    tabs,
    takes_keys,
    terminal,
    tip,
    toasts,
    widgets,
)


def open_shop(window: Window, desktop: Desktop) -> None:
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))


def enter(desktop: Desktop, command: str) -> None:
    desktop.type(command)
    desktop.press("Enter")


def press_slowly(desktop: Desktop, *keys: str) -> None:
    """Each a moment after the one before, as a hand presses them: bash, given keys faster than
    it takes them in, may be completing or halfway through a key's sequence when Ctrl+C or the
    next command comes, and garbles them."""
    for combination in keys:
        desktop.press(combination)
        later = time.monotonic() + 0.3
        wait_until(lambda later=later: time.monotonic() > later)


def shown_tooltip(window: Window) -> str:
    shown = window.tabs.selected()
    assert shown is not None
    return shown.tooltip


def close_shown(window: Window) -> None:
    """As its close button does."""
    shown = window.tabs.selected()
    assert shown is not None
    window.tabs.close_page(shown)


def test_opens_a_shell_in_the_folder_right_after_the_tab(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+Home")
    open_folder(window, desktop, "api")
    wait_until(lambda: page(window) == "/home/work/api:")
    desktop.press("Alt+1")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]", "api"])
    # In the folder, and the terminal has the keyboard.
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop'}\n" in terminal(window))
    # Another one from code-server goes right after it too, before the one that came first.
    first = window.tabs.selected()
    desktop.press("Alt+1")
    new_terminal(window, desktop)
    wait_until(lambda: window.tabs.selected() not in (first, window.tabs.pages()[1]))
    assert tab_order(window) == ["Projects", "shop", "[>_ shop]", ">_ shop", "api"]
    assert window.tabs.pages()[3] is first
    wait_until(lambda: prompted(window))
    # The shell's end closes it, and the tab before it in its project is shown.
    enter(desktop, "exit")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", ">_ shop", "api"])


def test_without_qtermwidget_a_toast_says_why_there_is_no_terminal_and_so_do_the_preferences(
    hosts, open_window, desktop, code_server, monkeypatch
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    monkeypatch.setattr(qtermwidget, "_loaded", "no such file")
    window = open_window()
    open_shop(window, desktop)
    open_menu(window, desktop)
    desktop.press("t")
    missing = f"{qtermwidget.LIBRARY} doesn't load: no such file"
    wait_until(lambda: toasts(window) == [f"No terminal in web on tower: {missing}"])
    assert tab_order(window) == ["Projects", "[shop]"]
    menu_closed(window)
    desktop.press("Alt+Home")
    open_preferences(window, desktop)
    assert f"No terminals: {missing}" in labels(window)


def test_the_preferences_open_also_where_a_terminal_gets_no_pty(
    hosts, open_window, desktop, monkeypatch
):
    def no_pty(fd: int) -> None:
        raise OSError(errno.EMFILE, "Too many open files")

    hosts.vm("tower", "web")
    window = open_window()
    monkeypatch.setattr(tty, "setraw", no_pty)
    open_preferences(window, desktop)
    why = "qtermwidget's pty doesn't work: [Errno 24] Too many open files"
    assert f"No terminals: {why}" in labels(window)


def test_the_shells_end_closes_its_tab_whatever_tmux_is_told(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    # The user's own: a session's end moves its terminal to another session.
    (vm / "home/.tmux.conf").write_text("set -g detach-on-destroy off\n")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    new_terminal(window, desktop)
    wait_until(lambda: len(tab_order(window)) == 4 and prompted(window))
    enter(desktop, "exit")
    wait_until(lambda: len(tab_order(window)) == 3)
    # The other terminal still shows its own session, and nothing else does.
    sessions = hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").split()
    assert len(sessions) == 1
    assert hosts.tmux_in(vm, "list-clients", "-F", "#{session_name}").split() == sessions


def test_a_terminal_from_a_terminal_starts_where_its_shell_is(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop/src")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "cd src")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window)[1:] == ["shop", ">_ shop", "[>_ shop]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop/src'}\n" in terminal(window))
    # Its title names the folder where the first one started, and so does its tooltip.
    assert shown_tooltip(window) == "web on tower\n~/work/shop"


def test_what_is_typed_before_ssh_runs_reaches_the_shell(hosts, open_window, desktop, code_server):
    """Right after Alt+T and then T, while ssh connects, which it takes a second for here: a
    terminal without a pty would drop the keys."""
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "slow").touch()
    new_terminal(window, desktop)
    enter(desktop, "echo ahea''d")
    wait_until(lambda: "\nahead\n" in terminal(window), 10)


def test_what_is_typed_while_it_connects_again_never_runs(hosts, open_window, desktop, code_server):
    """Once connected, it would run long after it was typed, and after what the banner said."""
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "refuses-login").touch()
    new_terminal(window, desktop)
    wait_until(lambda: "Connecting again" in labels(window))
    enter(desktop, "echo lea''ked")
    typed = time.monotonic()
    wait_until(lambda: time.monotonic() > typed + 0.5)  # Qt has the keys
    (vm / "refuses-login").unlink()
    wait_until(lambda: prompted(window), 20)
    enter(desktop, "echo af''ter")
    wait_until(lambda: "\nafter\n" in terminal(window))
    assert "leaked" not in terminal(window)


def test_a_terminal_whose_shell_is_gone_passes_on_its_folder(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "refuses-login").touch()
    new_terminal(window, desktop)
    wait_until(lambda: "web doesn't let this host in" in labels(window))
    (vm / "refuses-login").unlink()
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window)[1:] == ["shop", ">_ shop", "[>_ shop]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop'}\n" in terminal(window))


def test_a_terminal_starts_in_the_folder_that_the_page_went_to(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("u")
    wait_until(lambda: page(window) == "/home/work:")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ work]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work'}\n" in terminal(window))


def test_a_folder_name_is_never_a_command(hosts, open_window, desktop, code_server):
    name = 'it\'s $(touch pwned) `touch pwned` \\ "x"'
    vm = hosts.vm("tower", "web", f"work/{name}")
    code_server(vm)
    window = open_window(wide=True)  # the whole folder fits in a line of the terminal
    open_folder(window, desktop, "pwned")
    wait_until(lambda: page(window) == f"/home/work/{name}:")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", name, f"[>_ {name}]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work' / name}\n" in terminal(window))
    assert not list(vm.rglob("pwned"))


def test_a_terminal_has_the_colour_of_its_vm(hosts, open_window, desktop, code_server):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: tabs(window) == [("shop", PALETTE[0]), (">_ shop", PALETTE[0])])
    desktop.press("Alt+Home")
    wait_until(lambda: "web" in rows(window))
    pick_colour(window, desktop, "web", "No colour")
    wait_until(lambda: tabs(window) == [("shop", None), (">_ shop", None)])


def test_the_title_that_a_program_sets_takes_the_place_of_the_folders_name(
    hosts, open_window, desktop, code_server
):
    """As text, never markup, and at the end of the tooltip. The tab is as wide whatever its title
    says, so that the tabs after it stay where they are."""
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shown = tab(window, ">_ shop")
    # The VM's host name, a pane's title until a program sets one, isn't shown.
    assert shown.text == "shop"
    width = shown.width()
    # Short enough to fit whole in any font the tests' window may have, see design/testing.md.
    enter(desktop, "printf '\\033]2;Fix <b>cart</b>\\007'")
    wait_until(lambda: shown.text == "Fix <b>cart</b>")
    assert tip(shown).splitlines() == ["web on tower", "~/work/shop", "Fix <b>cart</b>"]
    assert shown.width() == width
    enter(desktop, "printf '\\033]2;%s\\007' 'and a title far too long to fit in the tab'")
    wait_until(lambda: shown.text.startswith("and a title") and shown.text.endswith("…"))
    assert tip(shown).splitlines()[2] == "and a title far too long to fit in the tab"
    assert shown.width() == width
    enter(desktop, "printf '\\033]2;\\007'")
    wait_until(lambda: shown.text == "shop")
    assert (tip(shown), shown.width()) == ("web on tower\n~/work/shop", width)


def test_alt_t_t_in_the_search_opens_no_terminal(hosts, open_window, desktop):
    """T is greyed out there, so it does nothing, and Alt+T again only closes the menu."""
    hosts.vm("tower", "web", "work/shop")
    window = open_window()
    wait_until(lambda: "web" in rows(window))
    open_menu(window, desktop)
    desktop.press("t")
    assert menu(window)
    desktop.press("Alt+t")
    menu_closed(window)
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))
    assert searched(window) == "shop"
    assert tab_order(window) == ["[Projects]"]


def test_a_vms_terminal_button_opens_its_home_folder_in_the_vms_group_after_the_projects(
    hosts, open_window, desktop, code_server
):
    web = hosts.vm("tower", "web", "work/shop")
    code_server(web)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+Home")
    wait_until(lambda: rows(window).get("web") == "Running · 2 folders")
    button(window, "Terminal").setFocus()
    desktop.press("Enter")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ ~]"] and prompted(window))
    wait_until(lambda: bands(window) == ["shop | IDE", "🖥 web on tower | [>_ ~]"])
    assert shown_tooltip(window) == "web on tower\n~"
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{web / 'home'}\n" in terminal(window))


def test_alt_t_t_in_projects_opens_a_terminal_at_the_row_that_has_the_focus(
    hosts, open_window, desktop, code_server
):
    """On a VM's row in its home folder, in the VM's own group; on a folder's in that folder, in
    its group. A paused VM gets none, and Horda says why."""
    web = hosts.vm("tower", "web", "work/shop", "work/api")
    hosts.vm("tower", "phone", state="paused")
    code_server(web)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+Home")
    wait_until(lambda: rows(window).get("web") == "Running · 3 folders")
    # Down from the search: the folder opened last, then the VMs below it.
    for title in ("shop", "phone"):
        desktop.press("Down")
        wait_until(lambda title=title: focus() is row(window, title))
    from_menu(window, desktop, "t")
    wait_until(
        lambda: "No terminal in phone on tower: it is paused or shutting down" in labels(window)
    )
    assert tab_order(window) == ["[Projects]", "shop"]
    desktop.press("Down")
    wait_until(lambda: focus() is row(window, "web"))
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ ~]"] and prompted(window))
    assert shown_tooltip(window) == "web on tower\n~"
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{web / 'home'}\n" in terminal(window))
    # A match of the search, in its folder.
    desktop.press("Alt+Home")
    desktop.type("api")
    wait_until(lambda: "api" in rows(window))
    desktop.press("Down")
    wait_until(lambda: focus() is row(window, "api"))
    new_terminal(window, desktop)
    # In its group, after shop's and before the VM's own.
    wait_until(lambda: tab_order(window)[2] == "[>_ api]" and prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{web / 'home/work/api'}\n" in terminal(window))


def test_the_terminal_button_of_a_vm_that_is_off_starts_it_and_the_tab_waits_until_it_booted(
    hosts, open_window, desktop
):
    web = hosts.vm("tower", "web", state="off")
    address = (web / "address").read_text()
    (web / "address").write_text("")  # it boots, and has none yet
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Off"})
    button(window, "Terminal").setFocus()
    desktop.press("Enter")
    wait_until(
        lambda: "web on tower is booting up…\nweb has no network address yet" in labels(window)
    )
    assert tab_order(window) == ["Projects", "[>_ ~]"]
    # It says so all along, also while it tries again.
    enter(desktop, "touch typed-while-it-boots")
    # sshd's turn to refuse, as before anybody may log in.
    (web / "refuses-login").touch()
    (web / "address").write_text(address)
    wait_until(lambda: "booting up…\nweb doesn't let this host in" in labels(window), 10)
    (web / "refuses-login").unlink()
    wait_until(lambda: prompted(window), 10)
    assert "booting" not in labels(window)
    enter(desktop, "pwd; ls")
    wait_until(lambda: f"\n{web / 'home'}\n" in terminal(window))
    assert not (web / "home" / "typed-while-it-boots").exists()
    # The VM runs now, for a terminal from this one too: it isn't started again.
    (web / "cannot-start").touch()
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))


def test_a_terminal_says_why_its_vm_does_not_start_and_starts_it_again(hosts, open_window, desktop):
    web = hosts.vm("tower", "web", state="off")
    (web / "cannot-start").touch()
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "Off"})
    button(window, "Terminal").setFocus()
    desktop.press("Enter")
    wait_until(lambda: "web on tower didn't start: error: Failed to start domain" in labels(window))
    (web / "cannot-start").unlink()
    button(window, "Try again").click()
    wait_until(lambda: prompted(window), 10)
    assert "Try again" not in labels(window) and "start" not in labels(window)


def test_a_tab_that_waits_for_its_vm_closes_at_once(hosts, open_window, desktop):
    web = hosts.vm("tower", "web", state="off")
    (web / "address").write_text("")
    window = open_window()
    wait_until(lambda: rows(window) == {"web": "Off"})
    button(window, "Terminal").setFocus()
    desktop.press("Enter")
    wait_until(lambda: "web on tower is booting up…" in labels(window))
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["[Projects]"])
    assert not toasts(window)


def test_says_when_ssh_fails_and_connects_again(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "refuses-login").touch()
    new_terminal(window, desktop)
    wait_until(lambda: "web doesn't let this host in" in labels(window))
    # With how to repair the login, and it tries again by itself.
    assert "Put its key into ~/.ssh/authorized_keys of " in labels(window)
    assert "Connecting again…" in labels(window)
    (vm / "refuses-login").unlink()
    button(window, "Connect again").click()
    wait_until(lambda: prompted(window))
    wait_until(lambda: "let this host in" not in labels(window))


def cut(hosts: Hosts, vm: Path) -> None:
    """Ends the terminals' connections to the VM, as a suspend of the client machine would."""
    (vm / "cut").touch()
    for client in hosts.tmux_in(vm, "list-clients", "-F", "#{client_name}").split():
        hosts.tmux_in(vm, "detach-client", "-t", client)


def test_a_lost_connection_comes_back_to_the_session_as_it_was(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "echo before")
    wait_until(lambda: "\nbefore\n" in terminal(window))
    shell = (vm / "shell").read_text()
    cut(hosts, vm)
    wait_until(lambda: len((vm / "terminals").read_text().split()) == 2)
    wait_until(lambda: "\nbefore\n" in terminal(window) and prompted(window))
    enter(desktop, "echo after")
    wait_until(lambda: "\nafter\n" in terminal(window))
    assert (vm / "shell").read_text() == shell
    assert "The connection to web on tower ended." not in labels(window)


def test_keeps_trying_until_it_connects(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    (vm / "refuses-login").touch()
    cut(hosts, vm)
    # At once, after a second, after two more, and so on.
    wait_until(lambda: "web doesn't let this host in" in labels(window))
    assert "Connecting again…" in labels(window)
    assert len((vm / "terminals").read_text().split()) == 1
    (vm / "refuses-login").unlink()
    wait_until(lambda: prompted(window) and "Connecting again" not in labels(window), 10)


def test_connects_again_on_waking_up(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shell = (vm / "shell").read_text()
    desktop.wake()
    wait_until(lambda: len((vm / "terminals").read_text().split()) == 2)
    wait_until(lambda: prompted(window))
    enter(desktop, "echo awake")
    wait_until(lambda: "\nawake\n" in terminal(window))
    assert (vm / "shell").read_text() == shell


def test_says_when_detached(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    for client in hosts.tmux_in(vm, "list-clients", "-F", "#{client_name}").split():
        hosts.tmux_in(vm, "detach-client", "-t", client)
    wait_until(
        lambda: "Detached from the session in web on tower, which goes on." in labels(window)
    )
    button(window, "Connect again").click()
    wait_until(lambda: prompted(window) and "Detached" not in labels(window))


def test_says_when_the_session_is_gone(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "echo last words")
    wait_until(lambda: "\nlast words\n" in terminal(window))
    # As when the VM restarts: tmux's server, which writes to the terminal, doesn't get to put it
    # right, and its client, stopped, can't either.
    (vm / "slow").touch()
    (vm / "cut").touch()
    clients = [int(pid) for pid in hosts.tmux_in(vm, "list-clients", "-F", "#{client_pid}").split()]
    for client in clients:
        os.kill(client, signal.SIGSTOP)
    os.kill(int(hosts.tmux_in(vm, "display-message", "-p", "#{pid}")), signal.SIGKILL)
    for client in clients:
        os.kill(client, signal.SIGKILL)
    wait_until(lambda: "The session in web on tower is gone" in labels(window), 10)
    assert "last words" in terminal(window)
    # Nothing left to end.
    close_shown(window)
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])


def runs(pid: str) -> bool:
    """Whether the process hasn't ended. One that outlived its parent, tmux's server, may stay a
    zombie: in a container whose first process, as in CI's, never waits for its orphans."""
    try:
        stat = Path("/proc", pid, "stat").read_text()
    except FileNotFoundError:
        return False
    return stat.rpartition(")")[2].split()[0] != "Z"


def test_closing_the_tab_ends_the_shell(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shell = (vm / "shell").read_text().strip()
    assert runs(shell)
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: page(window) == "/home/work/shop:")
    wait_until(lambda: not runs(shell))
    assert hosts.tmux_in(vm, "list-sessions") == ""


def test_closing_the_tab_asks_first_if_something_runs(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shell = (vm / "shell").read_text().strip()
    enter(desktop, "sleep 600")
    wait_until(lambda: "sleep" in hosts.tmux_in(vm, "list-panes", "-F", "#{pane_current_command}"))
    close_shown(window)
    wait_until(lambda: "Still running: sleep" in labels(window))
    assert "End the session in web on tower?" in labels(window)
    assert buttons(window) == ["!End the session!", "Cancel"]
    # Closed before that, it would look as if the window had the keys: see U_qt_popup_focus.
    wait_until(lambda: QGuiApplication.focusWindow() not in (None, window.windowHandle()))
    button(window, "Cancel").click()
    wait_until(lambda: "Still running" not in labels(window))
    assert tab_order(window) == ["Projects", "shop", "[>_ shop]"]
    assert runs(shell)
    # Ctrl+Alt+W asks as its close button does.
    wait_until(lambda: has_keys(window))  # takes the keys again after the dialog
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: "Still running: sleep" in labels(window))
    button(window, "End the session").click()
    wait_until(lambda: page(window) == "/home/work/shop:")
    wait_until(lambda: not runs(shell))


def test_alt_t_i_shows_the_code_server_of_the_terminals_group(
    hosts, open_window, desktop, code_server
):
    """Its folder's, wherever the terminal's shell went."""
    code_server(hosts.vm("tower", "web", "work/shop", "work/api"))
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "cd ../api")
    # Its tab was closed: it comes back first in the group.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
    from_menu(window, desktop, "i")
    wait_until(lambda: page(window) == "/home/work/shop:")
    assert tab_order(window) == ["Projects", "[shop]", ">_ shop"]
    # It has a tab: that one is shown.
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window) and tab_order(window)[2] == "[>_ shop]")
    from_menu(window, desktop, "i")
    wait_until(lambda: page(window) == "/home/work/shop:")
    assert tab_order(window) == ["Projects", "[shop]", ">_ shop"]


def test_alt_t_i_knows_that_the_vm_runs_also_after_the_tab_that_started_it(
    hosts, open_window, desktop, code_server, state_path
):
    web = hosts.vm("tower", "web", "work/shop", state="off")
    code_server(web)
    state.update(
        state_path,
        lambda saved: replace(
            saved, recent=[Opened(f"{(web / 'uuid').read_text().strip()}@tower", "work/shop")]
        ),
    )
    window = open_window()
    wait_until(lambda: rows(window).get("shop") == "~/work/shop · off [web on tower]")
    desktop.press("Tab")
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
    # Without an address for a moment, the new tab says so, rather than that the VM boots.
    address = (web / "address").read_text()
    (web / "address").write_text("")
    from_menu(window, desktop, "i")
    wait_until(
        lambda: "web on tower: web has no network address yet\nTrying again…" in labels(window)
    )
    assert "booting" not in labels(window)
    (web / "address").write_text(address)
    wait_until(lambda: page(window) == "/home/work/shop:", 10)


def test_alt_t_i_says_why_not_from_a_terminal_outside_the_home(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    hosts.tmux_in(vm, "new-session", "-d", "-s", "elsewhere", "-c", str(vm))
    window = open_window()
    wait_until(lambda: len(tab_order(window)) == 2, 10)
    desktop.press("Alt+Right")
    wait_until(lambda: prompted(window))
    from_menu(window, desktop, "i")
    wait_until(lambda: f"in the home of web on tower only, not {vm}" in labels(window))
    assert len(tab_order(window)) == 2


def test_closing_horda_leaves_the_session(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shell = (vm / "shell").read_text().strip()
    # Horda's tabs list the sessions, and the wheel scrolls back.
    session = hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip()
    assert session.startswith("horda-")
    assert hosts.tmux_in(vm, "show-options", "-v", "-t", session, "status") == "off\n"
    assert hosts.tmux_in(vm, "show-options", "-v", "-t", session, "mouse") == "on\n"
    assert hosts.tmux_in(vm, "show-options", "-v", "-t", session, "detach-on-destroy") == "on\n"
    close(window)
    wait_until(lambda: hosts.tmux_in(vm, "list-clients") == "")
    assert runs(shell)
    assert hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip() == session


def test_a_touchpad_scrolls_back_about_as_far_as_the_fingers_moved(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "for i in {1..300}; do echo $i; done")
    wait_until(lambda: "\n300\n" in terminal(window))
    desktop.point()
    desktop.scroll(-100)
    wait_until(lambda: scrolled(hosts, vm) > 0)
    later = time.monotonic() + 0.5
    wait_until(lambda: time.monotonic() > later)
    # A click of the wheel for every line's height of the finger, as VTE does, about 6 for 100 px:
    # the first starts copy mode, and each other one scrolls 5 lines. Each pixel a click would be
    # 495.
    assert 0 < scrolled(hosts, vm) <= 50


def test_tmuxs_own_keys_are_off_the_users_too(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    # The user's own: Ctrl+Space and then C opens a window, Alt+Up shows the session before.
    (vm / "home/.tmux.conf").write_text(
        "set -g prefix C-Space\nbind c new-window\nbind -n M-Up switch-client -p\n"
    )
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    session = hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip()
    hosts.tmux_in(vm, "new-session", "-d", "-s", "mine")
    # The shell gets them all, and then this.
    press_slowly(desktop, "Ctrl+ ", "c", "Ctrl+b", "c", "Alt+Up", "Ctrl+c")
    wait_until(lambda: "^C" in terminal(window) and prompted(window))
    enter(desktop, "echo still here")
    wait_until(lambda: "\nstill here\n" in terminal(window))
    windows = hosts.tmux_in(vm, "list-windows", "-a", "-F", "#{session_name}").split()
    assert sorted(windows) == sorted([session, "mine"])
    assert hosts.tmux_in(vm, "list-clients", "-F", "#{client_session}").split() == [session]


# Says which keys it got, on a screen of its own, as an editor has one.
KEYS_PROGRAM = """\
import os, sys, termios, tty
before = termios.tcgetattr(0)
sys.stdout.write("\\033[?1049hready")
sys.stdout.flush()
tty.setraw(0)
got = os.read(0, 32)
termios.tcsetattr(0, termios.TCSADRAIN, before)
sys.stdout.write("\\033[?1049l")
print("got", repr(got.decode()))
"""


def test_shift_page_up_scrolls_back_unless_the_program_has_a_screen_of_its_own(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/keys.py").write_text(KEYS_PROGRAM)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "for i in {1..300}; do echo $i; done")
    wait_until(lambda: "\n300\n" in terminal(window))
    desktop.press("Shift+PageUp")
    wait_until(lambda: scrolled(hosts, vm) > 0)
    page = scrolled(hosts, vm)
    desktop.press("Shift+PageUp")
    wait_until(lambda: scrolled(hosts, vm) == 2 * page)
    desktop.press("Shift+PageDown")
    wait_until(lambda: scrolled(hosts, vm) == page)
    # Scrolled to the end, back at the shell.
    desktop.press("Shift+PageDown")
    wait_until(lambda: scrolled(hosts, vm) == -1)
    enter(desktop, "python3 ~/keys.py")
    wait_until(lambda: terminal(window).strip() == "ready")
    desktop.press("Shift+PageUp")
    wait_until(lambda: "got '\\x1b[5;2~'" in terminal(window))
    assert scrolled(hosts, vm) == -1


def slow_escape(vm: Path) -> None:
    """Has the VM's tmux wait a minute for what may follow an ESC, and puts KEYS_PROGRAM there."""
    (vm / "home/.tmux.conf").write_text("set -s escape-time 60000\n")
    (vm / "home/keys.py").write_text(KEYS_PROGRAM)


def escape_comes_at_once(window: Window, desktop: Desktop) -> None:
    """In the shown terminal, of a VM that `slow_escape` got ready."""
    for keys in ("Escape", "Ctrl+["):
        enter(desktop, "clear; python3 ~/keys.py")
        wait_until(lambda: terminal(window).strip() == "ready")
        desktop.press(keys)
        wait_until(lambda: "got '\\x1b'" in terminal(window) and prompted(window))


def test_tmux_never_holds_escape_back(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    slow_escape(vm)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    escape_comes_at_once(window, desktop)


def scrolled(hosts: Hosts, vm: Path) -> int:
    """How many lines tmux's copy mode is scrolled back in the VM's one session, -1 if not in it."""
    session = hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip()
    lines = "#{?pane_in_mode,#{scroll_position},-1}"
    return int(hosts.tmux_in(vm, "display-message", "-p", "-t", session, lines))


def test_every_session_has_a_tab_once_horda_starts_again(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "x=be''fore; echo $x")
    wait_until(lambda: "\nbefore\n" in terminal(window))
    close(window)
    # And one made by hand, whose name and folder are the VM's words.
    hosts.tmux_in(vm, "new-session", "-d", "-s", "<b>mine", "-c", str(vm / "home/work/api"))
    window = open_window()
    # With the code-server of the project that came back, but not for the one made by hand.
    order = ["[Projects]", "shop", ">_ shop", ">_ api"]
    wait_until(lambda: tab_order(window) == order, 10)
    assert window.tabs.pages()[3].tooltip == "web on tower\n~/work/api"
    # The tree shows a tab a moment after its page is there.
    wait_until(lambda: tabs(window) == [(title, PALETTE[0]) for title in order[1:]])
    # The same shell as before.
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    enter(desktop, "echo $x-again")
    wait_until(lambda: "\nbefore-again\n" in terminal(window))
    # A terminal from it starts where its shell is, and doesn't come twice.
    enter(desktop, "cd ../api")
    new_terminal(window, desktop)
    wait_until(lambda: tab_order(window)[3] == "[>_ shop]" and prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/api'}\n" in terminal(window))
    assert len(hosts.tmux_in(vm, "list-sessions").splitlines()) == 3
    assert len(tab_order(window)) == 5


def test_a_session_made_elsewhere_gets_a_tab_once_the_user_comes_back(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    hosts.tmux_in(vm, "new-session", "-d", "-c", str(vm / "home/work/api"))
    pause(AWAY_SECONDS + 0.5)
    assert tab_order(window) == ["Projects", "shop", "[>_ shop]"]
    other.close()
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]", ">_ api"])
    # And as Projects is shown, where the one from before doesn't come twice.
    hosts.tmux_in(vm, "new-session", "-d", "-c", str(vm / "home"))
    desktop.press("Alt+0")
    wait_until(lambda: len(tab_order(window)) == 5, instead=lambda: tab_order(window))
    # One whose tab was closed has none again.
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window) and has_keys(window))
    close_shown(window)
    wait_until(lambda: ">_ shop" not in str(tab_order(window)))
    order = tab_order(window)
    desktop.press("Alt+0")
    pause(2)
    assert [each.strip("[]") for each in tab_order(window)] == [each.strip("[]") for each in order]


def test_every_session_has_a_tab_also_if_the_folders_can_not_be_listed(
    hosts, open_window, monkeypatch
):
    vm = hosts.vm("tower", "web", "work/shop")
    hosts.tmux_in(vm, "new-session", "-d", "-s", "mine", "-c", str(vm / "home/work/shop"))
    monkeypatch.setattr(folders, "MOST_LISTED", 10)
    window = open_window()
    wait_until(lambda: "so Horda stopped it" in rows(window).get("web", ""))
    wait_until(lambda: tab_order(window) == ["[Projects]", ">_ shop"])


def test_code_server_comes_back_with_its_projects_terminals_and_loads_once_shown(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", "work/api", "work/docs")
    server = code_server(vm)
    window = open_window()
    # docs has no terminal, and the VM's own group no folder to open.
    for name in ("docs", "shop", "api"):
        open_folder(window, desktop, name)
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        if name != "docs":
            open_terminal(window, desktop)
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))
    button(window, "Terminal").setFocus()
    desktop.press("Enter")
    wait_until(lambda: tab_order(window)[-1] == "[>_ ~]" and prompted(window))
    close(window)
    before = server.logins
    window = open_window()
    came = ["shop | IDE >_ shop", "api | IDE >_ api", "🖥 web on tower | >_ ~"]
    wait_until(lambda: bands(window) == came, 10)
    assert tab_order(window)[0] == "[Projects]"
    # Each page logs in as it loads, and all of a VM's that are there as soon as ssh connects: only
    # the one that is shown.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    assert server.logins == before + 1
    desktop.press("Alt+3")
    wait_until(lambda: page(window) == "/home/work/api:", 10)
    assert server.logins == before + 2


def test_code_server_comes_back_also_where_no_terminal_can_be_drawn(
    hosts, open_window, desktop, code_server, monkeypatch
):
    code_server(hosts.vm("tower", "web", "work/shop", "work/api"))
    window = open_window()
    for name in ("shop", "api"):
        open_folder(window, desktop, name)
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        open_terminal(window, desktop)
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))
    close(window)
    monkeypatch.setattr(qtermwidget, "_loaded", "no such file")
    window = open_window()
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop", "api"], 10)
    # Once, not for each session.
    missing = f"{qtermwidget.LIBRARY} doesn't load: no such file"
    wait_until(lambda: toasts(window) == [f"No terminal in web on tower: {missing}"])


def test_code_server_does_not_come_back_beside_the_tab_that_is_there(
    hosts, open_window, desktop, code_server
):
    """Opened before the VM said which sessions it has."""
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    open_terminal(window, desktop)
    close(window)
    (vm / "slow").touch()
    window = open_window()
    wait_until(lambda: "shop" in rows(window))
    # From Recent, as Enter in the search waits for the folders, which come after the sessions.
    wait_until(lambda: has_keys(window))
    row(window, "shop").setFocus()
    desktop.press("Enter")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    wait_until(lambda: len(tab_order(window)) > 2, 10)
    assert tab_order(window) == ["Projects", "[shop]", ">_ shop"]


def test_a_terminal_whose_group_moves_keeps_its_connection(
    hosts, open_window, desktop, code_server
):
    """As another group comes before it: here a project's before the VM's own."""
    vm = hosts.vm("tower", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+Home")
    wait_until(lambda: rows(window).get("web") == "Running · 3 folders")
    button(window, "Terminal").setFocus()
    desktop.press("Enter")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ ~]"] and prompted(window))
    enter(desktop, "x=be''fore; echo $x")
    wait_until(lambda: "\nbefore\n" in terminal(window))
    desktop.press("Alt+Home")
    open_folder(window, desktop, "api")
    wait_until(lambda: bands(window) == ["shop | IDE", "api | [IDE]", "🖥 web on tower | >_ ~"])
    desktop.press("Alt+3")
    wait_until(lambda: tab_order(window)[-1] == "[>_ ~]")
    enter(desktop, "echo $x-again")
    wait_until(lambda: "\nbefore-again\n" in terminal(window))
    assert len((vm / "terminals").read_text().split()) == 1
    assert "ended" not in labels(window)


def test_copies_and_pastes_with_ctrl_shift(hosts, open_window, desktop, code_server):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "echo copied")
    wait_until(lambda: "\ncopied\n" in terminal(window))
    shown = shown_terminal(window)
    assert shown is not None
    shown.select_all()
    desktop.press("Ctrl+Shift+c")
    clipboard = QGuiApplication.clipboard()
    wait_until(lambda: "copied" in clipboard.text())
    clipboard.setText("echo pasted")
    desktop.press("Ctrl+Shift+v")
    wait_until(lambda: terminal(window).rstrip().endswith("echo pasted"))
    desktop.press("Enter")
    wait_until(lambda: "\npasted\n" in terminal(window))


BLOCK = "\na1    make build\na2      --verbose\n\na4    make test\n\n"
"""Lines indented, one more than the others, between blank lines, with text left of them."""

RECTANGLE = "make build\n  --verbose\n\nmake test"
"""What `drag_rectangle` copies of BLOCK."""


def drag_rectangle(window: Window, desktop: Desktop) -> None:
    """Drags a rectangle with Ctrl and Shift over BLOCK, which the terminal shown shows: from the
    blank line above it, right of a1 and left of the indent, to the blank line below it, past its
    lines' ends. Lets go of the keys once the window has taken in the release (R_headless_keys)."""
    shown = point_at_text(window, desktop, "build")  # a1's line, column 13.5
    width, height = cell_size(shown)
    desktop.move(-10 * width, -height, 2)
    with desktop.holding("Ctrl"), desktop.holding("Shift"):
        pause(0.3)
        desktop.button(True)
        desktop.move(27 * width, 5 * height, 5)
        desktop.button(False)
        pause(0.3)


def test_a_drag_with_ctrl_and_shift_copies_a_rectangle_without_its_margins(
    hosts, open_window, desktop, code_server
):
    # As VTE and Alacritty select one with Ctrl, with Shift as tmux takes the mouse: its lines
    # without the indent that they share, the spaces at their ends and the blank lines around them.
    # See D_rectangle_copy.
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/block.txt").write_text(BLOCK)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "cat block.txt")
    wait_until(lambda: "\na4    make test\n" in terminal(window))
    drag_rectangle(window, desktop)
    copied_rectangle(desktop)


def copied_rectangle(desktop: Desktop) -> None:
    """Waits until the primary selection holds RECTANGLE, and then the clipboard, after
    Ctrl+Shift+C."""
    clipboard = QGuiApplication.clipboard()

    def selected() -> str:
        return clipboard.text(QClipboard.Mode.Selection)

    wait_until(lambda: selected() == RECTANGLE, instead=selected)
    desktop.press("Ctrl+Shift+c")
    wait_until(lambda: clipboard.text() == RECTANGLE, instead=clipboard.text)


HAND = Qt.CursorShape.PointingHandCursor
TEXT = Qt.CursorShape.IBeamCursor
ARROW = Qt.CursorShape.ArrowCursor


def shift_click(desktop: Desktop, shell: QTermView) -> None:
    """Holds Shift until the pointer is a hand over the link, and clicks; lets go of Shift once
    the window has taken in the click, as a hand does: the compositor may send the click after a
    key that came later (R_headless_keys)."""
    with desktop.holding("Shift"):
        wait_until(lambda: pointer(shell) == HAND)
        desktop.button(True)
        desktop.button(False)
        later = time.monotonic() + 0.3
        wait_until(lambda: time.monotonic() > later)


def test_shift_click_opens_a_link_in_the_normal_browser(hosts, open_window, desktop, code_server):
    # As in Alacritty under tmux, which takes the mouse: with Shift. The address as the screen shows
    # it, without the full stop after it. See D_terminal_links.
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/links.txt").write_text("Docs at https://example.com/docs?a=1&b=2.\n")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "cat links.txt")
    wait_until(lambda: "\nDocs at" in terminal(window))
    shell = point_at_text(window, desktop, "example.com")
    # Without Shift, the click is tmux's, and the pointer is an arrow. Taken in before Shift comes,
    # as from a hand: the compositor may send a click after a key that came later. And long enough
    # ago for the next one not to make it a double click.
    desktop.button(True)
    desktop.button(False)
    later = time.monotonic() + 0.5
    wait_until(lambda: time.monotonic() > later)
    assert pointer(shell) == ARROW
    shift_click(desktop, shell)
    opened = hosts.root / "opened"
    wait_until(opened.exists)
    assert opened.read_text() == "open https://example.com/docs?a=1&b=2\n"
    wait_until(lambda: pointer(shell) == ARROW)


def test_a_drag_from_a_link_selects_and_opens_nothing(hosts, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/links.txt").write_text("Docs at https://example.com/docs\n")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "cat links.txt")
    wait_until(lambda: "\nDocs at" in terminal(window))
    # Its middle is between two cells, behind the l: the drag goes back over 3 letters. With Shift
    # held, the pointer is an I-beam off the link.
    shell = point_at_text(window, desktop, "example.com/")
    with desktop.holding("Shift"):
        wait_until(lambda: pointer(shell) == HAND)
        desktop.button(True)
        desktop.move(-3 * shell.cell_width, 0, 3)
        desktop.button(False)
        desktop.move(-12 * shell.cell_width, 0, 1)
        wait_until(lambda: pointer(shell) == TEXT)
    wait_until(lambda: pointer(shell) == ARROW)
    clipboard = QGuiApplication.clipboard()

    def selected() -> str:
        return clipboard.text(QClipboard.Mode.Selection)

    wait_until(lambda: selected() == "mpl", instead=selected)
    pause(0.5)
    assert not (hosts.root / "opened").exists()


def test_a_link_to_an_app_in_the_vm_opens_at_a_port_of_horda_s_own(
    hosts, open_window, desktop, code_server
):
    # As a web app being written says where it is: at the VM's localhost, which the normal browser
    # reaches at a port that Horda forwards to it, as a link from code-server. See D_app_ports.
    vm = hosts.vm("tower", "web", "work/shop")
    server = code_server(vm)
    shown = f"  Local:   http://localhost:{server.port}/app/?x=1#top\n"
    (vm / "home/work/shop/links.txt").write_text(shown)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    # The terminal alone: the page's tab holds the VM's apps no longer.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: len(window.tabs.pages()) == 2)
    desktop.press("Alt+1")
    wait_until(lambda: prompted(window))
    enter(desktop, "cat links.txt")
    wait_until(lambda: "Local:" in terminal(window))
    shift_click(desktop, point_at_text(window, desktop, "localhost"))
    opened = hosts.root / "opened"
    wait_until(opened.exists)
    address = opened.read_text().removeprefix("open ").strip()
    here = urlsplit(address)
    assert (here.hostname, here.path, here.query, here.fragment) == (
        "127.0.0.1",
        "/app/",
        "x=1",
        "top",
    )
    assert here.port is not None and FIRST_APP_PORT <= here.port < FIRST_APP_PORT + APP_PORTS
    assert fetch(address) == b"the app"
    # It ends with the VM's last tab.
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: can_listen(here.port))


def test_says_why_a_link_to_an_app_in_the_vm_does_not_open(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/links.txt").write_text("at http://127.0.0.1:5173/\n")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "cat links.txt")
    wait_until(lambda: "\nat http" in terminal(window))
    # The terminal's own connection stays; the app's is a new one.
    (vm / "refuses-login").touch()
    shift_click(desktop, point_at_text(window, desktop, "127.0.0.1"))
    said = "The app at port 5173 of web on tower didn't open: web doesn't let this host in"
    wait_until(lambda: said in labels(window))
    assert not (hosts.root / "opened").exists()


PR = "https://example.com/pull/11"
PLAIN = "https://example.com/plain"
SET_LINKS = (
    f"see \x1b]8;id=1;{PR}\x1b\\PR #11\x1b]8;;\x1b\\ now\n"
    "and \x1b]8;;https://github.com@evil.example/\x1b\\the docs\x1b]8;;\x1b\\ below\n"
    f"or \x1b]8;;{PLAIN}\x1b\\{PLAIN}\x1b]8;;\x1b\\ there\n"
    f"not \x1b]8;;{PR}\x1b\\https://example.com/other\x1b]8;;\x1b\\ this\n"
    "nor \x1b]8;;file:///srv/notes\x1b\\file:///srv/notes\x1b]8;;\x1b\\ that\n"
)
"""Links that a program sets, OSC 8: behind a text of their own, as Claude Code sets them; one
whose address names a user before its host; one whose text is its address; one whose text is
another address; and a file's, whose text is its address."""


def popup(window: Window) -> LinkPopup:
    shown = shown_terminal(window)
    assert shown is not None
    found = shown.findChild(LinkPopup)
    assert found is not None
    return found


def pause(seconds: float) -> None:
    later = time.monotonic() + seconds
    wait_until(lambda: time.monotonic() > later)


def double_click(
    desktop: Desktop, clicked: Callable[[], object], again: Callable[[], object]
) -> None:
    """A double click where the pointer is, the second click once the first did what `clicked`
    says, and waits for what the second does, `again`. Clicks sent one right after the other may
    get the same millisecond from the compositor, and Qt then takes them for two single ones
    (R_headless_keys). On a busy computer the second may also come more than the 400 ms of a double
    click later: so Qt waits 2 s for it here, and a click at the same place less than 2 s before
    would make the first one here a second."""
    hints = QGuiApplication.styleHints()
    interval = hints.mouseDoubleClickInterval()
    hints.setMouseDoubleClickInterval(2000)
    try:
        desktop.button(True)
        desktop.button(False)
        wait_until(clicked)
        pause(0.05)
        desktop.button(True)
        desktop.button(False)
        wait_until(again)
        pause(0.5)  # for what letting go of the second does
    finally:
        hints.setMouseDoubleClickInterval(interval)


def asks_before_a_link_opens(
    window: Window, desktop: Desktop, opened: Path, click_link: Callable[[bool], None]
) -> None:
    """What a click on a link that a program set does, in the terminal shown, which has a shell in
    shop: `click_link(shift)` clicks where the pointer is. See D_terminal_links."""
    enter(desktop, "cat set-links.txt")
    wait_until(lambda: "\nsee PR #11 now" in terminal(window))
    # The popup spells the address out, and its button opens it, but not at once: the second
    # click of a double click on the link would open what nobody read.
    point_at_text(window, desktop, "PR #11")
    click_link(False)
    asking = popup(window)
    wait_until(asking.isVisible)
    assert asking.address == PR
    assert "example.com" in labels(window)
    assert not opened.exists()
    pause(QGuiApplication.styleHints().mouseDoubleClickInterval() / 1000)
    click(window, desktop, asking.findChild(QPushButton))
    wait_until(opened.exists)
    assert opened.read_text() == f"open {PR}\n"
    assert not asking.isVisible()
    # With Shift as well, as its text isn't its address. Escape closes it.
    point_at_text(window, desktop, "PR #11")
    click_link(True)
    wait_until(asking.isVisible)
    desktop.press("Escape")
    wait_until(lambda: not asking.isVisible())
    # Something funny: it says what, and has nothing to open. A click elsewhere closes it.
    point_at_text(window, desktop, "the docs")
    click_link(False)
    wait_until(lambda: "names a user before its host" in labels(window))
    assert asking.address is None
    assert not any(w.isVisible() for w in asking.findChildren(QPushButton))
    point_at_text(window, desktop, "below")
    click_link(False)
    wait_until(lambda: not asking.isVisible())
    # A double click selects a word: the second click closes what the first asked, and asks nothing.
    point_at_text(window, desktop, "PR #11")
    double_click(desktop, asking.isVisible, lambda: not asking.isVisible())
    assert not asking.isVisible()
    # A link whose text is another address asks, and so does a file's without Shift.
    for text, address in (("example.com/other", PR), ("/srv/notes", "file:///srv/notes")):
        point_at_text(window, desktop, text)
        click_link(False)
        wait_until(asking.isVisible)
        assert asking.address == address
        desktop.press("Escape")
        wait_until(lambda: not asking.isVisible())
    # One whose text is its very address opens at once, with Shift or without; a double click on it
    # opens it once.
    said = f"open {PR}\n"
    assert opened.read_text() == said
    point_at_text(window, desktop, "example.com/plain")
    said += f"open {PLAIN}\n"
    double_click(desktop, lambda: opened.read_text() == said, lambda: True)
    assert opened.read_text() == said
    for shift in (False, True):
        pause(QGuiApplication.styleHints().mouseDoubleClickInterval() / 1000)
        click_link(shift)
        said += f"open {PLAIN}\n"
        wait_until(lambda said=said: opened.read_text() == said)
        assert not asking.isVisible()


def test_a_link_that_a_program_set_spells_its_address_out_before_it_opens(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    (vm / "home/work/shop/set-links.txt").write_text(SET_LINKS)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))

    def click_link(shift: bool) -> None:
        shell = shown_terminal(window)
        assert shell is not None
        if shift:
            shift_click(desktop, shell)
            return
        desktop.button(True)
        desktop.button(False)

    asks_before_a_link_opens(window, desktop, hosts.root / "opened", click_link)
    # tmux passed the links on, underlined under the pointer with no key held.
    shell = point_at_text(window, desktop, "PR #11")
    wait_until(lambda: pointer(shell) == HAND)


def test_keys_that_move_the_focus_elsewhere_stay_in_the_terminal(
    hosts, open_window, desktop, code_server
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shell = drawing(shown(window))
    assert focus() is shell
    # And Ctrl+C for whatever bash made of them.
    press_slowly(desktop, "Tab", "Shift+Tab", "Ctrl+Tab", "Ctrl+Shift+Tab", "Ctrl+c")
    wait_until(lambda: "^C" in terminal(window) and prompted(window))
    enter(desktop, "echo still here")
    wait_until(lambda: "\nstill here\n" in terminal(window))
    assert focus() is shell


def test_a_terminal_zooms_with_the_pages(hosts, open_window, desktop, code_server):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Ctrl+=")
    # A new terminal starts at the zoom.
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shell = shown_terminal(window)
    assert shell is not None
    assert shell.scale == 1.1
    height = shell.cell_height
    desktop.press("Ctrl+=")
    wait_until(lambda: shell.scale == 1.2 and shell.cell_height > height)
    # A key in another tab zooms it too.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window))
    desktop.press("Ctrl+0")
    wait_until(lambda: shell.scale == 1)


def test_every_terminal_has_the_colours_that_the_user_picks(
    hosts, open_window, desktop, code_server, state_path
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shell = shown_terminal(window)
    assert shell is not None
    assert background(shell) == "#eff1f5"  # Catppuccin Latte, until the user picks another theme
    desktop.press("Alt+Home")
    open_preferences(window, desktop)
    # The list opens at the theme of the terminals, and the arrows pick the next one at once.
    wait_until(lambda: focused_theme() == "Catppuccin Latte" and in_sight())
    desktop.press("Down")
    wait_until(lambda: focused_theme() == "Catppuccin Macchiato")
    wait_until(lambda: background(shell) == background(preview(window)) == "#24273a")
    # Typing picks the first match, the last theme there is.
    desktop.type("zen")
    wait_until(lambda: focused_theme() == "Zenburn" and in_sight())
    wait_until(lambda: background(shell) == background(preview(window)) == "#3a3a3a")
    desktop.press("Enter")
    preferences_closed(window)
    assert state.read(state_path).theme == "zenburn"
    # A new terminal has the colours, and so has every terminal once Horda starts again.
    desktop.press("Alt+2")
    wait_until(lambda: focus() is drawing(shell))
    new_terminal(window, desktop)
    wait_until(lambda: len(tab_order(window)) == 4 and prompted(window))
    assert background(shown(window)) == "#3a3a3a"
    close(window)
    window = open_window()
    wait_until(lambda: len(tab_order(window)) == 4, 10)
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    assert background(shown(window)) == "#3a3a3a"


def test_a_theme_that_is_gone_is_the_default_and_one_that_can_not_be_kept_says_so(
    open_window, desktop, state_path
):
    state.update(state_path, lambda saved: replace(saved, theme="gone"))
    # Where the file is written before it replaces the old one.
    state_path.with_suffix(".new").mkdir(parents=True)
    window = open_window()
    open_preferences(window, desktop)
    wait_until(lambda: focused_theme() == "Catppuccin Latte")
    desktop.press("Down")
    wait_until(lambda: "These colours are gone once Horda ends: [Errno 21]" in labels(window))
    # Escape, as the focus is in the list, closes the preferences.
    desktop.press("Escape")
    preferences_closed(window)


MONOSPACE = ("Adwaita Mono", "DejaVu Sans Mono", "Ubuntu Sans Mono")
"""Monospace families of which CI's Fedora has the first two, and its Ubuntu the last two."""


def test_every_terminal_has_the_font_that_the_user_picks(
    hosts, open_window, desktop, code_server, state_path
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shell = shown(window)
    assert shell.font_description == FALLBACK_FONT  # until the user picks another
    desktop.press("Alt+Home")
    open_preferences(window, desktop)
    assert preview(window).font_description == FALLBACK_FONT
    # Only monospace fonts, and typing picks the first that starts so, at once.
    families = next(w for w in widgets(window) if isinstance(w, QFontComboBox))
    listed = [families.itemText(i) for i in range(families.count())]
    assert "DejaVu Sans Mono" in listed and "Noto Sans" not in listed
    # A family other than the fallback's, which the picker shows: ci.yml installs two of these.
    # Its first word only: a space opens the list.
    shows = families.currentText()
    word = next(
        n.split()[0] for n in MONOSPACE if n in listed and not shows.startswith(n.split()[0])
    )
    size = int(FALLBACK_FONT.rsplit(" ", 1)[1])
    families.setFocus()
    wait_until(lambda: focus() is families)
    desktop.type(word.lower())
    wait_until(lambda: shell.font_description != FALLBACK_FONT)
    picked = families.currentText()
    assert picked.startswith(word) and shell.font_description == f"{picked} {size}"
    assert preview(window).font_description == f"{picked} {size}"
    assert state.read(state_path).font == f"{picked} {size}"
    # The size is next to it, in points.
    desktop.press("Tab")
    desktop.press("Up")
    wait_until(lambda: shell.font_description == f"{picked} {size + 1}")
    assert preview(window).font_description == f"{picked} {size + 1}"
    assert state.read(state_path).font == f"{picked} {size + 1}"
    desktop.press("Escape")
    preferences_closed(window)
    # A new terminal has the font, and so has every terminal once Horda starts again.
    desktop.press("Alt+1")
    new_terminal(window, desktop)
    wait_until(lambda: len(tab_order(window)) == 4 and prompted(window))
    assert shown(window).font_description == f"{picked} {size + 1}"
    close(window)
    window = open_window()
    wait_until(lambda: len(tab_order(window)) == 4, 10)
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    assert shown(window).font_description == f"{picked} {size + 1}"


def open_preferences(window: Window, desktop: Desktop) -> None:
    """From Projects, with the keys: the button is at the bottom of the window, which may be below
    the compositor's screen, out of the pointer's reach. See R_headless_keys."""
    wait_until(lambda: tab_order(window)[0] == "[Projects]")
    button(window, "Preferences").setFocus()
    desktop.press(" ")
    wait_until(lambda: focused_theme() != "")


def focused_theme() -> str:
    """The theme chosen in the preferences' list of colours, while the list has the focus."""
    listed = focus()
    if not isinstance(listed, QListWidget) or listed.currentItem() is None:
        return ""
    return listed.currentItem().text()


def in_sight() -> bool:
    """Whether the theme chosen in the list that has the focus shows whole."""
    listed = focus()
    assert isinstance(listed, QListWidget)
    return listed.viewport().rect().contains(listed.visualItemRect(listed.currentItem()))


def preview(window: Window) -> QTermView:
    """The terminal in the preferences, which shows how the others look."""
    dialog = preferences_dialog(window)
    assert dialog is not None
    return next(w for w in widgets(dialog) if isinstance(w, QTermView))


def shown(window: Window) -> QTermView:
    shell = shown_terminal(window)
    assert shell is not None
    return shell


def background(view: QWidget) -> str:
    """`#rrggbb` in the bottom right corner of a terminal, where a shell's screen is empty."""
    image = view.grab().toImage()
    return image.pixelColor(image.width() - 1, image.height() - 1).name()


def ring(hosts: Hosts, vm: Path) -> None:
    """Rings the bell in the VM's only session, as Claude Code does when it waits for the user;
    and then prints 42, which comes after the bell. Not sooner after another than qtermwidget
    tells of a second one (R_qtermwidget)."""
    pause(0.6)
    (session,) = hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").split()
    hosts.tmux_in(vm, "send-keys", "-t", f"={session}:", "-l", "printf '\\a'; echo $((6 * 7))")
    hosts.tmux_in(vm, "send-keys", "-t", f"={session}:", "Enter")


def ring_unheard(hosts: Hosts, vm: Path) -> None:
    """Rings the bell in the VM's only session once nothing is attached to it, as after Horda
    closed, and waits until tmux has it."""
    wait_until(lambda: hosts.tmux_in(vm, "list-clients") == "")
    ring(hosts, vm)
    wait_until(lambda: "\n42" in hosts.tmux_in(vm, "capture-pane", "-p"))


def report(hosts: Hosts, vm: Path, body: str, count: int) -> None:
    """Says in the VM's only session what its program does, OSC 7501 with `body`, as Claude Code
    does: wrapped for tmux to pass it on as it is, as tmux 3.9 passes it on by itself, and older
    ones not at all (R_program_status). Then prints `reported:` and `count`, which come after it.
    `all`, as with `on` tmux drops it while it has yet to redraw the terminal."""
    hosts.tmux_in(vm, "set", "-g", "allow-passthrough", "all")
    (session,) = hosts.tmux_in(vm, "list-sessions", "-F", "#{session_name}").split()
    wrapped = "printf '\\033Ptmux;\\033\\033]7501;%s\\033\\033\\\\\\033\\\\' "
    command = f"{wrapped}'{body}'; echo reported:$(({count}))"
    hosts.tmux_in(vm, "send-keys", "-t", f"={session}:", "-l", command)
    hosts.tmux_in(vm, "send-keys", "-t", f"={session}:", "Enter")


def test_the_tab_shows_whether_its_program_works_or_waits_and_that_it_is_done_until_seen(
    hosts, open_window, desktop, code_server
):
    """What the program says it does, with OSC 7501, as Claude Code does. See D_program_status."""
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    shown = tab(window, ">_ shop")
    assert shown.status == ""
    report(hosts, vm, "state=working:app=claude-code", 1)
    wait_until(lambda: shown.status == "working")
    assert tip(shown).splitlines() == ["web on tower", "~/work/shop", "Working"]
    assert shown.turns and shown.under == ""
    # What it is at, under the title, which stays; the tab is as wide as before, and tall enough for
    # both from now on.
    width, height, title = shown.width(), shown.height(), shown.text
    doing = "Running <b>all</b> the tests of the shop, and then those of the cart once more"
    step = base64.b64encode(doing.encode()).decode()
    report(hosts, vm, f"state=working:app=claude-code:msg={step}", 10)
    wait_until(lambda: shown.under.startswith("Running <b>"))
    assert shown.under.endswith("…") and shown.text == title
    assert tip(shown).splitlines()[-1] == f"Working: {doing}"
    wait_until(lambda: shown.width() == width and shown.height() > height)
    height = shown.height()
    # Why it waits, and the program's own words, as text.
    asked = base64.b64encode(b"approve Bash: <b>ls</b>").decode()
    report(hosts, vm, f"state=blocked:kind=permission:app=claude-code:msg={asked}", 2)
    wait_until(lambda: shown.status == "blocked")
    said = "Waiting for your permission: approve Bash: <b>ls</b>"
    assert tip(shown).splitlines() == ["web on tower", "~/work/shop", said]
    assert not shown.turns and shown.under.startswith("approve Bash")
    # Done where the user looks: seen already.
    report(hosts, vm, "state=done:app=claude-code", 3)
    wait_until(lambda: shown.status == "")
    assert tip(shown) == "web on tower\n~/work/shop"
    assert shown.under == "" and shown.height() == height
    # Done in another tab: until that one is shown.
    report(hosts, vm, "state=working:app=claude-code", 4)
    wait_until(lambda: shown.status == "working")
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    report(hosts, vm, "state=done:app=claude-code", 5)
    wait_until(lambda: shown.status == "done")
    assert tip(shown).splitlines()[-1] == "Done"
    desktop.press("Alt+2")
    wait_until(lambda: tab_order(window)[2] == "[>_ shop]")
    wait_until(lambda: shown.status == "")
    # Idle is no news, and nothing is left once it clears.
    report(hosts, vm, "state=working:app=claude-code", 6)
    wait_until(lambda: shown.status == "working")
    report(hosts, vm, "state=idle:app=claude-code", 7)
    wait_until(lambda: shown.status == "")
    report(hosts, vm, "state=blocked:app=claude-code", 8)
    wait_until(lambda: shown.status == "blocked")
    report(hosts, vm, "state=clear", 9)
    wait_until(lambda: shown.status == "")
    wait_until(lambda: "\nreported:9" in terminal(window))


def test_an_old_tmux_says_once_a_run_that_the_tabs_cant_show_whether_an_agent_works(
    hosts, open_window, desktop, code_server
):
    """In a toast, for the first terminal whose tmux is older than 3.9. See D_program_status."""
    if tmux_passes_status():
        pytest.skip("this tmux passes on what a program says it does")
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    said = (
        "tmux in web on tower is older than 3.9, so the tabs can't show whether an agent works or"
        " waits: upgrade tmux to get live updates"
    )
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    wait_until(lambda: said in toasts(window))
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    new_terminal(window, desktop)
    # Attached, so tmux asked what the terminal is, as it does before it draws.
    wait_until(lambda: len(tab_order(window)) == 4 and prompted(window))
    assert toasts(window).count(said) == 1


def test_a_bell_marks_the_tab_until_it_is_seen_whatever_tmux_is_told(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    # The user's own, which would keep the bell from the terminal.
    (vm / "home/.tmux.conf").write_text(
        "set -g bell-action none\nset -g visual-bell on\nsetw -g monitor-bell off\n"
    )
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    # Where the user types, it is seen already.
    ring(hosts, vm)
    wait_until(lambda: "\n42" in terminal(window))
    assert ringing(window) == []
    # In another tab, until that one is shown.
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    ring(hosts, vm)
    wait_until(lambda: ringing(window) == [">_ shop"])
    desktop.press("Alt+2")
    wait_until(lambda: tab_order(window)[2] == "[>_ shop]")
    wait_until(lambda: ringing(window) == [])
    # In the tab that is shown while another window has the focus, until Horda's has it again.
    other = QWidget()
    other.show()
    wait_until(lambda: QGuiApplication.focusWindow() is other.windowHandle())
    ring(hosts, vm)
    wait_until(lambda: ringing(window) == [">_ shop"])
    other.close()
    wait_until(lambda: has_keys(window))
    wait_until(lambda: ringing(window) == [])


def test_a_bell_rung_while_horda_was_closed_marks_the_tab_once_it_starts(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    # The user's own: Horda had it on for the session since it first attached.
    (vm / "home/.tmux.conf").write_text("setw -g monitor-bell off\n")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    close(window)
    ring_unheard(hosts, vm)
    window = open_window()
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop", ">_ shop"], 10)
    wait_until(lambda: ringing(window) == [">_ shop"])
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window) and ringing(window) == [])
    # Told once: the next start has nothing to tell.
    close(window)
    wait_until(lambda: hosts.tmux_in(vm, "list-clients") == "")
    window = open_window()
    wait_until(lambda: len(tab_order(window)) == 3, 10)
    wait_until(lambda: hosts.tmux_in(vm, "list-clients") != "")
    ended = hosts.tmux_in(vm, "display-message", "-p", "#{window_bell_flag}")
    assert (ended, ringing(window)) == ("0\n", [])
