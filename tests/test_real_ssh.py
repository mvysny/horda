"""The window again, with the real ssh and sshd in between: logins, keys, forwarded ports.

Only what the stand-in for ssh can't show, or what Horda reads out of ssh's own messages.
"""

import shlex
import socket
import subprocess

import pytest

from horda.boxes import VM, State, at
from horda.code_server import local_port
from tests.desktop import wait_until
from tests.window import labels, open_folder, page, rows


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
        wait_until(lambda: "Address already in use" in labels(window), 10)
    assert server.logins == 0
    wait_until(lambda: page(window) == "/home/work/shop:", 15)
