"""Terminal tabs, in the whole window: Alt+T, and the shell in the VM that it opens."""

import os
import signal
import time
from pathlib import Path

from horda import state
from horda.colours import PALETTE
from horda.ui.window import Window
from tests.boxes import Boxes
from tests.desktop import Desktop, wait_until
from tests.window import (
    button,
    drag_tab,
    labels,
    open_folder,
    page,
    pick_colour,
    prompted,
    rows,
    searched,
    tab_order,
    tabs,
    terminal,
    widgets,
)

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Vte  # isort: skip - after horda.ui, which picks the versions


def open_shop(window: Window, desktop: Desktop) -> None:
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:")


def enter(desktop: Desktop, command: str) -> None:
    desktop.type(command)
    desktop.press("Enter")


def test_opens_a_shell_in_the_folder_right_after_the_tab(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+Home")
    open_folder(window, desktop, "api")
    wait_until(lambda: page(window) == "/home/work/api:")
    desktop.press("Alt+1")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ shop]", "api"])
    # In the folder, and the terminal has the keyboard.
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop'}\n" in terminal(window))
    # Another one from there goes after it, and the shell's end closes it.
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window)[3] == "[>_ shop]" and prompted(window))
    enter(desktop, "exit")
    wait_until(lambda: len(tab_order(window)) == 4)
    assert [title.strip("[]") for title in tab_order(window)] == [
        "Projects",
        "shop",
        ">_ shop",
        "api",
    ]


def test_the_shells_end_closes_its_tab_whatever_tmux_is_told(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    # The user's own: a session's end moves its terminal to another session.
    (vm / "home/.tmux.conf").write_text("set -g detach-on-destroy off\n")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    desktop.press("Alt+t")
    wait_until(lambda: len(tab_order(window)) == 4 and prompted(window))
    enter(desktop, "exit")
    wait_until(lambda: len(tab_order(window)) == 3)
    # The other terminal still shows its own session, and nothing else does.
    sessions = boxes.tmux_in(vm, "list-sessions", "-F", "#{session_name}").split()
    assert len(sessions) == 1
    assert boxes.tmux_in(vm, "list-clients", "-F", "#{session_name}").split() == sessions


def test_a_terminal_from_a_terminal_starts_where_its_shell_is(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop/src")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "cd src")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window)[1:] == ["shop", ">_ shop", "[>_ shop]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop/src'}\n" in terminal(window))
    # Its title names the folder where the first one started, and so does its tooltip.
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    assert view.get_selected_page().get_tooltip() == "web · ~/work/shop"


def test_what_is_typed_before_ssh_runs_reaches_the_shell(boxes, open_window, desktop, code_server):
    """Right after Alt+T, while ssh connects, which it takes a second for here: a terminal without
    a pty would drop the keys, see R_vte."""
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "slow").touch()
    desktop.press("Alt+t")
    enter(desktop, "echo ahea''d")
    wait_until(lambda: "\nahead\n" in terminal(window), 10)


def test_what_is_typed_while_it_connects_again_never_runs(boxes, open_window, desktop, code_server):
    """Once connected, it would run long after it was typed, and after what the banner said."""
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "refuses-login").touch()
    desktop.press("Alt+t")
    wait_until(lambda: "Connecting again" in labels(window))
    enter(desktop, "echo lea''ked")
    typed = time.monotonic()
    wait_until(lambda: time.monotonic() > typed + 0.5)  # GTK has the keys
    (vm / "refuses-login").unlink()
    wait_until(lambda: prompted(window), 20)
    enter(desktop, "echo af''ter")
    wait_until(lambda: "\nafter\n" in terminal(window))
    assert "leaked" not in terminal(window)


def test_a_terminal_whose_shell_is_gone_passes_on_its_folder(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "refuses-login").touch()
    desktop.press("Alt+t")
    wait_until(lambda: "Permission denied" in labels(window))
    (vm / "refuses-login").unlink()
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window)[1:] == ["shop", ">_ shop", "[>_ shop]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/shop'}\n" in terminal(window))


def test_a_terminal_starts_in_the_folder_that_the_page_went_to(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("u")
    wait_until(lambda: page(window) == "/home/work:")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["Projects", "shop", "[>_ work]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work'}\n" in terminal(window))


def test_a_folder_name_is_never_a_command(boxes, open_window, desktop, code_server):
    name = 'it\'s $(touch pwned) `touch pwned` \\ "x"'
    vm = boxes.vm("local", "web", f"work/{name}")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "pwned")
    wait_until(lambda: page(window) == f"/home/work/{name}:")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window) == ["Projects", name, f"[>_ {name}]"])
    wait_until(lambda: prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work' / name}\n" in terminal(window))
    assert not list(vm.rglob("pwned"))


def test_a_terminal_has_the_colour_of_its_vm(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: tabs(window) == [("shop", PALETTE[0]), (">_ shop", PALETTE[0])])
    desktop.press("Alt+Home")
    wait_until(lambda: "web" in rows(window))
    pick_colour(window, desktop, "web", "No colour")
    wait_until(lambda: tabs(window) == [("shop", None), (">_ shop", None)])


def test_the_projects_open_no_terminal(boxes, open_window, desktop):
    boxes.vm("local", "web", "work/shop")
    window = open_window()
    wait_until(lambda: "web" in rows(window))
    desktop.press("Alt+t")
    desktop.type("shop")
    wait_until(lambda: "shop" in rows(window))
    assert searched(window) == "shop"
    assert tab_order(window) == ["[Projects]"]


def test_says_when_ssh_fails_and_connects_again(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    (vm / "refuses-login").touch()
    desktop.press("Alt+t")
    wait_until(lambda: "Permission denied" in labels(window))
    # With how to repair the login, and it tries again by itself.
    assert "in a terminal without a password: ssh " in labels(window)
    assert "Connecting again…" in labels(window)
    (vm / "refuses-login").unlink()
    button(window, "Connect again").activate()
    wait_until(lambda: prompted(window))
    wait_until(lambda: "Permission denied" not in labels(window))


def cut(boxes: Boxes, vm: Path) -> None:
    """Ends the terminals' connections to the VM, as a suspend of this computer would."""
    (vm / "cut").touch()
    for client in boxes.tmux_in(vm, "list-clients", "-F", "#{client_name}").split():
        boxes.tmux_in(vm, "detach-client", "-t", client)


def test_a_lost_connection_comes_back_to_the_session_as_it_was(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "echo before")
    wait_until(lambda: "\nbefore\n" in terminal(window))
    shell = (vm / "shell").read_text()
    cut(boxes, vm)
    wait_until(lambda: len((vm / "terminals").read_text().split()) == 2)
    wait_until(lambda: "\nbefore\n" in terminal(window) and prompted(window))
    enter(desktop, "echo after")
    wait_until(lambda: "\nafter\n" in terminal(window))
    assert (vm / "shell").read_text() == shell
    assert "The connection to web ended." not in labels(window)


def test_keeps_trying_until_it_connects(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    (vm / "refuses-login").touch()
    cut(boxes, vm)
    wait_until(lambda: "The connection to web ended. Connecting again…" in labels(window))
    # At once, after a second, after two more, and so on.
    wait_until(lambda: len((vm / "terminals").read_text().split()) == 1)
    wait_until(lambda: "Permission denied" in terminal(window))
    (vm / "refuses-login").unlink()
    wait_until(lambda: prompted(window) and "Connecting again" not in labels(window), 10)


def test_connects_again_on_waking_up(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = (vm / "shell").read_text()
    desktop.wake()
    wait_until(lambda: len((vm / "terminals").read_text().split()) == 2)
    wait_until(lambda: prompted(window))
    enter(desktop, "echo awake")
    wait_until(lambda: "\nawake\n" in terminal(window))
    assert (vm / "shell").read_text() == shell


def test_says_when_detached(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    for client in boxes.tmux_in(vm, "list-clients", "-F", "#{client_name}").split():
        boxes.tmux_in(vm, "detach-client", "-t", client)
    wait_until(lambda: "Detached from the session in web, which goes on." in labels(window))
    button(window, "Connect again").activate()
    wait_until(lambda: prompted(window) and "Detached" not in labels(window))


def test_says_when_the_session_is_gone(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "echo last words")
    wait_until(lambda: "\nlast words\n" in terminal(window))
    # As when the VM restarts: tmux's server, which writes to the terminal, doesn't get to put it
    # right, and its client, stopped, can't either.
    (vm / "slow").touch()
    (vm / "cut").touch()
    clients = [int(pid) for pid in boxes.tmux_in(vm, "list-clients", "-F", "#{client_pid}").split()]
    for client in clients:
        os.kill(client, signal.SIGSTOP)
    os.kill(int(boxes.tmux_in(vm, "display-message", "-p", "#{pid}")), signal.SIGKILL)
    for client in clients:
        os.kill(client, signal.SIGKILL)
    wait_until(lambda: "The session in web is gone" in labels(window), 10)
    assert "last words" in terminal(window)
    # Nothing left to end.
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    view.close_page(view.get_selected_page())
    wait_until(lambda: tab_order(window) == ["Projects", "[shop]"])


def runs(pid: str) -> bool:
    """Whether the process hasn't ended. One that outlived its parent, tmux's server, may stay a
    zombie: in a container whose first process, as in CI's, never waits for its orphans."""
    try:
        stat = Path("/proc", pid, "stat").read_text()
    except FileNotFoundError:
        return False
    return stat.rpartition(")")[2].split()[0] != "Z"


def test_closing_the_tab_ends_the_shell(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = (vm / "shell").read_text().strip()
    assert runs(shell)
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: page(window) == "/home/work/shop:")
    wait_until(lambda: not runs(shell))
    assert boxes.tmux_in(vm, "list-sessions") == ""


def test_closing_the_tab_asks_first_if_something_runs(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = (vm / "shell").read_text().strip()
    enter(desktop, "sleep 600")
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    terminal_page = view.get_selected_page()
    view.close_page(terminal_page)
    wait_until(lambda: "Still running: sleep" in labels(window))
    assert "End the session in web?" in labels(window)
    button(window, "Cancel").activate()
    wait_until(lambda: "Still running" not in labels(window))
    assert tab_order(window) == ["Projects", "shop", "[>_ shop]"]
    assert runs(shell)
    # Ctrl+Alt+W asks as its close button does.
    wait_until(window.is_active)  # takes the keys again after the dialog
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: "Still running: sleep" in labels(window))
    button(window, "End the session").activate()
    wait_until(lambda: page(window) == "/home/work/shop:")
    wait_until(lambda: not runs(shell))


def test_alt_i_shows_the_code_server_of_the_folder_the_terminal_started_in(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop", "work/api"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "cd ../api")
    # Its tab was closed: it comes back right after the terminal.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
    desktop.press("Alt+i")
    wait_until(lambda: page(window) == "/home/work/shop:")
    assert tab_order(window) == ["Projects", ">_ shop", "[shop]"]
    # It has a tab: that one is shown.
    desktop.press("Shift+Alt+PageUp")
    desktop.press("Alt+2")
    wait_until(lambda: prompted(window))
    desktop.press("Alt+i")
    wait_until(lambda: page(window) == "/home/work/shop:")
    assert tab_order(window) == ["Projects", "[shop]", ">_ shop"]


def test_alt_i_knows_that_the_vm_runs_also_after_the_tab_that_started_it(
    boxes, open_window, desktop, code_server, state_path
):
    web = boxes.vm("local", "web", "work/shop", state="off")
    code_server(web)
    state.save_recent(state_path, [((web / "uuid").read_text().strip(), "work/shop")])
    window = open_window()
    wait_until(lambda: rows(window).get("shop") == "~/work/shop · off [web]")
    desktop.press("Tab")
    desktop.press("Enter")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+Alt+w")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ shop]"])
    # Without an address for a moment, the new tab says so, rather than that the VM boots.
    address = (web / "address").read_text()
    (web / "address").write_text("")
    desktop.press("Alt+i")
    wait_until(lambda: "web: it has no network address yet\nTrying again…" in labels(window))
    assert "booting" not in labels(window)
    (web / "address").write_text(address)
    wait_until(lambda: page(window) == "/home/work/shop:", 10)


def test_alt_i_says_why_not_from_a_terminal_outside_the_home(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    boxes.tmux_in(vm, "new-session", "-d", "-s", "elsewhere", "-c", str(vm))
    window = open_window()
    wait_until(lambda: len(tab_order(window)) == 2, 10)
    desktop.press("Alt+1")
    wait_until(lambda: prompted(window))
    desktop.press("Alt+i")
    wait_until(lambda: f"in the home of web only, not {vm}" in labels(window))
    assert len(tab_order(window)) == 2


def test_closing_horda_leaves_the_session(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = (vm / "shell").read_text().strip()
    # The tab bar lists the sessions, and the wheel scrolls back.
    session = boxes.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip()
    assert session.startswith("horda-")
    assert boxes.tmux_in(vm, "show-options", "-v", "-t", session, "status") == "off\n"
    assert boxes.tmux_in(vm, "show-options", "-v", "-t", session, "mouse") == "on\n"
    assert boxes.tmux_in(vm, "show-options", "-v", "-t", session, "detach-on-destroy") == "on\n"
    window.destroy()
    wait_until(lambda: boxes.tmux_in(vm, "list-clients") == "")
    assert runs(shell)
    assert boxes.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip() == session


def test_a_touchpad_scrolls_back_about_as_far_as_the_fingers_moved(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "for i in {1..300}; do echo $i; done")
    wait_until(lambda: "\n300\n" in terminal(window))
    session = boxes.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip()

    def scrolled() -> int:
        """How many lines tmux's copy mode is scrolled back, -1 if not in it."""
        lines = "#{?pane_in_mode,#{scroll_position},-1}"
        return int(boxes.tmux_in(vm, "display-message", "-p", "-t", session, lines))

    desktop.point()
    desktop.scroll(-100)
    wait_until(lambda: scrolled() > 0)
    later = time.monotonic() + 0.5
    wait_until(lambda: time.monotonic() > later)
    # 100 px are 10 clicks of the wheel: the first starts copy mode, and each other one scrolls 5
    # lines. A VTE that scales them itself makes them 5 or 6. Each pixel a click would be 495.
    assert 0 < scrolled() <= 50


def test_tmuxs_own_keys_are_off_the_users_too(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop")
    # The user's own: Ctrl+Space and then C opens a window, Alt+Up shows the session before.
    (vm / "home/.tmux.conf").write_text(
        "set -g prefix C-Space\nbind c new-window\nbind -n M-Up switch-client -p\n"
    )
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    session = boxes.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip()
    boxes.tmux_in(vm, "new-session", "-d", "-s", "mine")
    for keys in ("Ctrl+ ", "c", "Ctrl+b", "c", "Alt+Up"):
        desktop.press(keys)
    # The shell got them all, before this.
    desktop.press("Ctrl+c")
    wait_until(lambda: "^C" in terminal(window) and prompted(window))
    enter(desktop, "echo still here")
    wait_until(lambda: "\nstill here\n" in terminal(window))
    windows = boxes.tmux_in(vm, "list-windows", "-a", "-F", "#{session_name}").split()
    assert sorted(windows) == sorted([session, "mine"])
    assert boxes.tmux_in(vm, "list-clients", "-F", "#{client_session}").split() == [session]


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
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    (vm / "home/keys.py").write_text(KEYS_PROGRAM)
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "for i in {1..300}; do echo $i; done")
    wait_until(lambda: "\n300\n" in terminal(window))
    desktop.press("Shift+PageUp")
    wait_until(lambda: scrolled(boxes, vm) > 0)
    page = scrolled(boxes, vm)
    desktop.press("Shift+PageUp")
    wait_until(lambda: scrolled(boxes, vm) == 2 * page)
    desktop.press("Shift+PageDown")
    wait_until(lambda: scrolled(boxes, vm) == page)
    # Scrolled to the end, back at the shell.
    desktop.press("Shift+PageDown")
    wait_until(lambda: scrolled(boxes, vm) == -1)
    enter(desktop, "python3 ~/keys.py")
    wait_until(lambda: terminal(window).strip() == "ready")
    desktop.press("Shift+PageUp")
    wait_until(lambda: "got '\\x1b[5;2~'" in terminal(window))
    assert scrolled(boxes, vm) == -1


def scrolled(boxes: Boxes, vm: Path) -> int:
    """How many lines tmux's copy mode is scrolled back in the VM's one session, -1 if not in it."""
    session = boxes.tmux_in(vm, "list-sessions", "-F", "#{session_name}").strip()
    lines = "#{?pane_in_mode,#{scroll_position},-1}"
    return int(boxes.tmux_in(vm, "display-message", "-p", "-t", session, lines))


def test_every_session_has_a_tab_once_horda_starts_again(boxes, open_window, desktop, code_server):
    vm = boxes.vm("local", "web", "work/shop", "work/api")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "x=be''fore; echo $x")
    wait_until(lambda: "\nbefore\n" in terminal(window))
    window.destroy()
    # And one made by hand, whose name and folder are the VM's words.
    boxes.tmux_in(vm, "new-session", "-d", "-s", "<b>mine", "-c", str(vm / "home/work/api"))
    window = open_window()
    wait_until(lambda: tab_order(window) == ["[Projects]", ">_ shop", ">_ api"], 10)
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    assert view.get_nth_page(2).get_tooltip() == "web · ~/work/api"
    assert tabs(window) == [(">_ shop", PALETTE[0]), (">_ api", PALETTE[0])]
    # The same shell as before.
    desktop.press("Alt+1")
    wait_until(lambda: prompted(window))
    enter(desktop, "echo $x-again")
    wait_until(lambda: "\nbefore-again\n" in terminal(window))
    # A terminal from it starts where its shell is, and doesn't come twice.
    enter(desktop, "cd ../api")
    desktop.press("Alt+t")
    wait_until(lambda: tab_order(window)[2] == "[>_ shop]" and prompted(window))
    enter(desktop, "pwd")
    wait_until(lambda: f"\n{vm / 'home/work/api'}\n" in terminal(window))
    assert len(boxes.tmux_in(vm, "list-sessions").splitlines()) == 3
    assert len(tab_order(window)) == 4


def test_a_terminal_dragged_to_another_place_keeps_its_connection(
    boxes, open_window, desktop, code_server
):
    vm = boxes.vm("local", "web", "work/shop")
    code_server(vm)
    window = open_window()
    open_shop(window, desktop)
    desktop.press("u")
    wait_until(lambda: page(window) == "/home/work:")
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "x=be''fore; echo $x")
    wait_until(lambda: "\nbefore\n" in terminal(window))
    drag_tab(window, desktop, ">_ work", "shop")
    wait_until(lambda: tab_order(window) == ["Projects", "[>_ work]", "shop"])
    enter(desktop, "echo $x-again")
    wait_until(lambda: "\nbefore-again\n" in terminal(window))
    assert len((vm / "terminals").read_text().split()) == 1
    assert "ended" not in labels(window)


def test_copies_and_pastes_with_ctrl_shift(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    enter(desktop, "echo copied")
    wait_until(lambda: "\ncopied\n" in terminal(window))
    shown_terminal(window).select_all()
    desktop.press("Ctrl+Shift+c")
    clipboard = Gdk.Display.get_default().get_clipboard()
    wait_until(lambda: "copied" in clipboard_text(clipboard))
    clipboard.set_content(
        Gdk.ContentProvider.new_for_bytes(
            "text/plain;charset=utf-8", GLib.Bytes.new(b"echo pasted")
        )
    )
    desktop.press("Ctrl+Shift+v")
    # Once the clipboard was read, which takes a moment.
    wait_until(lambda: terminal(window).rstrip().endswith("echo pasted"))
    desktop.press("Enter")
    wait_until(lambda: "\npasted\n" in terminal(window))


def shown_terminal(window: Window) -> Vte.Terminal:
    return next(w for w in widgets(window) if isinstance(w, Vte.Terminal))


def clipboard_text(clipboard: Gdk.Clipboard) -> str:
    read: list[str] = []

    def done(clipboard: Gdk.Clipboard, result: Gio.AsyncResult) -> None:
        try:
            read.append(clipboard.read_text_finish(result) or "")
        except GLib.Error as e:  # empty, before the key arrived
            read.append(f"unreadable: {e.message}")

    clipboard.read_text_async(None, done)
    wait_until(lambda: read)
    return read[0]


def test_keys_that_move_the_focus_elsewhere_stay_in_the_terminal(
    boxes, open_window, desktop, code_server
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = window.get_focus()
    assert isinstance(shell, Vte.Terminal)
    for keys in ("Tab", "Shift+Tab", "Ctrl+Tab", "Ctrl+Shift+Tab"):
        desktop.press(keys)
    desktop.press("Ctrl+c")  # whatever bash made of them
    # Typed ahead of the shell, which may still be completing, Ctrl+C garbles the keys around it.
    wait_until(lambda: "^C" in terminal(window) and prompted(window))
    enter(desktop, "echo still here")
    wait_until(lambda: "\nstill here\n" in terminal(window))
    assert window.get_focus() == shell


def test_a_terminal_zooms_with_the_pages(boxes, open_window, desktop, code_server):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Ctrl+=")
    # A new terminal starts at the zoom.
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = shown_terminal(window)
    assert shell.get_font_scale() == 1.1
    height = shell.get_char_height()
    desktop.press("Ctrl+=")
    wait_until(lambda: shell.get_font_scale() == 1.2 and shell.get_char_height() > height)
    # A key in another tab zooms it too.
    desktop.press("Alt+1")
    wait_until(lambda: page(window) == "/home/work/shop:")
    desktop.press("Ctrl+0")
    wait_until(lambda: shell.get_font_scale() == 1)


def test_every_terminal_has_the_colours_that_the_user_picks(
    boxes, open_window, desktop, code_server, state_path
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = shown_terminal(window)
    assert background(shell) == "#eff1f5"  # Catppuccin Latte, until the user picks another theme
    desktop.press("Alt+Home")
    open_preferences(window, desktop)
    # The list opens at the theme of the terminals, and the arrows pick the next one at once.
    wait_until(lambda: focused_theme(window) == "Catppuccin Latte" and in_sight(window))
    desktop.press("Down")
    wait_until(lambda: focused_theme(window) == "Catppuccin Macchiato")
    assert background(shell) == background(preview(window)) == "#24273a"
    # Typing picks the first match, the last theme there is.
    desktop.type("zen")
    wait_until(lambda: focused_theme(window) == "Zenburn" and in_sight(window))
    assert background(shell) == background(preview(window)) == "#3a3a3a"
    desktop.press("Enter")
    wait_until(lambda: not preferences_open(window))
    assert state.theme(state_path) == "zenburn"
    # A new terminal has the colours, and so has every terminal once Horda starts again.
    desktop.press("Alt+2")
    wait_until(lambda: window.get_focus() == shell)
    desktop.press("Alt+t")
    wait_until(lambda: len(tab_order(window)) == 4 and prompted(window))
    assert background(shown_terminal(window)) == "#3a3a3a"
    window.destroy()
    window = open_window()
    wait_until(lambda: len(tab_order(window)) == 3, 10)
    desktop.press("Alt+1")
    wait_until(lambda: prompted(window))
    assert background(shown_terminal(window)) == "#3a3a3a"


def test_a_theme_that_is_gone_is_the_default_and_one_that_can_not_be_kept_says_so(
    open_window, desktop, state_path
):
    state.save_theme(state_path, "gone")
    # Where the file is written before it replaces the old one.
    state_path.with_suffix(".new").mkdir(parents=True)
    window = open_window()
    open_preferences(window, desktop)
    wait_until(lambda: focused_theme(window) == "Catppuccin Latte")
    desktop.press("Down")
    wait_until(lambda: "These colours are gone once Horda ends: [Errno 21]" in labels(window))
    # Escape, as the focus is in the list, closes the preferences.
    desktop.press("Escape")
    wait_until(lambda: not preferences_open(window))


def test_every_terminal_has_the_font_that_the_user_picks(
    boxes, open_window, desktop, code_server, state_path
):
    code_server(boxes.vm("local", "web", "work/shop"))
    window = open_window()
    open_shop(window, desktop)
    desktop.press("Alt+t")
    wait_until(lambda: prompted(window))
    shell = shown_terminal(window)
    assert font(shell) == "Adwaita Mono 11"  # GNOME's, until the user picks another font
    desktop.press("Alt+Home")
    open_preferences(window, desktop)
    assert font(preview(window)) == "Adwaita Mono 11"
    fonts = open_fonts(window, desktop)
    desktop.type("dejavu")
    # Only monospace fonts, and the search leaves those of one family.
    wait_until(lambda: "DejaVu Sans Mono Regular" in labels(fonts))
    wait_until(lambda: "Adwaita Mono Regular" not in labels(fonts))
    # GTK's own keys: the first Down goes into the list, the second picks its first font. See
    # R_gtk_font_dialog.
    desktop.press("Down")
    desktop.press("Down")
    desktop.press("Enter")
    wait_until(lambda: font(shell) == "DejaVu Sans Mono 11")
    assert font(preview(window)) == "DejaVu Sans Mono 11"
    assert state.font(state_path) == "DejaVu Sans Mono 11"
    # A new terminal has the font, and so has every terminal once Horda starts again.
    # The keys are back in the preferences, which Escape closes.
    wait_until(lambda: window.is_active() and window.get_focus() == button(window, "DejaVu"))
    desktop.press("Escape")
    wait_until(lambda: not preferences_open(window))
    desktop.press("Alt+2")
    desktop.press("Alt+t")
    wait_until(lambda: len(tab_order(window)) == 4 and prompted(window))
    assert font(shown_terminal(window)) == "DejaVu Sans Mono 11"
    window.destroy()
    window = open_window()
    wait_until(lambda: len(tab_order(window)) == 3, 10)
    desktop.press("Alt+1")
    wait_until(lambda: prompted(window))
    assert font(shown_terminal(window)) == "DejaVu Sans Mono 11"


def open_preferences(window: Window, desktop: Desktop) -> None:
    """From Projects, with the keys: the button is at the bottom of the window, which may be below
    the compositor's screen, out of the pointer's reach. See R_headless_keys."""
    wait_until(lambda: "Preferences" in labels(window))
    button(window, "Preferences").grab_focus()
    desktop.press(" ")
    wait_until(lambda: focused_theme(window))


def preferences_open(window: Window) -> bool:
    return any(isinstance(w, Adw.PreferencesDialog) for w in widgets(window))


def open_fonts(window: Window, desktop: Desktop) -> Gtk.Window:
    """GTK's font dialog, from the preferences, with the keys."""
    button(window, "Adwaita Mono 11").grab_focus()
    desktop.press("Enter")
    shown: list[Gtk.Window] = []

    def find() -> bool:
        windows = Gtk.Window.list_toplevels()
        shown[:] = [w for w in windows if isinstance(w, Gtk.FontChooserDialog) and w.is_active()]
        return bool(shown)

    wait_until(find)
    return shown[0]


def preview(window: Window) -> Vte.Terminal:
    """The terminal in the preferences, which shows how the others look."""
    dialog = next(w for w in widgets(window) if isinstance(w, Adw.PreferencesDialog))
    return next(w for w in widgets(dialog) if isinstance(w, Vte.Terminal))


def font(shell: Vte.Terminal) -> str:
    """As Pango describes it."""
    described: str = shell.get_font().to_string()
    return described


def focused_theme(window: Window) -> str:
    """The theme that has the focus in the list of themes, if it is open."""
    focus = window.get_focus()
    if not isinstance(focus, Gtk.ListBoxRow) or not focus.get_ancestor(Adw.PreferencesDialog):
        return ""
    # None in a row that the search just hid, which has the focus for a moment.
    return next((w.get_label() for w in widgets(focus) if isinstance(w, Gtk.Label)), "")


def in_sight(window: Window) -> bool:
    """Whether the list of themes is scrolled to the one that has the focus."""
    row = window.get_focus()
    scrolled = row.get_ancestor(Gtk.ScrolledWindow)
    found, bounds = row.compute_bounds(scrolled)
    top, bottom = bounds.get_y(), bounds.get_y() + bounds.get_height()
    return found and bounds.get_height() > 0 and top >= 0 and bottom <= scrolled.get_height()


def background(shell: Vte.Terminal) -> str:
    """`#rrggbb`"""
    drawn = shell.get_color_background_for_draw()
    return "#" + "".join(f"{round(c * 255):02x}" for c in (drawn.red, drawn.green, drawn.blue))
