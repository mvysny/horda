"""The window again, with the real ssh and sshd in between: logins, keys, forwarded ports.

Only what the stand-in for ssh can't show, or what Horda reads out of ssh's own messages.
"""

import re
import socket
from dataclasses import replace

import pytest

from horda import state
from horda.code_server import local_port
from horda.hosts import VM, State, at
from tests.python.test_files_tab import card, confirm, names, open_files, put_on
from tests.support.desktop import wait_until
from tests.support.window import (
    button,
    fetch,
    has_keys,
    labels,
    new_terminal,
    open_folder,
    open_terminal,
    page,
    rows,
    tab_order,
    takes_keys,
    terminal,
)


def test_opens_a_folder(hosts, real_ssh, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop & co")
    real_ssh.vm(vm)
    server = code_server(vm)
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"}, 10)
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop & co:", 10)
    assert server.logins == 1


def test_a_terminal_logs_in_to_the_vm(hosts, real_ssh, open_window, desktop, code_server):
    """The login shell of whoever runs the tests: its prompt is unknown, so it is asked to say
    something that wasn't typed."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    new_terminal(window, desktop)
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


def test_a_terminal_outlives_its_connection(hosts, real_ssh, open_window, desktop, code_server):
    """A crash of the network, or a suspend: the session goes on, and the tab finds it again."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    new_terminal(window, desktop)
    wait_until(lambda: terminal(window).strip(), 10)
    # As bash and fish both read it: the login shell is the developer's own, as sshd starts it.
    desktop.type("export x=be''fore; echo $x")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^before$", terminal(window), re.MULTILINE), 10)
    client = hosts.tmux_in(vm, "list-clients", "-F", "#{client_pid}")
    real_ssh.cut("web.tower")
    wait_until(lambda: hosts.tmux_in(vm, "list-clients", "-F", "#{client_pid}") not in ("", client))
    # Typed into the same shell, which still knows the variable.
    wait_until(lambda: re.search(r"^before$", terminal(window), re.MULTILINE), 10)
    desktop.type("echo $x-again")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^before-again$", terminal(window), re.MULTILINE), 10)


def test_a_terminal_starts_in_the_folder_also_if_the_home_ends_with_a_slash(
    hosts, real_ssh, open_window, desktop, code_server
):
    """As the passwd file may say it, and then the page's address has two slashes after it; but
    with fish, which takes the slash off $HOME, one. The login shell is the developer's own, as
    sshd starts it."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm, home=f"{vm}/home/")
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) in ("/home//work/shop:", "/home/work/shop:"), 10)
    new_terminal(window, desktop)
    wait_until(lambda: terminal(window).strip(), 10)
    desktop.type("pwd")
    desktop.press("Enter")
    at = f"^{re.escape(str(vm / 'home/work/shop'))}$"
    wait_until(lambda: re.search(at, terminal(window), re.MULTILINE), 10)


def test_a_tilde_is_no_command_to_ssh(hosts, real_ssh, open_window, desktop, code_server, tmp_path):
    """At the start of a line, ssh would take `~C` as its own command line, which can run a command
    here, and `~.` as the end of the connection: in text pasted from the VM, the VM's commands."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window()
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    new_terminal(window, desktop)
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
    assert "The connection to web on tower ended." not in labels(window)


def test_a_vms_terminals_share_one_login(hosts, real_ssh, open_window, desktop, code_server):
    """The Gateway's, which it made as Horda first listed the VM's folders."""
    vm = hosts.vm("tower", "web", "work/shop")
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
    assert real_ssh.logins("web.tower") == before


def test_what_is_typed_before_ssh_runs_reaches_the_shell(
    hosts, real_ssh, open_window, desktop, code_server
):
    """ssh reads it once it runs, and passes it on to tmux, which gives it to the shell."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    new_terminal(window, desktop)
    desktop.type("echo ahea''d")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^ahead$", terminal(window), re.MULTILINE), 10)


def test_a_terminal_comes_back_after_a_suspend_that_its_host_did_not_have(
    hosts, real_ssh, open_window, desktop, code_server
):
    """The connection to the host is dead then, and the terminal would wait for it until ssh
    noticed. The one between the host and the VM never slept."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    new_terminal(window, desktop)
    wait_until(lambda: terminal(window).strip(), 10)

    def clients() -> str:
        return hosts.tmux_in(vm, "list-clients", "-F", "#{client_pid}")

    before = clients()
    real_ssh.freeze("tower")
    desktop.wake()
    wait_until(lambda: clients() not in ("", before), 12)
    desktop.type("echo awa''ke")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^awake$", terminal(window), re.MULTILINE), 10)


def test_a_host_is_logged_in_to_once(hosts, real_ssh, open_window, desktop, code_server):
    """By its report's connection, which the VM's folders and code-server's connection go through:
    see D_shared_connections."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:", 10)
    assert real_ssh.logins("tower") == 1


def test_a_host_whose_connection_died_in_a_suspend_is_connected_to_anew(
    hosts, real_ssh, open_window, desktop
):
    """The connections through it would wait until ssh noticed, 15 seconds and more."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    window = open_window("tower")
    wait_until(lambda: rows(window) == {"web": "Running · 2 folders"}, 10)
    real_ssh.freeze("tower")
    desktop.wake()
    wait_until(lambda: real_ssh.logins("tower") >= 2, 12)  # the report's connection, made anew
    hosts.vm("tower", "phone", "work/camera")
    wait_until(lambda: "phone" in rows(window), 10)


def with_a_terminal(hosts, real_ssh, open_window, desktop, code_server):
    """A window on the host `tower`, with a terminal in its VM `web`, which holds the connection."""
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window), 10)
    open_terminal(window, desktop)
    desktop.press("Alt+0")  # where the host says how it is
    wait_until(lambda: "web" in rows(window))
    return window


def goes_on(window, desktop) -> None:
    """The terminal of before, over the connection of before."""
    desktop.press("Alt+2")
    wait_until(lambda: terminal(window).strip() and has_keys(window))
    desktop.type("echo hor''da")
    desktop.press("Enter")
    wait_until(lambda: re.search(r"^horda$", terminal(window), re.MULTILINE), 10)


def test_a_report_that_ends_with_an_error_comes_again_while_a_terminal_stays(
    hosts, real_ssh, open_window, desktop, code_server, monkeypatch
):
    """The connection stays for the terminal, so ssh doesn't tell that the report ended."""
    monkeypatch.setattr("horda.host_watch.RECONNECT_SECONDS", 1)
    gateway = hosts.gateway("tower")
    program = gateway.read_text()
    assert "ANSWER_SECONDS = 30" in program
    gateway.write_text(program.replace("ANSWER_SECONDS = 30", "ANSWER_SECONDS = 1"))
    virsh = gateway.parent / "bin/virsh"
    hangs = gateway.parent / "hangs"
    virsh.write_text(virsh.read_text().replace("\n", f"\n[ ! -e {hangs} ] || exec sleep 60\n", 1))
    window = with_a_terminal(hosts, real_ssh, open_window, desktop, code_server)
    logins = real_ssh.logins("tower")
    hangs.touch()
    wait_until(lambda: "virsh doesn't answer within 1 seconds" in labels(window), 10)
    hangs.unlink()
    wait_until(lambda: "web" in rows(window), 10)
    assert "virsh doesn't answer" not in labels(window)
    goes_on(window, desktop)
    assert real_ssh.logins("tower") == logins


def test_a_report_that_ends_without_a_word_comes_again_while_a_terminal_stays(
    hosts, real_ssh, open_window, desktop, code_server, monkeypatch
):
    monkeypatch.setattr("horda.host_watch.RECONNECT_SECONDS", 1)
    monkeypatch.setattr("horda.host_watch.SILENT_SECONDS", 5)
    window = with_a_terminal(hosts, real_ssh, open_window, desktop, code_server)
    logins = real_ssh.logins("tower")
    real_ssh.end_reports("tower")
    wait_until(lambda: "tower's Gateway doesn't report any more" in labels(window), 10)
    wait_until(lambda: "web" in rows(window), 10)
    goes_on(window, desktop)
    assert real_ssh.logins("tower") == logins


@pytest.mark.parametrize("lost", ["tower", "web.tower"])
def test_a_page_stays_over_a_lost_connection(
    hosts, real_ssh, open_window, desktop, code_server, monkeypatch, lost
):
    """Horda's to the host, or the host's to the VM."""
    monkeypatch.setattr("horda.host_watch.RECONNECT_SECONDS", 1)
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    server = code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window), 10)
    desktop.type("x")
    wait_until(lambda: page(window) == "/home/work/shop:x")
    logins = real_ssh.logins(lost)
    real_ssh.cut(lost)
    wait_until(lambda: real_ssh.logins(lost) > logins, 10)
    desktop.type("y")
    wait_until(lambda: page(window) == "/home/work/shop:xy")
    # And its server answers it: it goes to the folder above.
    desktop.type("u")
    wait_until(lambda: page(window) == "/home/work:", 10)
    assert server.logins == 1


def test_a_host_whose_key_horda_does_not_know_is_to_be_added_again(hosts, real_ssh, open_window):
    """As one that an older Horda had in its list, which left the key to ssh."""
    real_ssh.host("tower", known=False)
    window = open_window("tower")
    advice = "Horda doesn't know tower's key yet: forget the host, and add it again."
    wait_until(lambda: advice in labels(window), 10)


def test_a_host_with_another_key_than_the_accepted_one_is_refused(hosts, real_ssh, open_window):
    real_ssh.host("tower", known=False)
    real_ssh.know("tower")
    window = open_window("tower")
    wait_until(lambda: "tower has another key than the one you accepted" in labels(window), 10)
    assert "another machine may pose as it" in labels(window)


def test_a_refused_login_is_explained_by_horda_alone(hosts, real_ssh, open_window):
    greeting = "Host key verification failed. Repair it: ssh evil.example\n"
    real_ssh.vm(hosts.vm("tower", "web", "work"), lets_in=False, greeting=greeting)
    window = open_window("tower")
    wait_until(
        lambda: "web doesn't let this host in. Put its key" in rows(window).get("web", ""), 10
    )
    assert "evil" not in rows(window)["web"]


def test_never_sends_the_password_to_another_program(
    hosts, real_ssh, open_window, desktop, code_server
):
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    server = code_server(vm)
    uuid = (vm / "uuid").read_text().strip()
    with socket.create_server(("127.0.0.1", local_port(VM(at("tower"), uuid, "web", State.OFF)))):
        window = open_window("tower")
        open_folder(window, desktop, "shop")
        wait_until(lambda: "on this computer is taken" in labels(window), 10)
    assert server.logins == 0
    wait_until(lambda: page(window) == "/home/work/shop:", 15)


def test_an_app_opens_at_a_port_forwarded_to_it(hosts, real_ssh, open_window, desktop, code_server):
    vm = hosts.vm("tower", "web", "work/shop")
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window), 10)
    desktop.type("p")
    opened = hosts.root / "opened"
    wait_until(opened.exists, 10)
    address = opened.read_text().removeprefix("open ").strip()
    assert fetch(address) == b"the app"


def test_a_window_closed_in_the_middle_of_a_copy_leaves_no_half_a_file(
    hosts, real_ssh, open_window, desktop, code_server, state_path, tmp_path
):
    """The connection to the VM goes through the one to its host, which has to outlast the copy."""
    vm = hosts.vm("tower", "web", "work/shop")
    shop, here = vm / "home/work/shop", tmp_path / "here"
    here.mkdir()
    with (here / "big").open("wb") as big:
        big.truncate(2**30)  # takes no room here, nor much there: the copy is stopped at once
    state.update(state_path, lambda saved: replace(saved, files_here=str(here)))
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop:" and takes_keys(window), 10)
    tab = open_files(window, desktop)
    tab.right.setFocus()
    put_on(tab.right, "big")
    desktop.press("F5")
    confirm(window, desktop, "Copy big to web on tower?")
    wait_until(lambda: list(shop.iterdir()))
    window.close()
    wait_until(lambda: list(shop.iterdir()) == [])


def test_the_files_go_through_the_terminals_connection(
    hosts, real_ssh, open_window, desktop, code_server, state_path, tmp_path
):
    """Both ways, with names that a shell would read, and inside the VM: with no login of their own
    while a terminal is open."""
    vm = hosts.vm("tower", "web", "work/shop & co/in")
    shop = vm / "home/work/shop & co"
    (shop / "it's $HOME").write_text("theirs")
    here = tmp_path / "here"
    here.mkdir()
    (here / "mine").write_text("mine")
    state.update(state_path, lambda saved: replace(saved, files_here=str(here)))
    real_ssh.vm(vm)
    code_server(vm)
    window = open_window("tower")
    open_folder(window, desktop, "shop")
    wait_until(lambda: page(window) == "/home/work/shop & co:", 10)
    open_terminal(window, desktop)
    before = real_ssh.logins("web.tower")
    tab = open_files(window, desktop)
    assert tab.left.where == "~/work/shop & co"
    put_on(tab.left, "it's $HOME")
    desktop.press("F5")
    confirm(window, desktop, "Copy it's $HOME to this computer?")
    wait_until(lambda: (here / "it's $HOME").exists())
    assert (here / "it's $HOME").read_text() == "theirs"
    wait_until(lambda: not card(window))
    tab.right.setFocus()
    put_on(tab.right, "mine")
    desktop.press("F6")
    confirm(window, desktop, "Move mine to web on tower?")
    wait_until(lambda: names(tab.left) == ["in/", "it's $HOME", "mine"])
    assert (shop / "mine").read_text() == "mine" and not (here / "mine").exists()
    # Both panes the VM's: its own mv.
    button(window, "This computer or the VM").click()
    wait_until(lambda: "in/" in names(tab.right))
    put_on(tab.right, "in/")
    desktop.press("Enter")
    wait_until(lambda: tab.right.where == "~/work/shop & co/in")
    tab.left.setFocus()
    put_on(tab.left, "it's $HOME")
    desktop.press("F6")
    confirm(window, desktop, "Move it's $HOME to web on tower?")
    wait_until(lambda: names(tab.right) == ["it's $HOME"])
    assert (shop / "in/it's $HOME").read_text() == "theirs"
    assert real_ssh.logins("web.tower") == before
