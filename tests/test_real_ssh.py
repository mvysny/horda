"""The window again, with the real ssh and sshd in between: logins, keys, forwarded ports.

Only what the stand-in for ssh can't show, or what Horda reads out of ssh's own messages.
"""

import re
import shlex
import socket
import subprocess

import pytest

from horda.boxes import VM, State, at
from horda.code_server import local_port
from tests.desktop import wait_until
from tests.window import labels, open_folder, page, rows, tab_order, terminal


@pytest.mark.parametrize("box", ["local", "tower"])
def test_opens_a_folder(boxes, real_ssh, open_window, desktop, code_server, box):
    vm = boxes.vm(box, "web", "work/shop & co")
    real_ssh.vm(vm)
    server = code_server(vm)
    window = open_window(*([] if box == "local" else [box]))
    wait_until(lambda: rows(window) == {"web": "running · 2 folders"}, 10)
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop & co:", 10)
    assert server.logins == 1


def test_a_terminal_logs_in_to_the_vm(boxes, real_ssh, open_window, desktop, code_server):
    """The login shell of whoever runs the tests: its prompt is unknown, so it is asked to say
    something that wasn't typed."""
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
    # In the folder of the tab it was opened from.
    desktop.type("pwd")
    desktop.press("Enter")
    at = f"^{re.escape(str(vm / 'home/work/shop'))}$"
    wait_until(lambda: re.search(at, terminal(window), re.MULTILINE), 10)
    desktop.type("exit")
    desktop.press("Enter")
    wait_until(lambda: len(tab_order(window)) == 2, 10)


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


def test_the_advice_for_an_unknown_key_repairs_it(boxes, real_ssh, open_window):
    real_ssh.vm(boxes.vm("tower", "web", "work"), known=False)
    window = open_window("tower")
    wait_until(lambda: "in a terminal: " in rows(window).get("web", ""), 10)
    assert "Host key verification failed" in rows(window)["web"]
    ssh, *rest = shlex.split(rows(window)["web"].rpartition("in a terminal: ")[2])
    # As if the user had answered "yes", once the key was compared.
    by_hand = [ssh, "-o", "StrictHostKeyChecking=accept-new", *rest, "true"]
    subprocess.run(by_hand, check=True, timeout=10)
    wait_until(lambda: rows(window) == {"web": "running · 1 folder"}, 15)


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


@pytest.mark.parametrize("line", ["RemoteCommand echo hi", "RequestTTY force"])
def test_a_command_or_a_terminal_in_the_ssh_config_changes_nothing(
    boxes, real_ssh, open_window, line
):
    real_ssh.vm(boxes.vm("tower", "web", "work"))
    real_ssh.config(f"Host *\n  {line}\n")
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "running · 1 folder"}, 10)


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
