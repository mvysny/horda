"""The boxes, which are the machines that have VMs, and what each one reports about itself."""

import ipaddress
import json
import re
import shutil
from dataclasses import dataclass
from enum import Enum
from uuid import UUID
from xml.etree import ElementTree


@dataclass(frozen=True)
class Box:
    """A machine with VMs that `virsh` manages."""

    host: str | None
    """What the user added it as, which is its name in Horda: what to call it on ssh's command
    line, and a `:port` after it if they gave one; see `address`. None is the computer Horda runs
    on."""

    @property
    def name(self) -> str:
        return self.host or "This computer"

    @property
    def address(self) -> tuple[str, str | None]:
        """What ssh's command line calls the box, and the port apart, as ssh takes `tower:8500`
        for a name (R_ssh_jump). An IPv6 address, which has two colons or more, has no port."""
        assert self.host is not None
        given = _WITH_PORT.fullmatch(self.host)
        return (given[1], given[2]) if given else (self.host, None)


LOCAL = Box(None)

_WITH_PORT = re.compile(r"([^:]+):([0-9]+)")


def at(host: str) -> Box:
    """The box that `ssh <host>` reaches, or `ssh -p 8500 <host>` for `<host>:8500`. Raises
    ValueError, with a message for the user."""
    host = host.strip()
    # The host becomes part of ssh's ProxyCommand, which a shell runs: nothing special gets in.
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@:-]*", host):
        raise ValueError(f"“{host}” is not a hostname, nor a user@hostname")
    given = _WITH_PORT.fullmatch(host)
    if host.count(":") == 1 and not (given and 0 < int(given[2]) < 65536):
        raise ValueError(f"“{host}” has no port after its colon, a number from 1 to 65535")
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
  echo cores $(grep -c "^cpu[0-9]" /proc/stat)
  grep -E "^Mem(Total|Available):" /proc/meminfo
  virsh list --all --uuid --name 2>&1 | sed "s/^/vm /"
  virsh list --inactive --uuid 2>/dev/null | sed "s/^/off /"
  virsh list --state-running --uuid 2>/dev/null | sed "s/^/running /"
  echo uptime $(cat /proc/uptime)
  virsh domstats --cpu-total --list-running 2>/dev/null | sed "s/^/stats /"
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


def parse_report(box: Box, lines: list[str]) -> Report:
    """Reads the lines between `report` and `end`. Raises ValueError if the numbers aren't there."""
    numbers: dict[str, list[int]] = {}
    names: dict[str, str] = {}
    uuids: dict[str, set[str]] = {"off": set(), "running": set()}
    complaints = []
    stats = []
    uptime = 0.0
    for line in lines:
        key, _, rest = line.partition(" ")
        rest = rest.strip()
        if key in ("cpu", "cores", "MemTotal:", "MemAvailable:"):
            numbers[key] = [int(word) for word in rest.split() if word.isdigit()]
        elif key == "uptime" and rest:
            uptime = float(rest.split()[0])
        elif key == "stats":
            stats.append(rest)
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
        cores = numbers["cores"][0]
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
        vms=tuple(vms),
        problem="\n".join(complaints),
        cpu_busy=sum(cpu) - idle,
        cpu_total=sum(cpu),
        cores=cores,
        memory_used=total - available,
        memory_total=total,
        uptime=uptime,
        vm_cpu=_cpu_times(stats, names),
    )


def _cpu_times(stats: list[str], names: dict[str, str]) -> dict[str, int]:
    """Each running VM's UUID, with its CPU time, from `virsh domstats --cpu-total`, which names the
    VMs: no two on a box have one name. `names` has the name of each UUID."""
    uuids = {name: uuid for uuid, name in names.items()}
    times = {}
    uuid = None
    for line in stats:
        if line.startswith("Domain: '") and line.endswith("'"):
            uuid = uuids.get(line.removeprefix("Domain: '").removesuffix("'"))
        elif uuid is not None and (time := re.fullmatch(r"cpu\.time=(\d+)", line)):
            times[uuid] = int(time[1])
    return times


def start_command(vm: VM) -> str:
    """Starts the VM unless it runs already: the report that said it was off may be two seconds
    old, and two tabs of the same VM may each start it."""
    return f"virsh list --state-running --uuid | grep -qx {vm.uuid} || virsh start {vm.uuid}"


def shutdown_command(vm: VM) -> str:
    """Asks the VM's system to shut down, as its power button does, and doesn't wait for it: it
    takes its time, or ignores the request (`R_virsh_shutdown`). Unless the VM doesn't run, as when
    it is off already."""
    return f"! virsh list --state-running --uuid | grep -qx {vm.uuid} || virsh shutdown {vm.uuid}"


_MARK = "horda: "
"""Starts a line of `locate_command` that names the part after it; neither virsh nor ip prints
one."""

CLEAN_FILTER = "clean-traffic"
"""libvirt's filter that keeps a VM to its own MAC and to the IPs that it is given, see
R_libvirt_spoofing."""


def locate_command(vm: VM) -> str:
    """Prints the VM's addresses: those libvirt gave out, then, for a bridged VM, those seen. Then
    what `parse_network` reads: the VM's XML, the box's links, the ports of the running VMs and the
    filter of each filtered port. Ends as the list of addresses does.

    All of it is the box's word, none of it the VM's: no hostname, which the VM gives itself.
    """
    ask = f"virsh domifaddr {vm.uuid} --source"
    bindings = (
        "virsh nwfilter-binding-list | tail -n +3 | while read -r port filter; do"
        f' [ -z "$port" ] || {{ echo {_MARK}binding; virsh nwfilter-binding-dumpxml "$port"; }};'
        " done"
    )
    return (
        f"{ask} lease; {ask} arp; listed=$?; "
        f"echo {_MARK}domain; virsh dumpxml {vm.uuid} 2>/dev/null; "
        f"echo {_MARK}links; ip -j link show 2>/dev/null; "
        f"echo {_MARK}ports; virsh domstats --interface --list-running 2>/dev/null; "
        f"{{ {bindings}; }} 2>/dev/null; exit $listed"
    )


def parse_address(output: str) -> str | None:
    """The first address that another machine can connect to, if there is one yet."""
    for word in _parts(output)[0][1].split():
        try:
            address = ipaddress.ip_interface(word).ip
        except ValueError:
            continue
        if not address.is_link_local and not address.is_loopback:
            return str(address)
    return None


@dataclass(frozen=True)
class Network:
    """Whether another VM can pose as this one, on its box's word: see D_vm_keys."""

    address: str | None
    """The `IP` of the VM's `clean-traffic` filter, where its network is clean."""
    unclean: tuple[str, ...]
    """Where it isn't, what lets another VM pose as this one, such as `phone has no clean-traffic
    filter`."""


@dataclass(frozen=True)
class _Binding:
    """A port's filter."""

    owner: str
    """The name of the VM whose port it is."""
    filter: str
    ips: tuple[str, ...]


def parse_network(vm: VM, output: str) -> Network:
    """Reads what `locate_command` printed after the addresses.

    Clean means: every port of the VM's bridge has a `clean-traffic` filter with an `IP`, and no
    other port has the VM's. A bridge to the LAN has the box's NIC among its ports, with no
    filter, so a VM on one is never clean. Of a VM with more than one network, one clean is enough.
    """
    parts = _parts(output)
    domain = _xml(_part(parts, "domain"))
    if domain is None:
        return Network(None, (f"virsh doesn't describe {vm.name}",))
    interfaces = domain.findall("devices/interface")
    if not interfaces:
        return Network(None, (f"{vm.name} has no network",))
    links = _links(_part(parts, "links"))
    owners = _owners(_part(parts, "ports"))
    bindings = dict(
        found for name, text in parts if name == "binding" and (found := _binding(text))
    )
    unclean: list[str] = []
    for interface in interfaces:
        port = interface.find("target")
        source = interface.find("source")
        dev = None if port is None else port.get("dev")
        bridge = None if source is None else source.get("bridge")
        if dev is None or bridge is None:
            unclean.append(f"{vm.name} has a network that is no bridge")
            continue
        ports = [name for name, master in links if master == bridge]
        if dev not in ports:
            unclean.append(f"the box doesn't list the ports of {bridge}")
            continue
        why = [said for each in ports if (said := _unclean(each, bindings, owners))]
        own = bindings.get(dev)
        if own is not None and not why:
            address = own.ips[0]
            for each, binding in bindings.items():
                if each != dev and address in binding.ips:
                    why.append(f"{_who(each, bindings, owners)}'s filter has {vm.name}'s IP too")
            if not why:
                return Network(address, ())
        unclean += why
    return Network(None, tuple(dict.fromkeys(unclean)))


def _unclean(port: str, bindings: dict[str, _Binding], owners: dict[str, str]) -> str | None:
    """What lets the port's VM pose as another, if anything."""
    binding = bindings.get(port)
    who = _who(port, bindings, owners)
    if binding is None or binding.filter != CLEAN_FILTER:
        return f"{who} has no {CLEAN_FILTER} filter"
    if not binding.ips:
        return f"{who}'s {CLEAN_FILTER} filter has no IP"
    return None


def _who(port: str, bindings: dict[str, _Binding], owners: dict[str, str]) -> str:
    """The port's VM, or the port itself, such as a NIC, which is no VM's."""
    binding = bindings.get(port)
    return (binding and binding.owner) or owners.get(port) or f"the port {port}"


def _parts(output: str) -> list[tuple[str, str]]:
    """What `locate_command` printed, part by part, each with the name that its mark gives: the
    addresses first, named ""."""
    parts: list[tuple[str, list[str]]] = [("", [])]
    for line in output.splitlines():
        if line.startswith(_MARK):
            parts.append((line.removeprefix(_MARK), []))
        else:
            parts[-1][1].append(line)
    return [(name, "\n".join(lines)) for name, lines in parts]


def _part(parts: list[tuple[str, str]], name: str) -> str:
    return next((text for each, text in parts if each == name), "")


def _xml(text: str) -> ElementTree.Element | None:
    try:
        return ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return None


def _links(text: str) -> list[tuple[str, str]]:
    """Each port of a bridge on the box, with its bridge, from `ip -j link show`."""
    try:
        links = json.loads(text)
    except ValueError:
        return []
    if not isinstance(links, list):
        return []
    return [
        (link["ifname"], link["master"])
        for link in links
        if isinstance(link, dict)
        and isinstance(link.get("ifname"), str)
        and isinstance(link.get("master"), str)
    ]


def _owners(text: str) -> dict[str, str]:
    """The running VMs' ports, each with its VM's name, from `virsh domstats --interface`."""
    owners = {}
    name = None
    for line in text.splitlines():
        if line.startswith("Domain: '") and line.endswith("'"):
            name = line.removeprefix("Domain: '").removesuffix("'")
        elif name is not None and (port := re.fullmatch(r"\s*net\.\d+\.name=(.+)", line)):
            owners[port[1]] = name
    return owners


def _binding(text: str) -> tuple[str, _Binding] | None:
    """A port and its filter, from `virsh nwfilter-binding-dumpxml`."""
    root = _xml(text)
    port = None if root is None else root.find("portdev")
    reference = None if root is None else root.find("filterref")
    if root is None or port is None or reference is None or port.get("name") is None:
        return None
    parameters = reference.findall("parameter")
    ips = tuple(each.get("value", "") for each in parameters if each.get("name") == "IP")
    owner = root.findtext("owner/name") or ""
    return port.get("name", ""), _Binding(owner, reference.get("filter", ""), ips)
