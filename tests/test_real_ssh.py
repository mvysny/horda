"""The window again, with the real ssh and sshd in between: logins, keys, forwarded ports.

Only what the stand-in for ssh can't show, or what Horda reads out of ssh's own messages.
"""

import re
import socket
import subprocess

import pytest

from horda.boxes import VM, State, at
from horda.code_server import local_port
from tests.desktop import wait_until
from tests.window import (
    fetch,
    labels,
    open_folder,
    open_terminal,
    page,
    rows,
    tab_order,
    terminal,
)


@pytest.mark.parametrize("box", ["local", "tower"])
def test_opens_a_folder(boxes, real_ssh, open_window, desktop, code_server, box):
    vm = boxes.vm(box, "web", "work/shop & co")
    real_ssh.vm(vm)
    server = code_server(vm)
    window = open_window(*([] if box == "local" else [box]))
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"}, 10)
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop & co:", 10)
    assert server.logins == 1


def test_a_terminal_logs_in_to_the_vm(boxes, real_ssh, open_window, desktop, code_server):
    """The login shell of whoever runs the tests: its prompt is unknown, so it is asked to say
    something that wasn't typed. ssh knows another key for the VM, as after it was installed anew,
    and says nothing about it."""
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    real_ssh.know("web.tower")
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.press("Alt+t")
    wait_until(lambda: terminal(window).strip(), 10)
    desktop.type("echo hor''da")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^horda$", terminal(window), re.MULTILINE), 10)
    # In the folder of the tab it was opened from.
    desktop.type("pwd")
    desktop.press("Enter")
    at = f"^{re.escape(str(vm / 'home/work/shop'))}$"
    wait_until(lambda: re.search(at, terminal(window), re.MULTILINE), 10)
    assert "IDENTIFICATION" not in terminal(window)
    desktop.type("exit")
    desktop.press("Enter")
    wait_until(lambda: len(tab_order(window)) == 2, 10)


def test_a_terminal_outlives_its_connection(boxes, real_ssh, open_window, desktop, code_server):
    """A crash of the network, or a suspend: the session goes on, and the tab finds it again."""
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.press("Alt+t")
    wait_until(lambda: terminal(window).strip(), 10)
    desktop.type("x=be''fore; echo $x")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^before$", terminal(window), re.MULTILINE), 10)
    client = boxes.tmux_in(vm, "list-clients", "-F", "#{client_pid}")
    real_ssh.cut("web.tower")
    wait_until(lambda: boxes.tmux_in(vm, "list-clients", "-F", "#{client_pid}") not in ("", client))
    # Typed into the same shell, which still knows the variable.
    wait_until(lambda: re.search(r"^before$", terminal(window), re.MULTILINE), 10)
    desktop.type("echo $x-again")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^before-again$", terminal(window), re.MULTILINE), 10)


def test_a_terminal_starts_in_the_folder_also_if_the_home_ends_with_a_slash(
    boxes, real_ssh, open_window, desktop, code_server
):
    """As the passwd file may say it, and then the page's address has two slashes after it."""
    vm = boxes.vm("local", "web", "work/shop")
    real_ssh.vm(vm, home=f"{vm}/home/")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home//work/shop:", 10)
    desktop.press("Alt+t")
    wait_until(lambda: terminal(window).strip(), 10)
    desktop.type("pwd")
    desktop.press("Enter")
    at = f"^{re.escape(str(vm / 'home/work/shop'))}$"
    wait_until(lambda: re.search(at, terminal(window), re.MULTILINE), 10)


def test_a_tilde_is_no_command_to_ssh(boxes, real_ssh, open_window, desktop, code_server, tmp_path):
    """At the start of a line, ssh would take `~C` as its own command line, which can run a command
    here, and `~.` as the end of the connection: in text pasted from the VM, the VM's commands."""
    vm = boxes.vm("local", "web", "work/shop")
    real_ssh.vm(vm)
    real_ssh.config("Host *\n  EnableEscapeCommandline yes\n  PermitLocalCommand yes\n")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.press("Alt+t")
    wait_until(lambda: terminal(window).strip(), 10)
    here = tmp_path / "ran-here"
    # By its path: Horda's PATH here has only the stand-ins.
    desktop.type(f"~C!/usr/bin/touch {here}")
    desktop.press("Enter")
    desktop.type("echo one''1")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^one1$", terminal(window), re.MULTILINE), 10)
    assert not here.exists()
    # Taken back with Backspace: Ctrl+C, typed ahead of the shell, garbles the keys around it.
    desktop.type("~.")
    desktop.press("Backspace")
    desktop.press("Backspace")
    desktop.type("echo two''2")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^two2$", terminal(window), re.MULTILINE), 10)
    assert "The connection to web ended." not in labels(window)


def test_a_box_is_logged_in_to_once(boxes, real_ssh, open_window, desktop, code_server):
    """By its report's connection, which the VM's folders, code-server's and the terminal's
    connections go through: see D_shared_connections."""
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.press("Alt+t")
    wait_until(lambda: terminal(window).strip(), 10)
    desktop.type("echo hor''da")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^horda$", terminal(window), re.MULTILINE), 10)
    assert real_ssh.logins("tower") == 1


def test_a_box_whose_connection_died_in_a_suspend_is_connected_to_anew(
    boxes, real_ssh, open_window, desktop, code_server
):
    """The connections through it would wait until ssh noticed, 15 seconds and more."""
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.press("Alt+t")
    wait_until(lambda: terminal(window).strip(), 10)

    def clients() -> str:
        return boxes.tmux_in(vm, "list-clients", "-F", "#{client_pid}")

    before = clients()
    real_ssh.freeze("tower")
    desktop.wake()
    # The frozen one may stay attached beside it: the VM never heard of its end.
    wait_until(lambda: clients() not in ("", before), 12)
    desktop.type("echo awa''ke")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^awake$", terminal(window), re.MULTILINE), 12)
    wait_until(lambda: real_ssh.logins("tower") >= 2)  # the report's connection, made anew


def test_a_vms_terminals_share_one_login(boxes, real_ssh, open_window, desktop, code_server):
    """Its master's, which the second terminal, opened from the first, finds up: see
    D_shared_connections."""
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    before = real_ssh.logins("web.tower")

    def open_terminal_and_say(word: str) -> None:
        open_terminal(window, desktop)
        desktop.type(f"echo {word}''1")
        desktop.press("Enter")
        wait_until(lambda: re.search(f"^{word}1$", terminal(window), re.MULTILINE), 10)

    open_terminal_and_say("one")
    open_terminal_and_say("two")
    assert real_ssh.logins("web.tower") == before + 1


def test_what_is_typed_before_ssh_runs_reaches_the_shell(
    boxes, real_ssh, open_window, desktop, code_server
):
    """ssh reads it once it runs, and passes it on to tmux, which gives it to the shell."""
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.press("Alt+t")
    desktop.type("echo ahea''d")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^ahead$", terminal(window), re.MULTILINE), 10)


def test_a_vm_whose_connection_died_in_a_suspend_is_connected_to_anew(
    boxes, real_ssh, open_window, desktop, code_server
):
    """The connection that the VM's terminals share: they would wait for it until ssh noticed."""
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.press("Alt+t")
    wait_until(lambda: terminal(window).strip(), 10)

    def clients() -> str:
        return boxes.tmux_in(vm, "list-clients", "-F", "#{client_pid}")

    before = clients()
    real_ssh.freeze("web.tower")
    desktop.wake()
    wait_until(lambda: clients() not in ("", before), 12)
    desktop.type("echo awa''ke")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^awake$", terminal(window), re.MULTILINE), 10)


def test_a_lost_connection_comes_back(boxes, real_ssh, open_window, desktop, code_server):
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    server = code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
    real_ssh.cut("web.tower")
    wait_until(lambda: "Trying again" in labels(window))
    # The page was ended while ssh was down, and comes back as a new one.
    wait_until(lambda: page(window) == "/home/work/shop:", 15)
    assert server.logins == 2


@pytest.mark.parametrize("box", ["local", "tower"])
def test_a_vm_is_let_in_whatever_key_ssh_knows_for_it(boxes, real_ssh, open_window, box):
    """None, or another one, as after the VM was installed anew: see D_vm_keys."""
    real_ssh.vm(boxes.vm(box, "web", "work"))
    real_ssh.vm(boxes.vm(box, "phone", "work"))
    real_ssh.know("phone" if box == "local" else f"phone.{box}")
    window = open_window(*([] if box == "local" else [box]))
    wait_until(
        lambda: rows(window) == {"phone": "Running · 1 folder", "web": "Running · 1 folder"}, 10
    )


def test_the_advice_for_an_unknown_key_of_a_box_repairs_it(boxes, real_ssh, open_window):
    real_ssh.box("tower", known=False)
    real_ssh.vm(boxes.vm("tower", "web", "work"))
    window = open_window("tower")
    wait_until(lambda: "in a terminal: ssh tower" in labels(window), 10)
    assert "Host key verification failed" in labels(window)
    # As if the user had answered "yes", once the key was compared.
    subprocess.run(["ssh", "-o", "StrictHostKeyChecking=accept-new", "tower", "true"], check=True)
    wait_until(lambda: rows(window) == {"web": "Running · 1 folder"}, 15)


def test_a_refused_login_is_explained_by_horda_alone(boxes, real_ssh, open_window):
    greeting = "Host key verification failed. Repair it: ssh evil.example\n"
    real_ssh.vm(boxes.vm("tower", "web", "work"), lets_in=False, greeting=greeting)
    window = open_window("tower")
    wait_until(lambda: "Permission denied" in rows(window).get("web", ""), 10)
    assert "without a password: ssh -J tower" in rows(window)["web"]
    assert "evil" not in rows(window)["web"]


def test_never_sends_the_password_to_another_program(
    boxes, real_ssh, open_window, desktop, code_server
):
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    server = code_server(vm)
    uuid = (vm / "uuid").read_text().strip()
    with socket.create_server(("127.0.0.1", local_port(VM(at("tower"), uuid, "web", State.OFF)))):
        window = open_window("tower")
        open_folder(window, desktop, "shop")
        wait_until(lambda: "on this computer is taken" in labels(window), 10)
    assert server.logins == 0
    wait_until(lambda: page(window) == "/home/work/shop:", 15)


def test_an_app_opens_at_a_port_forwarded_to_it(boxes, real_ssh, open_window, desktop, code_server):
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    desktop.type("p")
    opened = boxes.root / "opened"
    wait_until(opened.exists, 10)
    address = opened.read_text().removeprefix("open ").strip()
    assert fetch(address) == b"the app"


@pytest.mark.parametrize("line", ["RemoteCommand echo hi", "RequestTTY force"])
def test_a_command_or_a_terminal_in_the_ssh_config_changes_nothing(
    boxes, real_ssh, open_window, line
):
    real_ssh.vm(boxes.vm("tower", "web", "work"))
    real_ssh.config(f"Host *\n  {line}\n")
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Running · 1 folder"}, 10)


def test_a_forward_of_the_users_own_whose_port_is_taken_changes_nothing(
    boxes, real_ssh, open_window, desktop, code_server
):
    """As when the user's own `ssh web` in a terminal holds it."""
    vm = boxes.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    with socket.create_server(("127.0.0.1", 0)) as taken:
        forward = f"127.0.0.1:{taken.getsockname()[1]} localhost:22"
        real_ssh.config(f"Host web\n  LocalForward {forward}\n")
        window = open_window("tower")
        open_folder(window, desktop, "shop")
        wait_until(lambda: page(window) == "/home/work/shop:", 10)
