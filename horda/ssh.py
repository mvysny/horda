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
    # Horda never decides whether a key is the right one; `advice` says how the user does.
    "-o", "StrictHostKeyChecking=yes",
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
    """Where `locate` found a VM, and the name that ssh is to check the VM's key under."""

    address: str
    key_name: str
    """`own_key_name`, or the VM's hostname with `.local` if ssh knows a key under that name and
    not under Horda's own: see D_key_by_hostname."""


def on_box(box: Box, command: str) -> list[str]:
    """Runs a `sh` command on a box, which may be this computer."""
    if box.host is None:
        return ["sh", "-c", command]
    return [*_SSH, _NO_TERMINAL, *_ALONE, *_NO_FORWARDS, "--", box.host, in_sh(command)]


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
    argv = [*_SSH, *(_ALONE if control is None else ["-M", "-S", control]), *_route(route)]
    if vm.box.host is not None:
        # Not ProxyJump: it doesn't pass BatchMode on, see R_ssh_jump.
        proxy = [*_SSH, _NO_TERMINAL, *_ALONE, "-W", "'[%h]:%p'", "--", vm.box.host]
        argv += ["-o", "ProxyCommand=" + " ".join(proxy)]
    return [*argv, *_NO_FORWARDS]


def forward(control: str, port: str) -> list[str]:
    """Adds what ssh's -L takes to the connection of `in_vm` with this control socket. Fails if
    the port is taken; without a config, as the connection has one already."""
    return ["ssh", "-F", "none", "-S", control, "-O", "forward", "-L", port, "--", "horda"]


def _route(route: Route) -> list[str]:
    return ["-o", f"HostName={route.address}", "-o", f"HostKeyAlias={route.key_name}"]


def host_name(vm: VM) -> str:
    """The VM's name as ssh accepts it: `My VM` is `My-VM`."""
    return re.sub(r"[^A-Za-z0-9_.-]", "-", vm.name).lstrip("-") or "vm"


def own_key_name(vm: VM) -> str:
    """What ssh keeps the VM's key under when the user accepts it through Horda: the VM's name and
    its box's. The key belongs to the VM, not to an address that another VM may have tomorrow, nor
    to a name that a VM on another box may have as well.

    Part of the UUID too if the name had to be changed: `web 1` and `web-1` would both be `web-1`,
    and ssh would refuse the key of the other one.
    """
    name = host_name(vm)
    if name != vm.name:
        name = f"{name}-{vm.uuid[-8:]}"
    return name if vm.box.host is None else f"{name}.{vm.box.host.rpartition('@')[2]}"


# Prints the first of the names after the host that ssh knows a key under, in the files that
# ~/.ssh/config gives that host. The names are arguments, never part of the script.
_KNOWN_COMMAND = (
    'files=$(ssh -G -- "$1" 2>/dev/null | sed -n "s/^[a-z]*knownhostsfile //p"); shift; '
    "for name; do for file in $files; do "
    'if [ -f "$file" ] && ssh-keygen -F "$name" -f "$file" >/dev/null 2>&1; then '
    'echo "$name"; exit; fi; done; done'
)


def locate(vm: VM, on_route: Callable[[Route], None], on_problem: Callable[[str], None]) -> None:
    """Asks the box for the VM's address, which it doesn't have until it has booted a little, and
    for the VM's hostname, under which ssh may know its key already: see D_key_by_hostname."""

    def answered(answer: process.Answer) -> None:
        printed = answer.output.decode(errors="replace")
        address = boxes.parse_address(printed)
        if address is None:
            on_problem(answer.error or "it has no network address yet")
            return
        own = own_key_name(vm)
        hostname = boxes.parse_hostname(printed)
        if hostname is None:
            on_route(Route(address, own))
            return
        local = hostname if hostname.endswith(".local") else f"{hostname}.local"

        def checked(known: process.Answer) -> None:
            first = known.output.decode(errors="replace").strip()
            on_route(Route(address, local if first == local else own))

        # Horda's own name first: a clone has another VM's hostname, and maybe a key of its own.
        argv = ["sh", "-c", _KNOWN_COMMAND, "sh", host_name(vm), own.lower(), local]
        process.ask(argv, checked)

    process.ask(on_box(vm.box, boxes.locate_command(vm)), answered)


def advice_for_box(box: Box, error: str) -> str:
    if box.host is None:
        return error
    return _advice(error, f"ssh {box.host}", f"ssh {box.host}")


def advice_for_vm(vm: VM, route: Route, error: str) -> str:
    """A key is accepted under Horda's own name: one known under the VM's hostname that the VM
    doesn't show may belong to another VM with that hostname."""
    jump = [] if vm.box.host is None else ["-J", vm.box.host]

    def by_hand(key_name: str) -> str:
        return " ".join(["ssh", *jump, *_route(Route(route.address, key_name)), host_name(vm)])

    own = own_key_name(vm)
    why = f"ssh keeps the key as {own}, whatever address the VM gets. "
    return _advice(error, by_hand(own), by_hand(route.key_name), why)


def _advice(error: str, accept: str, log_in: str, why: str = "") -> str:
    """Adds how to repair it, if it is the ssh setup that is wrong and not the other side."""
    if "Host key verification failed" in error:
        return f"{error}\n{why}Compare its key and accept it, once, in a terminal: {accept}"
    if "Permission denied" in error:
        return f"{error}\nThis has to work in a terminal without a password: {log_in}"
    return error
