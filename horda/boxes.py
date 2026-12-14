"""The boxes, which are the machines that have VMs, and what each one reports about itself."""

import ipaddress
import re
import shutil
from dataclasses import dataclass
from enum import Enum
from uuid import UUID


@dataclass(frozen=True)
class Box:
    """A machine with VMs that `virsh` manages."""

    host: str | None
    """What to call it on ssh's command line; None is the computer Horda runs on."""

    @property
    def name(self) -> str:
        return self.host or "This computer"


LOCAL = Box(None)


def at(host: str) -> Box:
    """The box that `ssh <host>` reaches. Raises ValueError, with a message for the user."""
    host = host.strip()
    # The host becomes part of ssh's ProxyCommand, which a shell runs: nothing special gets in.
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@:-]*", host):
        raise ValueError(f"“{host}” is not a hostname, nor a user@hostname")
    return Box(host)


def has_virsh() -> bool:
    """Whether this computer is a box itself."""
    return shutil.which("virsh") is not None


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
        return self.name if self.box.host is None else f"{self.name} on {self.box.host}"

    @property
    def id(self) -> str:
        """Tells it from any other VM, also from a copy on another box, which keeps the UUID.

        Fit for a file name: a host has no `/` and doesn't start with a dot.
        """
        return self.uuid if self.box.host is None else f"{self.uuid}@{self.box.host}"


# Prints a report every two seconds until nobody reads it: `echo` fails then, which ends the loop.
# The state comes from two more lists rather than from virsh's table, whose words are translated.
REPORT_COMMAND = """
while echo report; do
  head -n 1 /proc/stat
  grep -E "^Mem(Total|Available):" /proc/meminfo
  virsh list --all --uuid --name 2>&1 | sed "s/^/vm /"
  virsh list --inactive --uuid 2>/dev/null | sed "s/^/off /"
  virsh list --state-running --uuid 2>/dev/null | sed "s/^/running /"
  echo end
  sleep 2
done
"""


@dataclass(frozen=True)
class Report:
    """What a box said about itself at one moment."""

    vms: tuple[VM, ...]
    """By name."""
    problem: str
    """What virsh complained about, or nothing."""
    cpu_busy: int
    """Clock ticks since the box booted, all processors together, as is `cpu_total`."""
    cpu_total: int
    memory_used: int
    """In bytes, as is `memory_total`. What programs could get at once doesn't count as used."""
    memory_total: int

    def cpu_since(self, earlier: "Report") -> float:
        """The share of its processors that the box used between two reports, 0 to 1."""
        total = self.cpu_total - earlier.cpu_total
        return (self.cpu_busy - earlier.cpu_busy) / total if total > 0 else 0.0


def parse_report(box: Box, lines: list[str]) -> Report:
    """Reads the lines between `report` and `end`. Raises ValueError if the numbers aren't there."""
    numbers: dict[str, list[int]] = {}
    names: dict[str, str] = {}
    uuids: dict[str, set[str]] = {"off": set(), "running": set()}
    complaints = []
    for line in lines:
        key, _, rest = line.partition(" ")
        rest = rest.strip()
        if key in ("cpu", "MemTotal:", "MemAvailable:"):
            numbers[key] = [int(word) for word in rest.split() if word.isdigit()]
        elif key in uuids and rest:
            uuids[key].add(rest)
        elif key == "vm" and rest:
            uuid, _, name = rest.partition(" ")
            try:
                names[str(UUID(uuid))] = name
            except ValueError:
                complaints.append(rest)
    try:
        # user nice system idle iowait irq softirq steal; guest time is part of user already.
        cpu = numbers["cpu"][:8]
        idle = cpu[3] + cpu[4]
        total, available = (numbers[key][0] * 1024 for key in ("MemTotal:", "MemAvailable:"))
    except (KeyError, IndexError):
        raise ValueError("it doesn't report its CPU and memory the way Linux does") from None

    def state(uuid: str) -> State:
        if uuid in uuids["running"]:
            return State.RUNNING
        return State.OFF if uuid in uuids["off"] else State.OTHER

    vms = [VM(box, uuid, name, state(uuid)) for uuid, name in names.items()]
    vms.sort(key=lambda vm: (vm.name.casefold(), vm.uuid))
    return Report(
        tuple(vms), "\n".join(complaints), sum(cpu) - idle, sum(cpu), total - available, total
    )


def start_command(vm: VM) -> str:
    """Starts the VM unless it runs already: the report that said it was off may be two seconds
    old, and two tabs of the same VM may each start it."""
    return f"virsh list --state-running --uuid | grep -qx {vm.uuid} || virsh start {vm.uuid}"


def shutdown_command(vm: VM) -> str:
    """Asks the VM's system to shut down, as its power button does, and doesn't wait for it: it
    takes its time, or ignores the request (`R_virsh_shutdown`). Unless the VM doesn't run, as when
    it is off already."""
    return f"! virsh list --state-running --uuid | grep -qx {vm.uuid} || virsh shutdown {vm.uuid}"


def locate_command(vm: VM) -> str:
    """Prints the VM's addresses: those libvirt gave out, then, for a bridged VM, those seen. Then
    a line `name` and the hostname that the VM's guest agent gives, if it answers in time.

    The VM's own words come last, where they can't pass for an address. Ends as the last list does.
    """
    ask = f"virsh domifaddr {vm.uuid} --source"
    agent = f"timeout 5 virsh domhostname {vm.uuid} --source agent 2>/dev/null"
    return f"{ask} lease; {ask} arp; listed=$?; echo name; {agent}; exit $listed"


def parse_address(output: str) -> str | None:
    """The first address that another machine can connect to, if there is one yet."""
    for word in _split(output)[0].split():
        try:
            address = ipaddress.ip_interface(word).ip
        except ValueError:
            continue
        if not address.is_link_local and not address.is_loopback:
            return str(address)
    return None


# Labels of letters, digits and hyphens, joined by dots, as RFC 1123 has them.
_HOSTNAME = re.compile(r"(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))*")


def parse_hostname(output: str) -> str | None:
    """The hostname that the VM gave, in lower case as ssh keeps names, if it is one.

    It is the VM's word: anything but letters, digits, hyphens and dots is no hostname.
    """
    name = _split(output)[1].strip().lower()
    return name if len(name) <= 253 and _HOSTNAME.fullmatch(name) else None


def _split(output: str) -> tuple[str, str]:
    """What virsh listed, and what the VM said after the first line `name`, which is Horda's."""
    lines = output.splitlines()
    if "name" not in lines:
        return output, ""
    at = lines.index("name")
    return "\n".join(lines[:at]), "\n".join(lines[at + 1 :])
