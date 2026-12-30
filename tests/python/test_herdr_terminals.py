"""Terminals that the real herdr-core keeps, in the whole window: what a terminal does with tmux it
does here too, but for what D_herdr_core says is lost. And the switch in the preferences."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtWidgets import QComboBox

from horda import state
from horda.shell import MARK
from horda.ui import preferences
from horda.ui.window import Window
from tests.python import test_worktree_tabs as worktree_tabs
from tests.python.test_terminal_tab import BLOCK as RECTANGLE_BLOCK
from tests.python.test_terminal_tab import (
    TEXT,
    close_shown,
    copied_rectangle,
    drag_rectangle,
    enter,
    open_shop,
    pause,
    runs,
    shift_click,
)
from tests.support.desktop import Desktop, wait_until
from tests.support.herdr import needs_herdr
from tests.support.hosts import Hosts
from tests.support.window import (
    button,
    close,
    focus,
    from_menu,
    has_keys,
    labels,
    new_terminal,
    page,
    point_at_text,
    pointer,
    preferences_closed,
    preferences_dialog,
    prompted,
    ringing,
    shown_terminal,
    tab,
    tab_order,
    terminal,
    tip,
    toasts,
    widgets,
)


@pytest.fixture
def on_herdr(state_path: Path) -> None:
    """The preferences' choice, made before Horda starts."""
    state.update(state_path, lambda saved: replace(saved, terminals_in="herdr-core"))


def records(hosts: Hosts, vm: Path, *more: str) -> list[dict[str, object]]:
    """The terminals that the VM's herdr-core has."""
    listed = json.loads(hosts.herdr_in(vm, "ls", "--json", *more))["terminals"]
    return [json.loads(hosts.herdr_in(vm, "get", each["address"], "--json")) for each in listed]


def in_front(hosts: Hosts, vm: Path) -> str:
    """The program in front in the VM's only terminal; empty while herdr-core, which looks twice a
    second, hasn't seen it yet."""
    [record] = records(hosts, vm)
    front = record.get("foreground")
    return str(front["name"]) if isinstance(front, dict) else ""


@pytest.fixture
def shell(hosts, open_window, desktop, code_server, on_herdr) -> tuple[Path, Window]:
    """A terminal in the folder `work/shop` of the VM web, prompting."""
    vm = hosts.vm("tower", "web", "work/shop/src", "work/api", lazygit=True)
    (vm / "home/work/shop/block.txt").write_text(RECTANGLE_BLOCK)
    (vm / "home/work/shop/shop.py").touch()
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    return vm, window


@needs_herdr
def test_a_terminal_starts_in_its_folder_and_ends_with_its_shell(hosts, desktop, shell):
    vm, window = shell
    assert tab_order(window) == ["Projects", "shop", "[>_ shop]"]
    enter(desktop, f"cd src; pwd; echo ${MARK} | wc -c")
    wait_until(lambda: f"\n{vm / 'home/work/shop/src'}\n17\n" in terminal(window))
    # Another starts where its shell is now, and tmux has none.
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop/src'}\n" in terminal(window))
    assert len(records(hosts, vm)) == 2
    assert hosts.tmux_in(vm, "list-sessions") == ""
    enter(desktop, "exit")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]"])
    assert not [said for said in toasts(window) if "tmux" in said]


@needs_herdr
def test_closing_the_tab_asks_first_if_something_runs_and_ends_the_shell(hosts, desktop, shell):
    vm, window = shell
    pid = (vm / "shell").read_text().strip()
    enter(desktop, "sleep 600")
    wait_until(lambda: in_front(hosts, vm) == "sleep")
    close_shown(window)
    wait_until(lambda: "Still running: sleep" in labels(window))
    button(window, "End the session").click()
    wait_until(lambda: page(window) == "/home/work/shop:")
    wait_until(lambda: not runs(pid))
    assert records(hosts, vm) == []


@needs_herdr
def test_scrolls_back_and_finds_paths_and_copies_a_rectangle_there(hosts, desktop, shell):
    _, window = shell
    enter(desktop, "cat block.txt; echo see sh''op.py:42 there; seq 1 200")
    wait_until(lambda: "\n200\n" in terminal(window))
    desktop.point()
    desktop.scroll(-100)
    wait_until(lambda: "\n200\n" not in terminal(window))
    enter(desktop, "")
    wait_until(lambda: "\n200\n" in terminal(window))
    # To the command itself, so that all of BLOCK shows, however many lines the terminal has.
    while "cat block.txt" not in terminal(window):
        before = terminal(window)
        desktop.press("Shift+PageUp")
        wait_until(lambda before=before: terminal(window) != before)
    drag_rectangle(window, desktop)
    copied_rectangle(desktop)
    shown = point_at_text(window, desktop, "shop.py:42")
    # Nothing takes the mouse. The rectangle, still selected, is no hindrance to the path.
    assert pointer(shown) == TEXT
    shift_click(desktop, shown)
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]", ">_ shop"])


@needs_herdr
def test_a_lost_connection_comes_back_as_it_was_and_the_history_does_not_double(
    hosts, desktop, shell
):
    vm, window = shell
    enter(desktop, "seq 1 200; x=kept")
    wait_until(lambda: "\n200\n" in terminal(window))
    native = shown_terminal(window)._native
    history = native._call("history_lines")
    for time_ in (2, 3):
        desktop.wake()
        wait_until(lambda time_=time_: len((vm / "terminals").read_text().split()) == time_)
        wait_until(lambda: "\n200\n" in terminal(window) and prompted(window))
    shown = native.text().split("\n")
    assert [line for line in shown if line.isdigit()] == [str(i) for i in range(1, 201)]
    assert "▒" not in native.text()
    # The blank line that a paint leaves above the history and below it, no screens of them.
    assert abs(native._call("history_lines") - history) <= 3
    enter(desktop, "echo $x")
    wait_until(lambda: "\nkept\n" in terminal(window))


@needs_herdr
def test_a_core_that_is_updated_is_a_lost_connection(hosts, desktop, shell):
    vm, window = shell
    pid = (vm / "shell").read_text()
    hosts.herdr_in(vm, "server", "restart")
    wait_until(lambda: len((vm / "terminals").read_text().split()) == 2)
    wait_until(lambda: prompted(window))
    enter(desktop, "echo go''es on")
    wait_until(lambda: "\ngoes on\n" in terminal(window))
    assert (vm / "shell").read_text() == pid
    assert "Detached" not in labels(window)


@needs_herdr
def test_says_when_the_terminal_is_gone(hosts, desktop, shell):
    vm, window = shell
    (vm / "slow").touch()
    hosts.herdr_in(vm, "server", "stop")
    wait_until(lambda: "The session in web on tower is gone" in labels(window), 30)
    close_shown(window)
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])


@needs_herdr
def test_every_terminal_has_a_tab_once_horda_starts_again(hosts, open_window, desktop, shell):
    vm, window = shell
    enter(desktop, "x=be''fore; echo $x")
    wait_until(lambda: "\nbefore\n" in terminal(window))
    from_menu(window, desktop, "g")
    wait_until(lambda: "lazygit in shop" in terminal(window))
    close(window)
    # And one made by hand; none of tmux's, which is there all the same.
    hosts.herdr_in(vm, "run", "--bg", "--name", "mine", "--cwd", str(vm / "home/work/api"))
    hosts.tmux_in(vm, "new-session", "-d")
    window = open_window()
    order = ["[Projects]", "shop", ">_ shop", "⎇ shop", ">_ api"]
    wait_until(lambda: tab_order(window) == order, instead=lambda: tab_order(window))
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    enter(desktop, "echo $x-again")
    wait_until(lambda: "\nbefore-again\n" in terminal(window))


@needs_herdr
def test_a_terminal_that_a_phone_starts_gets_a_tab_and_one_that_it_ends_loses_its(
    hosts, desktop, shell
):
    vm, window = shell
    [mine] = records(hosts, vm)
    hosts.herdr_in(vm, "run", "--bg", "--name", "phone", "--cwd", str(vm / "home/work/api"))
    desktop.press("Alt+0")
    order = ["[Projects]", "shop", ">_ shop", ">_ api"]
    wait_until(lambda: tab_order(window) == order, instead=lambda: tab_order(window))
    hosts.herdr_in(vm, "kill", str(mine["address"]))
    wait_until(lambda: tab_order(window) == ["[Projects]", "shop", ">_ api"])


@needs_herdr
@pytest.mark.parametrize("lingers", ["yes", "no"])
def test_says_once_that_terminals_end_with_horda_where_lingering_is_off(
    hosts, open_window, desktop, code_server, on_herdr, lingers
):
    vm = hosts.vm("tower", "web", "work/shop")
    code_server(vm)
    loginctl = vm / "home/.local/bin/loginctl"
    loginctl.parent.mkdir(parents=True, exist_ok=True)
    loginctl.write_text(f"#!/bin/sh\necho {lingers}\n")
    loginctl.chmod(0o755)
    window = open_window()
    open_shop(window, desktop)
    for _ in range(2):
        new_terminal(window, desktop)
        wait_until(lambda: prompted(window))
    said = [each for each in toasts(window) if "enable-linger" in each]
    assert len(said) == (1 if lingers == "no" else 0)
    assert all(each.startswith("The terminals in web on tower end soon after") for each in said)


AGENT = r"""printf '\033]2;Fix cart\007\033]7501;state=working:app=claude-code\033\\'
read go; printf '\033]7501;state=blocked:kind=question:app=claude-code\033\\'
read go; printf '\a'
read go; printf '\033]7501;state=clear\033\\'
"""
"""Says what it does as Claude Code does, a step on at each line that it gets: herdr-core forgets a
status once the program that said it is gone (R_herdr_core)."""


def go_on(hosts: Hosts, vm: Path) -> None:
    """Sends a line to the VM's only terminal, which another tab hides."""
    [record] = records(hosts, vm)
    hosts.herdr_in(vm, "send", "--force", str(record["address"]), "go")


@needs_herdr
def test_the_tab_has_the_title_the_status_and_the_bell(hosts, desktop, shell):
    vm, window = shell
    (vm / "home/agent.sh").write_text(AGENT)
    shown = tab(window, ">_ shop")
    enter(desktop, "sh ~/agent.sh")
    wait_until(lambda: shown.text == "Fix cart" and shown.status == "working")
    desktop.press("Alt+1")
    wait_until(lambda: tab_order(window)[1] == "[shop]")
    go_on(hosts, vm)
    wait_until(lambda: shown.status == "blocked")
    # herdr-core has kept both for a terminal that comes back.
    desktop.wake()
    wait_until(lambda: len((vm / "terminals").read_text().split()) == 2)
    wait_until(lambda: shown.status == "blocked" and shown.text == "Fix cart")
    assert "Waiting for your answer" in tip(shown).splitlines()
    pause(0.6)
    go_on(hosts, vm)
    wait_until(lambda: ringing(window) != [])
    go_on(hosts, vm)
    wait_until(lambda: shown.status == "")
    assert toasts(window) == []


@needs_herdr
def test_lazygit_takes_the_place_of_the_shell_and_a_failed_one_stays_in_sight(
    hosts, desktop, shell
):
    vm, window = shell
    from_menu(window, desktop, "g")
    wait_until(lambda: "lazygit in shop" in terminal(window))
    pid = (vm / "lazygit").read_text().split()[2]
    assert int(pid) in [record["pid"] for record in records(hosts, vm)]
    desktop.press("q")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]"])
    (vm / "broken").touch()
    from_menu(window, desktop, "g")
    wait_until(lambda: "lazygit in web on tower failed, see above." in labels(window))
    assert "shop is not a git repository" in terminal(window)
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]"])


@needs_herdr
def test_a_worktree_goes_with_its_terminals_after_saying_what_runs_there(
    hosts, open_window, desktop, code_server, on_herdr
):
    vm = hosts.vm("tower", "web")
    shop = hosts.repository(vm, "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    worktree_tabs.make_fix(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    enter(desktop, "sleep 600")
    wait_until(lambda: in_front(hosts, vm) == "sleep")
    worktree_tabs.ask(window, desktop, "d")
    wait_until(lambda: "Still running: sleep" in labels(window))
    button(window, "Delete").click()
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    wait_until(lambda: not (shop / ".claude/worktrees/fix").exists())
    assert records(hosts, vm) == []


def test_says_when_the_vm_has_no_herdr_core(hosts, open_window, desktop, code_server, on_herdr):
    code_server(hosts.vm("tower", "web", "work/shop"))
    (hosts.bin / "herdr-core").unlink(missing_ok=True)
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    missing = "web on tower has no herdr-core, which Horda's terminals need."
    wait_until(lambda: missing in labels(window))


def keeper(window: Window, desktop: Desktop) -> QComboBox:
    """Opens the preferences with their key, and gives what they pick the keeper in."""
    from_menu(window, desktop, ",")
    wait_until(lambda: preferences_dialog(window) is not None)
    dialog = preferences_dialog(window)
    assert dialog is not None
    wait_until(lambda: dialog.isActiveWindow() and dialog.isAncestorOf(focus() or window))
    desktop.press("Ctrl+Tab")
    wait_until(lambda: preferences.KEEPER in labels(window))
    combos = (each for each in widgets(dialog) if isinstance(each, QComboBox))
    return next(each for each in combos if each.findText("herdr-core") >= 0)


def test_tmux_keeps_the_terminals_until_the_user_picks_another_and_only_while_none_is_open(
    hosts, open_window, desktop, code_server, state_path
):
    code_server(hosts.vm("tower", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    new_terminal(window, desktop)
    wait_until(lambda: prompted(window))
    chosen = keeper(window, desktop)
    assert chosen.currentText() == "tmux"
    assert not chosen.isEnabled()
    assert preferences.KEEPER_TAKEN in labels(window)
    desktop.press("Escape")
    preferences_closed(window)
    wait_until(lambda: has_keys(window))
    enter(desktop, "exit")
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])
    chosen = keeper(window, desktop)
    assert chosen.isEnabled()
    assert preferences.KEEPER_TAKEN not in labels(window)
    chosen.setFocus()
    wait_until(lambda: focus() is chosen)
    desktop.press("Down")
    wait_until(lambda: state.read(state_path).terminals_in == "herdr-core")


@needs_herdr
def test_a_switch_lists_what_the_other_kept_and_leaves_the_first_ones_running(
    hosts, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop", "work/api")
    hosts.tmux_in(vm, "new-session", "-d", "-c", str(vm / "home/work/shop"))
    api = str(vm / "home/work/api")
    hosts.herdr_in(vm, "run", "--bg", "--cwd", api, "--", "sleep", "600")
    window = open_window()
    wait_until(lambda: tab_order(window) == ["[Projects]", ">_ shop"])
    # Its tab goes, though its session doesn't: as after what the user left behind.
    window.tabs.drop_page(window.tabs.pages()[1])
    for picked, there in (("Down", ">_ api"), ("Up", ">_ shop")):
        chosen = keeper(window, desktop)
        chosen.setFocus()
        wait_until(lambda chosen=chosen: focus() is chosen)
        desktop.press(picked)
        wait_until(lambda there=there: tab_order(window) == ["[Projects]", there])
        # It came while the preferences were open: they are locked now.
        assert not chosen.isEnabled()
        desktop.press("Escape")
        preferences_closed(window)
        window.tabs.drop_page(window.tabs.pages()[1])
    assert len(records(hosts, vm)) == 1
