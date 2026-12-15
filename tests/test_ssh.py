"""The command lines, read back by the real ssh: `ssh -G` says what it would do with them."""

import shlex
import shutil
import subprocess

import pytest

from horda.boxes import LOCAL, VM, Network, State, at
from horda.ssh import (
    Route,
    advice_for_box,
    advice_for_vm,
    forward,
    host_name,
    in_vm,
    login,
    on_box,
    refusal,
)

UUID = "00000000-0000-0000-0000-000000000001"
WEB = Route("10.0.0.7")

needs_ssh = pytest.mark.skipif(shutil.which("ssh") is None, reason="no ssh here")


def understood(argv: list[str]) -> dict[str, str]:
    output = subprocess.run(["ssh", "-G", *argv[1:]], capture_output=True, text=True, check=True)
    return dict(line.split(" ", 1) for line in output.stdout.splitlines() if " " in line)


@needs_ssh
def test_a_vm_on_another_box_is_reached_through_it():
    options = understood(in_vm(VM(at("dev@tower"), UUID, "web", State.RUNNING), WEB, "ls"))
    assert options["host"] == "web"
    assert options["hostname"] == "10.0.0.7"
    assert options["proxycommand"].endswith("-W '[%h]:%p' -- dev@tower")


@needs_ssh
@pytest.mark.parametrize("box", [LOCAL, at("tower")])
@pytest.mark.parametrize("control", [None, "/run/horda/1-x"])
def test_a_vm_gets_nothing_to_reach_out_with(box, control):
    options = understood(in_vm(VM(box, UUID, "web", State.RUNNING), WEB, "ls", control))
    assert options["forwardagent"] == options["forwardx11"] == "no"
    assert options["clearallforwardings"] == options["batchmode"] == "yes"
    # Nor what ~/.ssh/config may add: a terminal, or a command in the place of Horda's.
    assert options["requesttty"] == "false"
    assert "remotecommand" not in options


@needs_ssh
@pytest.mark.parametrize("box", [LOCAL, at("tower")])
def test_a_login_gets_a_terminal_and_nothing_else(box):
    options = understood(login(VM(box, UUID, "web", State.RUNNING), WEB, "true"))
    assert options["requesttty"] == "true"
    assert "remotecommand" not in options  # the login shell, not what ~/.ssh/config says
    assert options["forwardagent"] == options["forwardx11"] == "no"
    assert options["clearallforwardings"] == options["batchmode"] == "yes"


@needs_ssh
def test_a_port_is_added_through_a_connection_of_horda_s_own():
    vm = VM(at("tower"), UUID, "web", State.RUNNING)
    assert "controlpath" not in understood(in_vm(vm, WEB, "ls"))  # none
    options = understood(in_vm(vm, WEB, "ls", "/run/horda/1-x"))
    assert (options["controlmaster"], options["controlpath"]) == ("true", "/run/horda/1-x")
    assert "-S none" in options["proxycommand"]
    asked = forward("/run/horda/1-x", "127.0.0.1:20001:127.0.0.1:8080")
    assert asked[asked.index("-F") + 1] == "none"  # nothing of ~/.ssh/config either


@needs_ssh
@pytest.mark.parametrize("box", [LOCAL, at("tower")])
@pytest.mark.parametrize("terminal", [False, True])
def test_a_vms_key_is_never_checked_against_any_file(box, terminal):
    """Nor warned about, where the user's files have another one: see D_vm_keys."""
    vm = VM(box, UUID, "web", State.RUNNING)
    options = understood(login(vm, WEB, "true") if terminal else in_vm(vm, WEB, "ls", "/run/x"))
    assert options["stricthostkeychecking"] == "false"
    assert options["userknownhostsfile"] == options["globalknownhostsfile"] == "/dev/null"
    assert "knownhostscommand" not in options  # none


@needs_ssh
@pytest.mark.parametrize("terminal", [False, True])
def test_a_boxs_key_is_always_checked_also_on_the_way_to_a_vm(terminal):
    """Whatever the box says of its VMs is worth what this check is worth: see D_vm_keys."""
    vm = VM(at("tower"), UUID, "web", State.RUNNING)
    proxy = understood(login(vm, WEB, "true") if terminal else in_vm(vm, WEB, "ls"))["proxycommand"]
    # As ssh runs it, with the VM's address and port.
    through = shlex.split(proxy.replace("%h", "10.0.0.7").replace("%p", "22"))
    for argv in (on_box(at("tower"), "true"), through):
        assert "/dev/null" not in " ".join(argv)
        options = understood(argv)
        assert options["stricthostkeychecking"] == "true"
        assert "/dev/null" not in options["userknownhostsfile"]


def test_says_how_to_repair_the_ssh_setup():
    remote, local = (VM(box, UUID, "My VM", State.RUNNING) for box in (at("dev@tower"), LOCAL))
    # Only the box's key is checked, so only the box's can be unknown.
    unknown = "No ED25519 host key is known for dev@tower.\nHost key verification failed."
    assert advice_for_vm(remote, WEB, unknown).endswith(
        "Compare its key and accept it, once, in a terminal: ssh dev@tower"
    )
    assert advice_for_box(at("tower"), unknown).endswith("in a terminal: ssh tower")
    denied = "web: Permission denied (publickey)."
    assert advice_for_vm(remote, WEB, denied).endswith(
        "without a password: ssh -J dev@tower -o HostName=10.0.0.7 -o StrictHostKeyChecking=no"
        " -o UserKnownHostsFile=/dev/null My-VM"
    )
    assert advice_for_vm(local, WEB, denied).endswith(
        "without a password: ssh -o HostName=10.0.0.7 -o StrictHostKeyChecking=no"
        " -o UserKnownHostsFile=/dev/null My-VM"
    )
    # Nothing to repair: it may just be booting.
    assert advice_for_vm(remote, WEB, "Connection refused") == "Connection refused"


def test_says_why_it_does_not_connect_and_how_the_user_changes_that():
    unclean = Network(None, ("phone has no clean-traffic filter", "the port enp3s0 has no filter"))
    assert refusal(unclean) == (
        "Horda doesn't connect, as another VM could pose as it: phone has no clean-traffic filter;"
        " the port enp3s0 has no filter. virtui's health check gives every VM a clean-traffic"
        " filter with an IP; or the preferences let Horda connect all the same"
    )


def test_this_computer_needs_no_ssh():
    assert on_box(LOCAL, "echo hi") == ["sh", "-c", "echo hi"]


@pytest.mark.parametrize(
    ("name", "host"), [("web", "web"), ("My VM", "My-VM"), ("-oX=`id`", "oX--id-"), ("--", "vm")]
)
def test_any_vm_name_becomes_a_host_name(name, host):
    assert host_name(VM(LOCAL, UUID, name, State.OFF)) == host
