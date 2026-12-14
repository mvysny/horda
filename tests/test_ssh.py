"""The command lines, read back by the real ssh: `ssh -G` says what it would do with them."""

import shutil
import subprocess

import pytest

from horda.boxes import LOCAL, VM, State, at
from horda.ssh import advice_for_box, advice_for_vm, host_name, in_vm, on_box

UUID = "00000000-0000-0000-0000-000000000001"

needs_ssh = pytest.mark.skipif(shutil.which("ssh") is None, reason="no ssh here")


def understood(argv: list[str]) -> dict[str, str]:
    output = subprocess.run(["ssh", "-G", *argv[1:]], capture_output=True, text=True, check=True)
    return dict(line.split(" ", 1) for line in output.stdout.splitlines() if " " in line)


@needs_ssh
def test_a_vm_on_another_box_is_reached_through_it():
    options = understood(in_vm(VM(at("dev@tower"), UUID, "web", State.RUNNING), "10.0.0.7", "ls"))
    assert options["host"] == "web"
    assert options["hostname"] == "10.0.0.7"
    assert options["hostkeyalias"] == "web.tower"
    assert options["proxycommand"].endswith("-W '[%h]:%p' -- dev@tower")


@needs_ssh
@pytest.mark.parametrize("box", [LOCAL, at("tower")])
def test_a_vm_gets_nothing_to_reach_out_with(box):
    options = understood(in_vm(VM(box, UUID, "web", State.RUNNING), "10.0.0.7", "ls"))
    assert options["forwardagent"] == options["forwardx11"] == "no"
    assert options["clearallforwardings"] == options["batchmode"] == "yes"


@needs_ssh
@pytest.mark.parametrize("box", [LOCAL, at("tower")])
def test_an_unknown_key_is_refused_everywhere(box):
    argv = in_vm(VM(box, UUID, "web", State.RUNNING), "10.0.0.7", "ls", "127.0.0.1:20001:x:80")
    options = understood(argv)
    assert options["stricthostkeychecking"] == "true"
    if box is not LOCAL:
        assert "StrictHostKeyChecking=yes" in options["proxycommand"]


def test_says_how_to_repair_the_ssh_setup():
    remote, local = (VM(box, UUID, "My VM", State.RUNNING) for box in (at("dev@tower"), LOCAL))
    unknown = "Host key verification failed."
    assert advice_for_vm(remote, "10.0.0.7", unknown).endswith(
        "ssh -J dev@tower -o HostName=10.0.0.7 -o HostKeyAlias=My-VM.tower My-VM"
    )
    assert advice_for_vm(local, "10.0.0.7", "web: Permission denied (publickey).").endswith(
        "without a password: ssh -o HostName=10.0.0.7 -o HostKeyAlias=My-VM My-VM"
    )
    assert advice_for_box(at("tower"), unknown).endswith("in a terminal: ssh tower")
    # Nothing to repair: it may just be booting.
    assert advice_for_vm(remote, "10.0.0.7", "Connection refused") == "Connection refused"


def test_this_computer_needs_no_ssh():
    assert on_box(LOCAL, "echo hi") == ["sh", "-c", "echo hi"]


@pytest.mark.parametrize(
    ("name", "host"), [("web", "web"), ("My VM", "My-VM"), ("-oX=`id`", "oX--id-"), ("--", "vm")]
)
def test_any_vm_name_becomes_a_host_name(name, host):
    assert host_name(VM(LOCAL, UUID, name, State.OFF)) == host
