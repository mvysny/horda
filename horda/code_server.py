"""The code-server in a VM: where it listens, its password, and a way to it and to its apps."""

import hashlib
import ipaddress
import os
import posixpath
import re
import socket
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import TypeVar
from urllib.parse import parse_qs, quote, urlsplit

import yaml
from gi.repository import GLib

from horda import process, ssh, tunnel
from horda.boxes import VM
from horda.folders import Folder
from horda.guard import Guard

RETRY_SECONDS = 3

T = TypeVar("T")

CONFIG = "~/.config/code-server/config.yaml"
SETTINGS_COMMAND = f"echo $HOME; cat {CONFIG}"
# A real config.yaml has a few lines. YAML is read on GTK's main loop, so not much more than that.
MOST_SETTINGS = 65536


@dataclass(frozen=True)
class Settings:
    """What a VM's config.yaml says. Checked, because it comes from the VM."""

    home: str
    host: str
    """Where code-server is reached from inside the VM, with brackets if it is IPv6."""
    port: int
    password: str | None = field(repr=False)
    """None if there is none, or if only its hash is in the file; then code-server's page asks."""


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
        if host != "localhost":
            ip = ipaddress.ip_address(host)
            if ip.is_unspecified:  # it listens on every address, so on this one too
                ip = ipaddress.ip_address("127.0.0.1" if ip.version == 4 else "::1")
            host = str(ip) if ip.version == 4 else f"[{ip}]"
    except (TypeError, ValueError):
        raise ValueError(f"{CONFIG} has a bind-addr that is no address and port") from None
    password = values.get("password")
    if values.get("auth") == "none" or "hashed-password" in values or not isinstance(password, str):
        password = None
    return Settings(home, host, port, password)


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
    """A port on this computer for the VM, the same one for the same VM unless another VM has it
    already; then the next free one. Window keeps it once given.

    The page keeps its layout and its open files under its address, and the port is part of that.
    """
    for port in _ports(vm.id, FIRST_PORT, PORTS):
        if port not in taken:
            return port
    raise ValueError(f"all of Horda's {PORTS} ports are taken")


def app_port(vm: VM, port: int, free: Callable[[int], bool]) -> int:
    """A port on this computer for the app at `port` in the VM: the same one each time, so the
    browser keeps what the app stores under its address, unless it isn't `free`; then the next free
    one. Never the app's own port, see D_app_ports."""
    for here in _ports(f"{vm.id} {port}", FIRST_APP_PORT, APP_PORTS):
        if free(here):
            return here
    raise ValueError(f"all of Horda's {APP_PORTS} ports for apps are taken")


def can_listen(port: int) -> bool:
    """Whether a program could listen on this computer's `port` now."""
    try:
        with socket.create_server(("127.0.0.1", port)):
            return True
    except OSError:
        return False


_PASSED_ON = re.compile(r"/(abs)?proxy/([0-9]{1,5})(/.*)?")
"""The path at which code-server passes an app's page on: `/proxy/<port>/` takes its own part of
the path away before the app gets it, `/absproxy/<port>/` leaves it. See R_code_server_proxy."""


@dataclass(frozen=True)
class _App:
    """The forward of an app's port in the VM to one on this computer."""

    here: int
    """The port on this computer."""
    stop: Callable[[], None]
    ready: bool = False
    """Whether ssh has the port yet."""


class CodeServer:
    """The way to a VM's code-server: an ssh that forwards `port`, for as long as anybody listens.
    And to the apps whose pages it passes on, each through an ssh of its own; see D_app_ports.

    Connects again by itself. Horda doesn't start code-server; it is a service in the VM.
    """

    def __init__(self, vm: VM, port: int, guard: Guard) -> None:
        self.vm = vm
        self.port = port
        self._guard = guard
        self.settings: Settings | None = None
        """There once `connected` was true."""
        self.connected = False
        self.problem: str | None = None
        """Why there is no connection, if it was tried."""
        self._listeners: list[Callable[[], None]] = []
        self._attempt = 0
        self._stop: Callable[[], None] | None = None
        self._retry = 0
        self._route: ssh.Route | None = None
        self._apps: dict[int, _App] = {}
        """The apps' forwards, by the app's port in the VM."""
        self._fresh = False
        """Whether `settings` were read for this connection and nobody used them yet."""
        # This user's only, and short: a socket's path has room for about a hundred bytes.
        digest = hashlib.sha256(vm.id.encode()).hexdigest()[:16]
        self._control = Path(GLib.get_user_runtime_dir(), "horda", f"{os.getpid()}-{digest}")

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def query(self, folder: Folder) -> str:
        """The part of the address that makes code-server open a folder."""
        assert self.settings is not None
        return "?folder=" + quote(f"{self.settings.home}/{folder.path}")

    def folder_at(self, address: str) -> str | None:
        """The folder that code-server's page opens at this address, as a TerminalTab's `folder`:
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

    def forward_app(
        self, port: int, on_open: Callable[[str], None], on_problem: Callable[[str], None]
    ) -> None:
        """Forwards the VM's `port`, where an app is, to a port of this computer, and calls back
        with the address the app is at here: once ssh has the port, at once if it has it already.
        Asked again while ssh connects, it does nothing more. Lasts until the VM's last tab closes
        or its ssh ends; see D_app_ports."""
        app = self._apps.get(port)
        if app is not None:
            if app.ready:
                on_open(f"http://127.0.0.1:{app.here}")
            return
        if not self.connected or self._route is None:
            on_problem(f"the connection to {self.vm.label} ended")
            return
        control = self._control.with_name(f"{self._control.name}-{port}")
        ready = partial(self._app_ready, port, on_open)
        ended = partial(self._app_ended, port, on_problem)
        try:
            here = app_port(self.vm, port, can_listen)
            stop = tunnel.dig(
                self.vm, self._route, control, here, f"localhost:{port}", ready, ended
            )
        except (ValueError, OSError) as e:
            on_problem(str(e))
            return
        self._apps[port] = _App(here, stop)

    def _app_ready(self, port: int, on_open: Callable[[str], None], here: int) -> None:
        self._apps[port] = replace(self._apps[port], ready=True)
        on_open(f"http://127.0.0.1:{here}")

    def _app_ended(self, port: int, on_problem: Callable[[str], None], reason: str) -> None:
        """Only the first link waits for it; the browser shows a forward that ended later."""
        if not self._apps.pop(port).ready:
            on_problem(reason)

    def listen(self, on_change: Callable[[], None]) -> Callable[[], None]:
        """Connects, and calls back when `connected` or `problem` changed. Returns what ends it."""
        self._listeners.append(on_change)
        if len(self._listeners) == 1:
            self._connect()

        def stop() -> None:
            self._listeners.remove(on_change)
            if not self._listeners:
                self._disconnect()

        return stop

    def read_settings(self, on_read: Callable[[Settings], None]) -> None:
        """Calls back with what config.yaml says now: the user may have changed it since Horda
        connected. Only while connected, and not at all if the connection ends first.

        If code-server listens elsewhere now, connects anew instead, and the listeners hear of it.
        If the VM doesn't answer, what config.yaml said when Horda connected is used.
        """
        assert self.connected and self.settings is not None
        if self._fresh:
            self._fresh = False
            on_read(self.settings)
            return
        assert self._route is not None
        command = ssh.in_vm(self.vm, self._route, SETTINGS_COMMAND)
        on_answer = self._unless_stopped(partial(self._read_again, on_read))
        process.ask(command, on_answer, most=MOST_SETTINGS)

    def _read_again(self, on_read: Callable[[Settings], None], answer: process.Answer) -> None:
        assert self.settings is not None
        try:
            settings = self.settings if answer.error else parse_settings(answer.output)
        except ValueError:
            # Broken since then, maybe while the user edits it; code-server read it before that.
            settings = self.settings
        if (settings.host, settings.port) != (self.settings.host, self.settings.port):
            # The port leads to where code-server was.
            self._disconnect()
            self._tell()
            if self._listeners:
                self._connect()
            return
        self.settings = settings
        on_read(settings)

    def _connect(self) -> None:
        self._attempt += 1
        located, lost = self._unless_stopped(self._located), self._unless_stopped(self._lost)
        ssh.locate(self.vm, self._guard.only_clean, located, lost)

    def _unless_stopped(self, callback: Callable[[T], None]) -> Callable[[T], None]:
        """Drops the answer if nobody waits for this attempt any more."""
        attempt = self._attempt

        def call(answer: T) -> None:
            if attempt == self._attempt:
                callback(answer)

        return call

    def _located(self, route: ssh.Route) -> None:
        command = ssh.in_vm(self.vm, route, SETTINGS_COMMAND)
        on_answer = self._unless_stopped(partial(self._got_settings, route))
        process.ask(command, on_answer, most=MOST_SETTINGS)

    def _got_settings(self, route: ssh.Route, answer: process.Answer) -> None:
        if answer.error is not None:
            self._lost(ssh.advice_for_vm(self.vm, route, answer.error))
            return
        try:
            self.settings = parse_settings(answer.output)
            target = f"{self.settings.host}:{self.settings.port}"
            self._stop = tunnel.dig(
                self.vm, route, self._control, self.port, target,
                self._unless_stopped(self._forwarded), self._unless_stopped(self._lost),
            )  # fmt: skip
        except (ValueError, OSError) as e:
            self._lost(str(e))
            return
        self._route, self._fresh = route, True

    def _forwarded(self, port: int) -> None:
        self.connected, self.problem = True, None
        self._tell()

    def _lost(self, reason: str) -> None:
        self._attempt += 1  # what this attempt still has on its way is dropped
        self._stop = None
        self.connected, self.problem = False, reason or "the connection ended"

        def again() -> bool:
            self._retry = 0
            self._connect()
            return False  # once

        self._retry = GLib.timeout_add_seconds(RETRY_SECONDS, again)
        self._tell()

    def _disconnect(self) -> None:
        self._attempt += 1
        self.connected, self.problem = False, None
        if self._stop is not None:
            self._stop()
            self._stop = None
        for app in self._apps.values():
            app.stop()
        self._apps.clear()
        if self._retry:
            GLib.source_remove(self._retry)
            self._retry = 0

    def _tell(self) -> None:
        for on_change in list(self._listeners):
            on_change()
