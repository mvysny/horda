"""The command lines, read back by the real ssh: `ssh -G` says what it would do with them."""

import shutil
import subprocess

import pytest

from horda.boxes import LOCAL, VM, State, at
from horda.ssh import (
    Route,
    advice_for_box,
    advice_for_vm,
    forward,
    host_name,
    in_vm,
    login,
    on_box,
    own_key_name,
)

UUID = "00000000-0000-0000-0000-000000000001"
WEB = Route("10.0.0.7", "web.tower")

needs_ssh = pytest.mark.skipif(shutil.which("ssh") is None, reason="no ssh here")


def understood(argv: list[str]) -> dict[str, str]:
    output = subprocess.run(["ssh", "-G", *argv[1:]], capture_output=True, text=True, check=True)
    return dict(line.split(" ", 1) for line in output.stdout.splitlines() if " " in line)


@needs_ssh
def test_a_vm_on_another_box_is_reached_through_it():
    options = understood(in_vm(VM(at("dev@tower"), UUID, "web", State.RUNNING), WEB, "ls"))
    assert options["host"] == "web"
    assert options["hostname"] == "10.0.0.7"
    assert options["hostkeyalias"] == "web.tower"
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
    assert options["stricthostkeychecking"] == "true"


@needs_ssh
def test_a_port_is_added_through_a_connection_of_horda_s_own():
    vm = VM(at("tower"), UUID, "web", State.RUNNING)
    assert "controlpath" not in understood(in_vm(vm, WEB, "ls"))  # none
    options = understood(in_vm(vm, WEB, "ls", "/run/horda/1-x"))
    assert (options["controlmaster"], options["controlpath"]) == ("true", "/run/horda/1-x")
    assert "-S none" in options["proxycommand"]
    asked = forward("/run/horda/1-x", "127.0.0.1:20001:127.0.0.1:8080")
    assert asked[asked.index("-F") + 1] == "none"  # nothing of ~/.ssh/config either


def test_two_vms_whose_names_become_the_same_have_keys_of_their_own():
    names = ["web-1", "web 1", "web:1", "αβ", "γδ"]
    vms = [VM(at("tower"), f"{UUID[:-1]}{i}", name, State.RUNNING) for i, name in enumerate(names)]
    assert [own_key_name(vm) for vm in vms] == [
        "web-1.tower",
        "web-1-00000001.tower",
        "web-1-00000002.tower",
        "vm-00000003.tower",
        "vm-00000004.tower",
    ]


@needs_ssh
def test_the_key_is_checked_under_the_name_that_locate_found():
    vm = VM(at("tower"), UUID, "web", State.RUNNING)
    options = understood(in_vm(vm, Route("10.0.0.7", "web-dev.local"), "ls"))
    assert (options["hostname"], options["hostkeyalias"]) == ("10.0.0.7", "web-dev.local")


def test_a_vm_on_this_computer_keeps_its_key_under_its_name_alone():
    assert own_key_name(VM(LOCAL, UUID, "web", State.RUNNING)) == "web"


@needs_ssh
@pytest.mark.parametrize("box", [LOCAL, at("tower")])
def test_an_unknown_key_is_refused_everywhere(box):
    argv = in_vm(VM(box, UUID, "web", State.RUNNING), WEB, "ls", "/run/horda/1-x")
    options = understood(argv)
    assert options["stricthostkeychecking"] == "true"
    if box is not LOCAL:
        assert "StrictHostKeyChecking=yes" in options["proxycommand"]


def test_says_how_to_repair_the_ssh_setup():
    remote, local = (VM(box, UUID, "My VM", State.RUNNING) for box in (at("dev@tower"), LOCAL))
    unknown = "Host key verification failed."
    on_remote = Route("10.0.0.7", "My-VM-00000001.tower")
    assert advice_for_vm(remote, on_remote, unknown).endswith(
        "ssh keeps the key as My-VM-00000001.tower, whatever address the VM gets. Compare its key"
        " and accept it, once, in a terminal:"
        " ssh -J dev@tower -o HostName=10.0.0.7 -o HostKeyAlias=My-VM-00000001.tower My-VM"
    )
    denied = "web: Permission denied (publickey)."
    assert advice_for_vm(local, Route("10.0.0.7", "My-VM-00000001"), denied).endswith(
        "without a password: ssh -o HostName=10.0.0.7 -o HostKeyAlias=My-VM-00000001 My-VM"
    )
    assert advice_for_box(at("tower"), unknown).endswith("in a terminal: ssh tower")
    # Nothing to repair: it may just be booting.
    assert advice_for_vm(remote, on_remote, "Connection refused") == "Connection refused"


def test_a_key_is_accepted_under_horda_s_name_also_where_the_hostname_had_one():
    """That one may be another VM's, which has the same hostname: a clone of it, say."""
    vm = VM(at("tower"), UUID, "web", State.RUNNING)
    by_hostname = Route("10.0.0.7", "web-dev.local")
    advice = advice_for_vm(vm, by_hostname, "Host key verification failed.")
    assert advice.endswith("-o HostName=10.0.0.7 -o HostKeyAlias=web.tower web")
    # Logging in is tried as Horda does it, with the key that ssh knows.
    advice = advice_for_vm(vm, by_hostname, "web: Permission denied (publickey).")
    assert advice.endswith("-o HostKeyAlias=web-dev.local web")


def test_this_computer_needs_no_ssh():
    assert on_box(LOCAL, "echo hi") == ["sh", "-c", "echo hi"]


@pytest.mark.parametrize(
    ("name", "host"), [("web", "web"), ("My VM", "My-VM"), ("-oX=`id`", "oX--id-"), ("--", "vm")]
)
def test_any_vm_name_becomes_a_host_name(name, host):
    assert host_name(VM(LOCAL, UUID, name, State.OFF)) == host
