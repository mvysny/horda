"""The code-server in a VM: where it listens, its password, and a way to it."""

import hashlib
import ipaddress
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import TypeVar
from urllib.parse import quote, urlsplit

import yaml
from gi.repository import GLib

from horda import process, ssh
from horda.boxes import VM
from horda.folders import Folder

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


def local_port(vm: VM) -> int:
    """The VM's port on this computer. Always the same one, below those that Linux hands out.

    The page keeps its layout and its open files under its address, and the port is part of that.
    """
    return 20000 + int.from_bytes(hashlib.sha256(vm.id.encode()).digest()[:8]) % 12000


class CodeServer:
    """The way to a VM's code-server: an ssh that forwards a port, for as long as anybody listens.

    Connects again by itself. Horda doesn't start code-server; it is a service in the VM.
    """

    def __init__(self, vm: VM) -> None:
        self.vm = vm
        self.settings: Settings | None = None
        """There once `connected` was true."""
        self.connected = False
        self.problem: str | None = None
        """Why there is no connection, if it was tried."""
        self._listeners: list[Callable[[], None]] = []
        self._attempt = 0
        self._stop: Callable[[], None] | None = None
        self._retry = 0

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{local_port(self.vm)}"

    def query(self, folder: Folder) -> str:
        """The part of the address that makes code-server open a folder."""
        assert self.settings is not None
        return "?folder=" + quote(f"{self.settings.home}/{folder.path}")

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

    def _connect(self) -> None:
        self._attempt += 1
        ssh.locate(self.vm, self._unless_stopped(self._located), self._unless_stopped(self._lost))

    def _unless_stopped(self, callback: Callable[[T], None]) -> Callable[[T], None]:
        """Drops the answer if nobody waits for this attempt any more."""
        attempt = self._attempt

        def call(answer: T) -> None:
            if attempt == self._attempt:
                callback(answer)

        return call

    def _located(self, address: str) -> None:
        command = ssh.in_vm(self.vm, address, SETTINGS_COMMAND)
        on_answer = self._unless_stopped(partial(self._got_settings, address))
        process.ask(command, on_answer, most=MOST_SETTINGS)

    def _got_settings(self, address: str, answer: process.Answer) -> None:
        if answer.error is not None:
            self._lost(ssh.advice_for_vm(self.vm, address, answer.error))
            return
        try:
            self.settings = parse_settings(answer.output)
        except ValueError as e:
            self._lost(str(e))
            return
        forward = f"127.0.0.1:{local_port(self.vm)}:{self.settings.host}:{self.settings.port}"
        # ssh forwards before it runs the command, so once that prints, the port is ours and not
        # another program's. The loop ends when its output has nowhere to go any more.
        command = ssh.in_sh("while echo ready; do sleep 5; done")
        self._stop = process.follow(
            ssh.in_vm(self.vm, address, command, forward), self._got_line, self._lost
        )

    def _got_line(self, line: str) -> None:
        if line == "ready" and not self.connected:
            self.connected, self.problem = True, None
            self._tell()

    def _lost(self, reason: str) -> None:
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
        if self._retry:
            GLib.source_remove(self._retry)
            self._retry = 0

    def _tell(self) -> None:
        for on_change in list(self._listeners):
            on_change()
