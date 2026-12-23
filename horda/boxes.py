"""The boxes, which are the machines that have VMs, and what each one reports about itself."""

import re
from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class Box:
    """A machine with VMs, which its Gateway tells of; the computer Horda runs on is one as any
    other, `localhost`."""

    host: str
    """What the user added it as, in lower case, which is its name in Horda: what to call it on
    ssh's command line, and a `:port` after it if they gave one; see `address`."""

    @property
    def name(self) -> str:
        return self.host

    @property
    def address(self) -> tuple[str, str | None]:
        """What ssh's command line calls the box, and the port apart, as ssh takes `tower:8500`
        for a name (R_ssh_jump). An IPv6 address, which has two colons or more, has no port.

        `localhost` is 127.0.0.1, which nobody has to look up: a Flatpak knows the name only if this
        computer's /etc/hosts or its DNS does (R_flatpak_localhost)."""
        given = _WITH_PORT.fullmatch(self.host)
        host, port = (given[1], given[2]) if given else (self.host, None)
        return ("127.0.0.1" if host == "localhost" else host, port)


_WITH_PORT = re.compile(r"([^:]+):([0-9]+)")


def at(host: str) -> Box:
    """The box that `ssh <host>` reaches, or `ssh -p 8500 <host>` for `<host>:8500`. In lower case,
    as ssh has it in what it says and where it looks for a key (R_ssh_known_hosts): `Tower` is
    `tower`, not another box. Raises ValueError, with a message for the user."""
    host = host.strip()
    # The host becomes part of ssh's ProxyCommand, which a shell runs: nothing special gets in.
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@:-]*", host):
        raise ValueError(f"“{host}” is not a hostname, nor a user@hostname")
    given = _WITH_PORT.fullmatch(host)
    if host.count(":") == 1 and not (given and 0 < int(given[2]) < 65536):
        raise ValueError(f"“{host}” has no port after its colon, a number from 1 to 65535")
    return Box(host.lower())


class State(Enum):
    RUNNING = "running"
    OFF = "off"
    OTHER = "paused or shutting down"


@dataclass(frozen=True)
class VM:
    """A virtual machine on a box."""

    box: Box
    uuid: str
    """Names it in commands: unlike the name, it needs no quoting in any shell."""
    name: str
    state: State

    @property
    def label(self) -> str:
        return f"{self.name} on {self.box.host}"

    @property
    def id(self) -> str:
        """Tells it from any other VM, also from a copy on another box, which keeps the UUID.

        Fit for a file name: a host has no `/` and doesn't start with a dot.
        """
        return f"{self.uuid}@{self.box.host}"


@dataclass(frozen=True)
class Report:
    """What a box said about itself at one moment."""

    vms: tuple[VM, ...]
    """By name."""
    problem: str
    """What libvirt complained about, or nothing."""
    cpu_busy: int
    """Clock ticks since the box booted, all processors together, as is `cpu_total`."""
    cpu_total: int
    cores: int
    """As Linux counts them: a core that runs two threads at once is two."""
    memory_used: int
    """In bytes, as is `memory_total`. What programs could get at once doesn't count as used."""
    memory_total: int
    uptime: float
    """Seconds since the box booted, as it asked for `vm_cpu`."""
    vm_cpu: dict[str, int]
    """By UUID, the nanoseconds of its cores that each running VM used since the VM started."""

    def cores_since(self, earlier: "Report") -> float:
        """How many of its cores the box used between two reports: 1.0 is one that was busy all
        the time, or two that were half of it."""
        total = self.cpu_total - earlier.cpu_total
        busy = self.cpu_busy - earlier.cpu_busy
        return busy / total * self.cores if total > 0 else 0.0

    def vm_cores_since(self, earlier: "Report", vm: VM) -> float | None:
        """How many of the box's cores the VM used between two reports, with what the box does for
        it. None if nobody knows, as of a VM that is off, or that started in between."""
        now, before = (report.vm_cpu.get(vm.uuid) for report in (self, earlier))
        seconds = self.uptime - earlier.uptime
        if now is None or before is None or now < before or seconds <= 0:
            return None
        return (now - before) / 1e9 / seconds
