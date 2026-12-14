"""The command lines that reach a box or a VM, through the system's own ssh and its config."""

import re
from collections.abc import Callable

from horda import boxes, process
from horda.boxes import VM, Box

_SSH = [
    "ssh",
    # Whatever ~/.ssh/config says: a taken-over VM could use a forwarded agent to log in elsewhere.
    "-a", "-x",
    # Nor a shared connection: VMs on two boxes can have the same address, and would share it.
    "-S", "none",
    # There is no terminal to ask for a password on, so fail instead of hanging.
    "-o", "BatchMode=yes",
    # Horda never decides whether a key is the right one; `advice` says how the user does.
    "-o", "StrictHostKeyChecking=yes",
    "-o", "ConnectTimeout=5",
    # Notice within 15 seconds that the other side is gone, above all after a suspend.
    "-o", "ServerAliveInterval=5",
    # Only errors: the other side's greeting could pose as one, with advice of its own.
    "-o", "LogLevel=ERROR",
]  # fmt: skip

# Port forwards from ~/.ssh/config would stay taken for as long as a box is watched.
_NO_FORWARDS = ["-o", "ClearAllForwardings=yes"]


def on_box(box: Box, command: str) -> list[str]:
    """Runs a `sh` command on a box, which may be this computer."""
    if box.host is None:
        return ["sh", "-c", command]
    return [*_SSH, *_NO_FORWARDS, "--", box.host, in_sh(command)]


def in_sh(command: str) -> str:
    """Makes a login shell hand the command to `sh`, whichever shell it is.

    The command can't have a single quote or a backslash: bash and fish read those differently.
    """
    assert "'" not in command and "\\" not in command
    return f"sh -c '{command}'"


def in_vm(vm: VM, address: str, command: str, forward: str | None = None) -> list[str]:
    """Runs a command in a VM, by its login shell, going through the box that has the VM.

    ssh is told the VM's name and, separately, its address, so a `Host` section in ~/.ssh/config
    applies to the VM by name. `forward` is what ssh's -L takes; without that port it fails.
    """
    argv = [*_SSH, *_route(vm, address)]
    if vm.box.host is not None:
        # Not ProxyJump: it doesn't pass BatchMode on, see R_ssh_jump.
        argv += ["-o", "ProxyCommand=" + " ".join([*_SSH, "-W", "'[%h]:%p'", "--", vm.box.host])]
    argv += _NO_FORWARDS if forward is None else ["-o", "ExitOnForwardFailure=yes", "-L", forward]
    return [*argv, "--", host_name(vm), command]


def _route(vm: VM, address: str) -> list[str]:
    # The key belongs to the VM, not to an address that another VM may have tomorrow, nor to a
    # name that a VM on another box may have as well.
    box = "" if vm.box.host is None else "." + vm.box.host.rpartition("@")[2]
    return ["-o", f"HostName={address}", "-o", f"HostKeyAlias={host_name(vm)}{box}"]


def host_name(vm: VM) -> str:
    """The VM's name as ssh accepts it: `My VM` is `My-VM`."""
    return re.sub(r"[^A-Za-z0-9_.-]", "-", vm.name).lstrip("-") or "vm"


def locate(vm: VM, on_address: Callable[[str], None], on_problem: Callable[[str], None]) -> None:
    """Asks the box for the VM's address, which it doesn't have until it has booted a little."""

    def answered(answer: process.Answer) -> None:
        address = boxes.parse_address(answer.output.decode(errors="replace"))
        if address is None:
            on_problem(answer.error or "it has no network address yet")
        else:
            on_address(address)

    process.ask(on_box(vm.box, boxes.address_command(vm)), answered)


def advice_for_box(box: Box, error: str) -> str:
    return error if box.host is None else _advice(error, f"ssh {box.host}")


def advice_for_vm(vm: VM, address: str, error: str) -> str:
    jump = [] if vm.box.host is None else ["-J", vm.box.host]
    return _advice(error, " ".join(["ssh", *jump, *_route(vm, address), host_name(vm)]))


def _advice(error: str, by_hand: str) -> str:
    """Adds how to repair it, if it is the ssh setup that is wrong and not the other side."""
    if "Host key verification failed" in error:
        return f"{error}\nCompare its key and accept it, once, in a terminal: {by_hand}"
    if "Permission denied" in error:
        return f"{error}\nThis has to work in a terminal without a password: {by_hand}"
    return error
