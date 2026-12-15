"""The command lines that reach a box or a VM, through the system's own ssh and its config."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from horda import boxes, process
from horda.boxes import VM, Box

_SSH = [
    "ssh",
    # Whatever ~/.ssh/config says: a taken-over VM could use a forwarded agent to log in elsewhere.
    "-a", "-x",
    # Nor a command of its own in the place of Horda's, or of the login shell.
    "-o", "RemoteCommand=none",
    # Fail instead of asking for a password: mostly there is no terminal to ask on, and where there
    # is one, the other connections to the VM would fail all the same.
    "-o", "BatchMode=yes",
    "-o", "ConnectTimeout=5",
    # Notice within 15 seconds that the other side is gone, above all after a suspend.
    "-o", "ServerAliveInterval=5",
    # Only errors: the other side's greeting could pose as one, with advice of its own.
    "-o", "LogLevel=ERROR",
    # Nor ssh's own commands after a ~ that starts a line, in a terminal: in text pasted from the VM
    # they would be the VM's, ~. ends the connection, and ~C! runs a command here (R_ssh_escape).
    "-o", "EscapeChar=none",
    "-o", "PermitLocalCommand=no",
]  # fmt: skip

# Who reaches a box has to know its key: whatever the box says about its VMs is worth what that
# check is worth. ssh keeps the first value of an option, so the VM's below never share a list with
# these: they would make the box's key unchecked if they came first. See D_vm_keys.
_BOX_KEY = ["-o", "StrictHostKeyChecking=yes"]

# A VM's key is never checked, against no file: one that the user's files have for the name would
# have ssh warn at each connection, into terminals too (R_ssh_forward). See D_vm_keys.
_ANY_KEY = [
    "-o", "StrictHostKeyChecking=no",
    "-o", "UserKnownHostsFile=/dev/null",
    "-o", "GlobalKnownHostsFile=/dev/null",
    "-o", "KnownHostsCommand=none",
]  # fmt: skip

FAILED = 255
"""ssh's exit status when it fails itself, or loses the connection; any other is the command's."""

# Nor a terminal, whatever ~/.ssh/config says, as it would end each line with a carriage return.
_NO_TERMINAL = "-T"

# Nor a shared connection: VMs on two boxes can have the same address, and would share it.
_ALONE = ["-S", "none"]

# Port forwards from ~/.ssh/config would stay taken for as long as a box is watched, and one whose
# port is taken would end the connection. Horda's own goes through `forward`, see D_own_forward.
_NO_FORWARDS = ["-o", "ClearAllForwardings=yes"]


@dataclass(frozen=True)
class Route:
    """Where `locate` found a VM."""

    address: str


def on_box(box: Box, command: str) -> list[str]:
    """Runs a `sh` command on a box, which may be this computer."""
    if box.host is None:
        return ["sh", "-c", command]
    return [*_SSH, *_BOX_KEY, _NO_TERMINAL, *_ALONE, *_NO_FORWARDS, "--", box.host, in_sh(command)]


def in_sh(command: str) -> str:
    """Makes a login shell hand the command to `sh`, whichever shell it is.

    The command can't have a single quote or a backslash: bash and fish read those differently.
    """
    assert "'" not in command and "\\" not in command
    return f"sh -c '{command}'"


def in_vm(vm: VM, route: Route, command: str, control: str | None = None) -> list[str]:
    """Runs a command in a VM, by its login shell, going through the box that has the VM.

    ssh is told the VM's name and, separately, its address, so a `Host` section in ~/.ssh/config
    applies to the VM by name. With a `control` socket, `forward` can add a port to the connection.
    """
    return [*_to_vm(vm, route, control), _NO_TERMINAL, "--", host_name(vm), command]


def login(vm: VM, route: Route, command: str) -> list[str]:
    """Logs in to a VM for a terminal to run, as `ssh -t web` does: `command`, for `sh`, has the
    terminal, and ends by starting the login shell, see `shell.start`. sh takes the place of the
    login shell that runs it."""
    return [*_to_vm(vm, route, None), "-t", "--", host_name(vm), "exec " + in_sh(command)]


def _to_vm(vm: VM, route: Route, control: str | None) -> list[str]:
    shared = _ALONE if control is None else ["-M", "-S", control]
    argv = [*_SSH, *_ANY_KEY, *shared, "-o", f"HostName={route.address}"]
    if vm.box.host is not None:
        # Not ProxyJump: it doesn't pass BatchMode on, see R_ssh_jump.
        proxy = [*_SSH, *_BOX_KEY, _NO_TERMINAL, *_ALONE, "-W", "'[%h]:%p'", "--", vm.box.host]
        argv += ["-o", "ProxyCommand=" + " ".join(proxy)]
    return [*argv, *_NO_FORWARDS]


def forward(control: str, port: str) -> list[str]:
    """Adds what ssh's -L takes to the connection of `in_vm` with this control socket. Fails if
    the port is taken; without a config, as the connection has one already."""
    return ["ssh", "-F", "none", "-S", control, "-O", "forward", "-L", port, "--", "horda"]


def host_name(vm: VM) -> str:
    """The VM's name as ssh accepts it: `My VM` is `My-VM`."""
    return re.sub(r"[^A-Za-z0-9_.-]", "-", vm.name).lstrip("-") or "vm"


def locate(
    vm: VM,
    only_clean: bool,
    on_route: Callable[[Route], None],
    on_problem: Callable[[str], None],
) -> None:
    """Asks the box for the VM's address, which it doesn't have until it has booted a little.

    Where the VM's network is clean, the address is its filter's, not its lease's, which another
    VM may have forged; elsewhere, unless `only_clean`, the lease's. See D_vm_keys.
    """

    def answered(answer: process.Answer) -> None:
        printed = answer.output.decode(errors="replace")
        address = boxes.parse_address(printed)
        if address is None:
            on_problem(answer.error or "it has no network address yet")
            return
        network = boxes.parse_network(vm, printed)
        if network.address is not None:
            on_route(Route(network.address))
        elif only_clean:
            on_problem(refusal(network))
        else:
            on_route(Route(address))

    process.ask(on_box(vm.box, boxes.locate_command(vm)), answered)


def refusal(network: boxes.Network) -> str:
    """Why Horda doesn't connect to a VM whose network isn't clean, and how the user changes
    that."""
    return (
        f"Horda doesn't connect, as another VM could pose as it: {'; '.join(network.unclean)}."
        f" virtui's health check gives every VM a {boxes.CLEAN_FILTER} filter with an IP;"
        " or the preferences let Horda connect all the same"
    )


def advice_for_box(box: Box, error: str) -> str:
    if box.host is None:
        return error
    return _advice(error, f"ssh {box.host}", f"ssh {box.host}")


def advice_for_vm(vm: VM, route: Route, error: str) -> str:
    """A key that ssh refused is the box's, as a VM's is never checked; and none is kept for the
    VM by hand either."""
    by_hand = ["ssh", *([] if vm.box.host is None else ["-J", vm.box.host])]
    by_hand += ["-o", f"HostName={route.address}", "-o", "StrictHostKeyChecking=no"]
    by_hand += ["-o", "UserKnownHostsFile=/dev/null", host_name(vm)]
    return _advice(error, vm.box.host and f"ssh {vm.box.host}", " ".join(by_hand))


def _advice(error: str, accept: str | None, log_in: str) -> str:
    """Adds how to repair it, if it is the ssh setup that is wrong and not the other side."""
    if "Host key verification failed" in error and accept:
        return f"{error}\nCompare its key and accept it, once, in a terminal: {accept}"
    if "Permission denied" in error:
        return f"{error}\nThis has to work in a terminal without a password: {log_in}"
    return error
