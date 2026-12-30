"""The Client's side of the Gateway, which is all that Horda reaches on a host: Horda's own key, the
hosts' keys that the user accepted, and what the Gateway answers. What it may be asked is told in
tests/gateway/design/protocol.md; why there is one, in tests/gateway/design/decisions.md."""

import base64
import binascii
import hashlib
import json
import logging
import os
import platform
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from horda import process, ssh
from horda.hosts import VM, Report, State, VmHost

VERSION = 1
"""What this Horda speaks, as the Gateway's reports say it."""

USER = "horda"
"""Who logs in to a host: a user whom the host's sshd holds to the Gateway."""

KINDS = ("ssh-ed25519", "ecdsa-sha2-nistp256", "ssh-rsa")
"""The kinds of a host's key, the one to show first; `tests/gateway/setup` prints the same one."""

_KIND_NAMES = {"ssh-ed25519": "ED25519", "ecdsa-sha2-nistp256": "ECDSA", "ssh-rsa": "RSA"}

_FINGERPRINT = re.compile(r"SHA256:[A-Za-z0-9+/]{43}")


@dataclass(frozen=True)
class HostKey:
    """A host's public key."""

    kind: str
    """As ssh writes it, one of KINDS."""
    blob: str
    """In base64."""

    @property
    def fingerprint(self) -> str:
        """As ssh and `tests/gateway/setup` print it, without the kind."""
        digest = hashlib.sha256(base64.b64decode(self.blob)).digest()
        return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")

    def __str__(self) -> str:
        return f"{self.fingerprint} ({_KIND_NAMES[self.kind]})"

    def is_said_by(self, text: str) -> bool:
        """Whether a text that the user pasted, such as the line that the setup printed, has the
        fingerprint of this key. Raises ValueError, with a message, if it has none at all."""
        found = _FINGERPRINT.findall(text)
        if not found:
            raise ValueError("That is no fingerprint: it starts with SHA256:")
        return found == [self.fingerprint]


class GatewayError(Exception):
    """Why a Gateway doesn't do what it was asked for."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        """What Horda may act on, such as `VM_NOT_RUNNING`; one of the Gateway's constants."""
        self.message = message
        """For the user, as plain text."""


def parse(line: str) -> dict[str, Any]:
    """Reads a line of the Gateway's own. Raises GatewayError if it is an error, and ValueError if
    no Gateway says such a thing."""
    try:
        said = json.loads(line)
    except ValueError:
        said = None
    if not isinstance(said, dict):
        raise ValueError("what answers there is no Gateway")
    if "error" in said:
        raise GatewayError(str(said["error"]), str(said.get("message", said["error"])))
    return said


class Keys:
    """Horda's own key and the hosts' keys that the user accepted, in files of the folder that has
    Horda's state. Neither ssh's agent nor anything in `~/.ssh` is read or changed."""

    def __init__(self, folder: Path) -> None:
        self._private = folder / "id_ed25519"
        self._known = _known_hosts(folder)
        self.refused: dict[VmHost, str] = {}
        """The hosts that didn't take Horda's key, and what to tell the user. Only horda.host_watch
        comes with it again, and says when it was taken: a page or a terminal that tries every few
        seconds would get the client machine shut out, see `host_watch.REFUSED_SECONDS`."""

    def public(self, on_key: Callable[[str], None], on_problem: Callable[[str], None]) -> None:
        """Hands on Horda's public key, one line, which a host has to let in; makes the key the
        first time. It has no passphrase, so whoever reads the file gets into the VMs."""
        public = Path(f"{self._private}.pub")

        def made(answer: process.Answer) -> None:
            if answer.error is not None:
                on_problem(f"Horda can't make its key: {answer.error}")
                return
            try:
                key = public.read_text(encoding="utf-8").strip()
            except OSError as e:
                on_problem(f"Horda can't read its key: {e}")
                return
            on_key(key)

        if self._private.exists() and public.exists():
            made(process.Answer(b"", None, 0))
            return
        try:
            self._private.parent.mkdir(parents=True, exist_ok=True)
            # Half of a pair, as from a crash: ssh-keygen would ask before it writes over it.
            self._private.unlink(missing_ok=True)
        except OSError as e:
            on_problem(f"Horda can't make its key: {e}")
            return
        # The comment is all that tells the keys in a host's list apart.
        name = re.sub(r"[^A-Za-z0-9.-]", "-", platform.node()) or "computer"
        command = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"horda@{name}"]
        process.ask([*command, "-f", str(self._private)], made)

    def advice(self, host: VmHost, error: str) -> str:
        """As the function `advice`, and keeps in mind that the host refused Horda's key."""
        said = advice(host, error)
        if refused(host, error):
            self.refused[host] = said
        return said

    def accept(self, host: VmHost, key: HostKey) -> None:
        """From now on the host is the machine that has this key, and no other. Raises OSError."""
        self._write([*self._others(host), f"{host.name} {key.kind} {key.blob}"])

    def forget(self, host: VmHost) -> None:
        """Raises OSError."""
        others = self._others(host)
        if others != self._lines():
            self._write(others)

    def ask(
        self, host: VmHost, request: str, shared: list[str] | None = None, terminal: bool = False
    ) -> list[str]:
        """The command line that asks the host's Gateway: over the connection that all requests to
        the host share, if it is up, or as `shared` says; see D_shared_connections. With `terminal`,
        for a `run`, the command there gets the terminal that ssh runs in."""
        address, port = host.address
        if shared is None:
            shared = ssh.through(str(ssh.host_socket(host)))
        options = [
            f'UserKnownHostsFile="{_path(self._known)}"',
            # Not as -i, which falls back to the user's own keys if there is no such file.
            f'IdentityFile="{_path(self._private)}"',
            "GlobalKnownHostsFile=/dev/null",
            "StrictHostKeyChecking=yes",
            "UpdateHostKeys=no",
            f"HostKeyAlias={host.name}",
            "IdentitiesOnly=yes",
            "IdentityAgent=none",
            "PreferredAuthentications=publickey",
            "BatchMode=yes",
            "ConnectTimeout=5",
            "ServerAliveInterval=5",
            "LogLevel=ERROR",
        ]
        return [
            *("ssh", "-F", "none", *shared, "-t" if terminal else "-T", "-e", "none"),
            *(word for option in options for word in ("-o", option)),
            *("-l", USER),
            *([] if port is None else ["-p", port]),
            *("--", address, request),
        ]

    def _lines(self) -> list[str]:
        try:
            return self._known.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []

    def _others(self, host: VmHost) -> list[str]:
        return [line for line in self._lines() if line.split()[:1] != [host.name]]

    def _write(self, lines: list[str]) -> None:
        """In one step, so a crash leaves the old file or the new one."""
        self._known.parent.mkdir(parents=True, exist_ok=True)
        new = self._known.with_suffix(".new")
        new.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        os.replace(new, self._known)


def _known_hosts(folder: Path) -> Path:
    """The file of the hosts' keys, which an older Horda, 0.1 too, called `known_boxes`."""
    known, older = folder / "known_hosts", folder / "known_boxes"
    if older.exists() and not known.exists():
        try:
            older.rename(known)
        except OSError as e:
            logging.getLogger(__name__).warning("%s stays under its old name: %s", older, e)
    return known


def look_up(
    host: VmHost, on_key: Callable[[HostKey], None], on_problem: Callable[[str], None]
) -> None:
    """Asks whatever answers at the host's address for its key. Nobody has checked it yet: that is
    the user's part."""
    address, port = host.address
    argv = ["ssh-keyscan", "-T", "5", "-t", "ed25519,ecdsa,rsa"]

    def answered(answer: process.Answer) -> None:
        keys = _scanned(answer.output.decode(errors="replace"))
        if keys:
            on_key(min(keys, key=lambda key: KINDS.index(key.kind)))
            return
        # Once for each kind of key; nothing at all where nobody listens.
        why = "; ".join(dict.fromkeys(answer.complaints.splitlines()))
        nothing = f"Nothing answers ssh at {address}, port {port or 22}"
        on_problem(answer.error or (f"{nothing}: {why}" if why else nothing))

    process.ask(
        [*argv, *([] if port is None else ["-p", port]), "--", address], answered, fine=(0, 1)
    )


def _scanned(output: str) -> list[HostKey]:
    keys = []
    for line in output.splitlines():
        words = line.split()
        if len(words) == 3 and words[1] in KINDS:
            try:
                base64.b64decode(words[2], validate=True)
            except binascii.Error:
                continue
            keys.append(HostKey(words[1], words[2]))
    return keys


def check(
    keys: Keys, host: VmHost, on_good: Callable[[], None], on_problem: Callable[[str], None]
) -> Callable[[], None]:
    """Logs in to the host once, and looks whether its Gateway answers and speaks as this Horda
    does. Returns what stops it."""
    answered = False

    def got_line(line: str) -> None:
        nonlocal answered
        if answered:
            return
        answered = True
        stop()
        try:
            speaks = parse(line).get("version")
        except GatewayError as e:
            on_problem(f"{host.name}'s Gateway says: {e.message}")
            return
        except ValueError as e:
            on_problem(f"{host.name} lets Horda in, but {e}")
            return
        if speaks == VERSION:
            on_good()
        else:
            on_problem(other_version(host, speaks))

    def ended(reason: str) -> None:
        on_problem(advice(host, reason or "the connection ended"))

    stop = process.follow(keys.ask(host, "report", ssh.ALONE), got_line, ended)
    return stop


def watch(keys: Keys, host: VmHost) -> list[str]:
    """The command line that brings the host's reports, on the connection that all requests to the
    host then share."""
    return keys.ask(host, "report", ssh.as_master(str(ssh.host_socket(host))))


def parse_report(host: VmHost, line: str) -> Report:
    """Reads a report of the Gateway's. Raises GatewayError if it is an error, and ValueError, with
    a message, if Horda can't read it. A VM's UUID becomes part of paths here and of requests, so
    it is one, whatever the host says."""
    said = parse(line)
    if said.get("version") != VERSION:
        raise ValueError(other_version(host, said.get("version")))
    try:
        vms = [VM(host, _uuid(vm), vm["name"], _STATES[vm["state"]]) for vm in said["vms"]]
        report = Report(
            vms=tuple(sorted(vms, key=lambda vm: (vm.name.casefold(), vm.uuid))),
            problem=said["problem"],
            cpu_busy=said["cpu_busy"],
            cpu_total=said["cpu_total"],
            cores=said["cores"],
            memory_used=said["memory_used"],
            memory_total=said["memory_total"],
            uptime=said["uptime"],
            vm_cpu={_uuid(vm): vm["cpu_time"] for vm in said["vms"] if "cpu_time" in vm},
        )
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        raise ValueError(f"{host.name}'s Gateway reports what Horda can't read: {e!r}") from None
    return report


def _uuid(vm: dict[str, Any]) -> str:
    return str(UUID(vm["uuid"]))


_STATES = {"running": State.RUNNING, "off": State.OFF, "other": State.OTHER}


def start(keys: Keys, vm: VM, on_done: Callable[[str | None], None]) -> None:
    """Starts the VM, unless it runs already. `on_done` gets why it didn't, or None."""
    _power(keys, vm, "start", on_done)


def shut_down(keys: Keys, vm: VM, on_done: Callable[[str | None], None]) -> None:
    """Asks the VM's system to shut down, as its power button does, and doesn't wait for it: it
    takes its time, or ignores the request (R_virsh_shutdown). `on_done` as for `start`."""
    _power(keys, vm, "shutdown", on_done)


def _power(keys: Keys, vm: VM, action: str, on_done: Callable[[str | None], None]) -> None:
    def answered(answer: process.Answer) -> None:
        line = answer.output.decode(errors="replace").partition("\n")[0]
        if not line and answer.error is not None:
            on_done(keys.advice(vm.host, answer.error))
            return
        try:
            parse(line)
        except GatewayError as e:
            on_done(e.message)
        except ValueError as e:
            on_done(f"{vm.host.name}: {e}")
        else:
            on_done(None)

    process.ask(keys.ask(vm.host, f"{action} {vm.uuid}"), answered)


def other_version(host: VmHost, speaks: object) -> str:
    """Never with the new Gateway itself, nor where to get it: a Horda that was taken over could
    hand out another."""
    older = isinstance(speaks, int) and speaks < VERSION
    return (
        f"{host.name}'s Gateway speaks version {speaks} and this Horda version {VERSION}:"
        f" {'the Gateway' if older else 'Horda'} needs an update"
    )


def advice(host: VmHost, error: str) -> str:
    """Says how to repair it, where it is the setup that is wrong and not the network. Only for
    what ssh said before the Gateway's own line came: after that it may be a VM's words, which
    could pass for ssh's."""
    if refused(host, error):
        # sshd says no more to who comes, so as not to tell which users there are.
        return (
            f"{host.name} doesn't let Horda in: the Gateway's setup has to run there with its key."
            " If it did, sshd there may have an AllowUsers without horda: its log says so, in"
            " journalctl -u ssh -u sshd."
        )
    if "host key is known for" in error:
        return f"Horda doesn't know {host.name}'s key yet: forget the host, and add it again."
    if "Host key verification failed" in error:
        return (
            f"{host.name} has another key than the one you accepted. If you installed it anew,"
            " forget the host and add it again; if not, another machine may pose as it."
        )
    return error


def refused(host: VmHost, error: str) -> bool:
    """Whether ssh says that it is the host that didn't take Horda's key."""
    return f"@{host.address[0]}: Permission denied" in error


def _path(path: Path) -> str:
    """A path as ssh's options take it, where a % starts something else."""
    return str(path).replace("%", "%%")
