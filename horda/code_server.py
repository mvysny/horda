"""The code-server in a VM: where it listens, its password, a way to it, the apps whose pages it
passes on, and the ports of Horda's for it and for them (horda.apps forwards those)."""

import hashlib
import ipaddress
import os
import posixpath
import re
import socket
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field
from urllib.parse import parse_qs, quote, urlsplit

import yaml

from horda.folders import Folder
from horda.hosts import VM
from horda.server import Server
from horda.way import Way

CONFIG = "~/.config/code-server/config.yaml"
SETTINGS_COMMAND = f"echo $HOME; cat {CONFIG}"
RESTART_COMMAND = "sudo systemctl restart code-server@$USER"
"""For the user, in a terminal of the VM: with it, code-server takes what config.yaml says now."""
CROWDED_PORT = 8080
"""Where code-server listens unless the user changes it, and many web apps too."""


@dataclass(frozen=True)
class Settings:
    """What a VM's config.yaml says. Checked, because it comes from the VM."""

    home: str
    host: str
    """Where code-server is reached from inside the VM, with brackets if it is IPv6."""
    port: int
    password: str | None = field(repr=False)
    """None if there is none, or if only its hash is in the file; then code-server's page asks."""
    exposed: str | None
    """The address it listens on, if other machines may reach that, such as 0.0.0.0; None at
    localhost. See D_exposed_code_server."""


def parse_settings(output: bytes) -> Settings:
    """Reads what SETTINGS_COMMAND printed. Raises ValueError, with a message for the user."""
    home, _, text = output.decode(errors="replace").partition("\n")
    if not home.startswith("/"):
        raise ValueError(f"the home folder can't be {home!r}")
    try:
        # BaseLoader makes everything a text, so a password like 0123 stays what it is.
        values = yaml.load(text, Loader=yaml.BaseLoader)
    except (yaml.YAMLError, RecursionError):
        values = None  # and no details, as they would quote the line with the password
    if not isinstance(values, dict):
        raise ValueError(f"{CONFIG} is not a list of settings")
    if "socket" in values:
        raise ValueError(f"{CONFIG} has a socket; Horda needs a bind-addr")
    if values.get("cert", "false") != "false":
        raise ValueError(f"{CONFIG} has a cert; set it to false, as ssh encrypts already")
    try:
        # Before any of them becomes a text: a list that refers to another one several times, and
        # that one to the next, would take for ever.
        if not all(isinstance(values.get(name, ""), str) for name in ("bind-addr", "host", "port")):
            raise ValueError
        address = urlsplit(f"//{values.get('bind-addr', 'localhost:8080')}")
        host = values.get("host", address.hostname)
        if host is None:
            raise ValueError
        port = int(values.get("port", address.port or 80))
        if not 0 < port < 65536:
            raise ValueError
        exposed = None
        if host != "localhost":
            ip = ipaddress.ip_address(host)
            if not ip.is_loopback:
                exposed = str(ip)
            if ip.is_unspecified:  # it listens on every address, so on this one too
                ip = ipaddress.ip_address("127.0.0.1" if ip.version == 4 else "::1")
            host = str(ip) if ip.version == 4 else f"[{ip}]"
    except (TypeError, ValueError):
        raise ValueError(f"{CONFIG} has a bind-addr that is no address and port") from None
    password = values.get("password")
    if values.get("auth") == "none" or "hashed-password" in values or not isinstance(password, str):
        password = None
    return Settings(home, host, port, password, exposed)


def advice_for(vm: VM, settings: Settings) -> str | None:
    """What the user should change in the VM's config.yaml, why and how, in one text, as it takes
    one restart; None if nothing. See D_exposed_code_server and D_code_server_port."""
    listens, changes = [], []
    if settings.exposed is not None:
        listens.append(f"on {settings.exposed}, so other VMs may reach it too")
        changes.append("its address to 127.0.0.1")
    if settings.port == CROWDED_PORT:
        listens.append(f"on port {CROWDED_PORT}, which many web apps want too")
        changes.append("its port to another, such as 5000")
    if not changes:
        return None
    return (
        f"code-server in {vm.label} listens {', and '.join(listens)}."
        f" Set {' and '.join(changes)} in {CONFIG} there: Horda reaches it all the same."
        " Then restart it in a terminal there, which ends what runs in code-server's own"
        f" terminals:\n{RESTART_COMMAND}"
    )


FIRST_PORT = 20000
PORTS = 12000
"""How many ports Horda gives out, from FIRST_PORT: all below those that Linux hands out."""


FIRST_APP_PORT = 10000
APP_PORTS = 10000
"""How many ports Horda gives out to apps in the VMs, from FIRST_APP_PORT: below the VMs' own, so
that neither takes the other's. See D_app_ports."""


def _ports(name: str, first: int, count: int) -> Iterator[int]:
    """All `count` ports from `first` on, from one that `name` picks, the same one each time."""
    start = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8]) % count
    return (first + (start + i) % count for i in range(count))


def local_port(vm: VM, taken: Collection[int] = ()) -> int:
    """A port on the client machine for the VM, the same one for the same VM unless another VM has
    it already; then the next free one. Window keeps it once given.

    The page keeps its layout and its open files under its address, and the port is part of that.
    """
    for port in _ports(vm.id, FIRST_PORT, PORTS):
        if port not in taken:
            return port
    raise ValueError(f"all of Horda's {PORTS} ports are taken")


def app_port(vm: VM, port: int, free: Callable[[int], bool]) -> int:
    """A port on the client machine for the app at `port` in the VM: the same one each time, so the
    browser keeps what the app stores under its address, unless it isn't `free`; then the next free
    one. Never the app's own port, see D_app_ports."""
    for here in _ports(f"{vm.id} {port}", FIRST_APP_PORT, APP_PORTS):
        if free(here):
            return here
    raise ValueError(f"all of Horda's {APP_PORTS} ports for apps are taken")


def can_listen(port: int) -> bool:
    """Whether a program could listen on the client machine's `port` now."""
    try:
        with socket.create_server(("127.0.0.1", port)):
            return True
    except OSError:
        return False


_PASSED_ON = re.compile(r"/(abs)?proxy/([0-9]{1,5})(/.*)?")
"""The path at which code-server passes an app's page on: `/proxy/<port>/` takes its own part of
the path away before the app gets it, `/absproxy/<port>/` leaves it. See R_code_server_proxy."""


class CodeServer:
    """A VM's code-server, at the port `port` of the client machine, see `server`. Which app's page
    it passes on at an address, `app_at`; horda.apps opens it, see D_app_ports."""

    def __init__(self, way: Way, port: int) -> None:
        self.port = port
        self.server = Server(way, SETTINGS_COMMAND, parse_settings, lambda _: port)
        """The way to it, and what config.yaml says."""

    @property
    def settings(self) -> Settings | None:
        """There once the server was connected."""
        return self.server.settings

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def query(self, folder: Folder) -> str:
        """The part of the address that makes code-server open a folder, whose name need not be
        UTF-8, see `shell.create`."""
        assert self.settings is not None
        return "?folder=" + quote(os.fsencode(f"{self.settings.home}/{folder.path}"))

    def folder_at(self, address: str) -> str | None:
        """The folder that code-server's page opens at this address, as a Folder's `path`:
        below the home, "" for the home itself, from the root outside it. None for an address of
        any other program, VM or page, such as `/proxy/`, and for one without a folder, such as a
        workspace's file's. The address comes from the VM, as the page does."""
        url = urlsplit(address)
        page = f"{url.scheme}://{url.netloc}{url.path}"
        if self.settings is None or page != f"{self.origin}/":
            return None
        shown = parse_qs(url.query).get("folder", [""])[0]
        if not shown.startswith("/"):
            return None
        # Without doubled slashes, which `query` makes after a home that ends with one.
        shown, home = posixpath.normpath(shown), posixpath.normpath(self.settings.home).rstrip("/")
        return "" if shown == home else shown.removeprefix(f"{home}/")

    def app_at(self, address: str) -> tuple[int, str] | None:
        """The port in the VM of the app whose page code-server passes on at this address, and the
        rest of the address as the app gets it, from its path on. None for any other address, also
        another VM's code-server's. The address comes from the VM, as the page does."""
        url = urlsplit(address)
        passed_on = _PASSED_ON.fullmatch(url.path)
        if f"{url.scheme}://{url.netloc}" != self.origin or passed_on is None:
            return None
        port = int(passed_on[2])
        if not 0 < port < 65536:
            return None
        rest = url.path if passed_on[1] else passed_on[3] or "/"
        if url.query:
            rest += f"?{url.query}"
        if url.fragment:
            rest += f"#{url.fragment}"
        return port, rest
