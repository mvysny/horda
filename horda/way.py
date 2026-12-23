"""The way into a VM: how a command, a terminal and the VM's files are reached there. Through the
Gateway of its box, or, for a VM on this computer, which has no Gateway yet, by an ssh of Horda's
own (design/ideas/gateway.md)."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol

from PySide6.QtCore import QTimer

from horda import gateway, process, ssh
from horda.boxes import VM
from horda.gateway import GatewayError, Keys

_SFTP_SERVERS = " ".join(
    f"/usr/{folder}/sftp-server"
    for folder in ("libexec/openssh", "lib/openssh", "lib/ssh", "libexec")
)
_SFTP = ssh.in_sh(
    f"for s in {_SFTP_SERVERS}; do [ -x $s ] && exec $s; done;"
    " echo The VM has no sftp-server >&2; exit 127"
)
"""What Files talks to. Where each distribution has it, as its sshd's own setting isn't asked."""


class Way(Protocol):
    @property
    def greets(self) -> bool:
        """Whether a line of the Gateway's comes before what the VM says, in `command` and `sftp`,
        see `gateway.parse`; `ask` takes it off itself."""
        ...

    def command(self, command: str) -> list[str]:
        """The command line that runs a command in the VM, by its login shell."""
        ...

    def login(self, command: str) -> list[str]:
        """The command line for a terminal: `command`, for `sh`, has it."""
        ...

    def sftp(self) -> list[str]:
        """The command line that runs the VM's SFTP server, which horda.sftp talks to."""
        ...

    def ask(
        self,
        command: str,
        on_answer: Callable[[process.Answer], None],
        stdin: bytes | None = None,
        fine: tuple[int, ...] = (0,),
        most: int = process.MOST_BYTES,
    ) -> None:
        """Runs a command in the VM to its end, as `process.ask` does. If it never ran, or the
        connection was lost, the answer's status is None or ssh.FAILED, and its error says why,
        with advice."""
        ...

    def advice(self, error: str) -> str:
        """What ssh said when it lost the VM or never reached it, with how to repair that."""
        ...


@dataclass(frozen=True)
class Direct:
    """To a VM at an address where `ssh.locate` found it."""

    vm: VM
    route: ssh.Route
    socket: str | None = None
    """That of the connection to go through, see horda.master; None for one of its own."""

    greets = False

    def command(self, command: str) -> list[str]:
        return ssh.in_vm(self.vm, self.route, command, via=self.socket)

    def login(self, command: str) -> list[str]:
        return ssh.login(self.vm, self.route, command, via=self.socket)

    def sftp(self) -> list[str]:
        return ssh.sftp(self.vm, self.route, via=self.socket)

    def ask(
        self,
        command: str,
        on_answer: Callable[[process.Answer], None],
        stdin: bytes | None = None,
        fine: tuple[int, ...] = (0,),
        most: int = process.MOST_BYTES,
    ) -> None:
        def answered(answer: process.Answer) -> None:
            if answer.error is not None and answer.status in (ssh.FAILED, None):
                answer = replace(answer, error=self.advice(answer.error))
            on_answer(answer)

        process.ask(self.command(command), answered, stdin, fine, most)

    def advice(self, error: str) -> str:
        return ssh.advice_for_vm(self.vm, self.route, error)


@dataclass(frozen=True)
class ByGateway:
    """To a VM that its box's Gateway finds and logs in to: each request on its own, over the
    connection to the box that all share. What a connection to the VM costs, the Gateway keeps."""

    vm: VM
    keys: Keys

    greets = True

    def command(self, command: str) -> list[str]:
        return self.keys.ask(self.vm.box, f"run {self.vm.uuid} {command}")

    def login(self, command: str) -> list[str]:
        request = f"run {self.vm.uuid} exec {ssh.in_sh(command)}"
        return self.keys.ask(self.vm.box, request, terminal=True)

    def sftp(self) -> list[str]:
        return self.command(_SFTP)

    def ask(
        self,
        command: str,
        on_answer: Callable[[process.Answer], None],
        stdin: bytes | None = None,
        fine: tuple[int, ...] = (0,),
        most: int = process.MOST_BYTES,
    ) -> None:
        def answered(answer: process.Answer) -> None:
            on_answer(self._read(answer))

        process.ask(self.command(command), answered, stdin, fine, most)

    def _read(self, answer: process.Answer) -> process.Answer:
        """Takes the Gateway's own line off."""
        line, _, rest = answer.output.partition(b"\n")
        if not line:
            # ssh never got to the Gateway, or the VM printed too much.
            why = self.advice(answer.error or "the Gateway said nothing")
            return process.Answer(b"", why, None)
        try:
            gateway.parse(line.decode(errors="replace"))
        except GatewayError as e:
            return process.Answer(b"", e.message, None)
        except ValueError as e:
            return process.Answer(b"", f"{self.vm.box.name}: {e}", None)
        error = answer.error
        if error is not None and answer.status in (ssh.FAILED, None):
            error = self.advice(error)
        return process.Answer(rest, error, answer.status)

    def advice(self, error: str) -> str:
        return gateway.advice(self.vm.box, error)


def find(
    vm: VM,
    keys: Keys,
    only_clean: bool,
    on_way: Callable[[Way], None],
    on_problem: Callable[[str], None],
) -> None:
    """Hands on the way to a VM, or why there is none; never at once. Through a Gateway there always
    is one: whether the VM can be reached, the first request tells. `only_clean` is for a VM on this
    computer; elsewhere the box decides."""
    if vm.box.host is None:
        ssh.locate(vm, only_clean, lambda route: on_way(Direct(vm, route)), on_problem)
    else:
        QTimer.singleShot(0, lambda: on_way(ByGateway(vm, keys)))
