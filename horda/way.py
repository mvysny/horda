"""The way into a VM: how a command, a terminal, the VM's files and a port there are reached, all of
them through the Gateway of its box."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QTimer

from horda import gateway, process, ssh, tunnel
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

_LOCALHOSTS = ("localhost", "127.0.0.1", "[::1]")
"""What a `port` request of the Gateway's reaches: whichever of localhost's addresses answers."""


@dataclass(frozen=True)
class Way:
    """To a VM that its box's Gateway finds and logs in to: each request on its own, over the
    connection to the box that all share. What a connection to the VM costs, the Gateway keeps, so
    there is nothing here to hold or to end.

    A box that refused Horda's key a moment ago isn't asked, see `gateway.Keys.refused`: `reach`,
    `ask` and `dig` say why. Every callback is on the main loop, and never at once."""

    vm: VM
    keys: Keys

    def start(self, on_done: Callable[[str | None], None]) -> None:
        """Starts the VM, unless it runs already; `on_done` gets why it didn't, or None."""
        gateway.start(self.keys, self.vm, on_done)

    def shut_down(self, on_done: Callable[[str | None], None]) -> None:
        """Asks the VM to shut down, see `gateway.shut_down`."""
        gateway.shut_down(self.keys, self.vm, on_done)

    def reach(
        self, on_ready: Callable[[], None], on_problem: Callable[[str], None], *, sure: bool = False
    ) -> None:
        """Calls `on_ready` before a `login` or `sftp`, or `on_problem` with why there is no way.
        With `sure`, the VM is asked first whether it answers, for a caller that couldn't tell the
        Gateway's refusal from the VM's own words."""

        def answered(answer: process.Answer) -> None:
            if answer.error is None:
                on_ready()
            else:
                on_problem(answer.error)

        refusal = self.keys.refused.get(self.vm.box)
        if sure:
            self.ask("true", answered)
        elif refusal is not None:
            QTimer.singleShot(0, lambda: on_problem(refusal))
        else:
            QTimer.singleShot(0, on_ready)

    def command(self, command: str) -> list[str]:
        """The command line that runs a command in the VM, by its login shell. A line of the
        Gateway's comes before what the VM says, see `gateway.parse`; `ask` takes it off itself."""
        return self.keys.ask(self.vm.box, f"run {self.vm.uuid} {command}")

    def login(self, command: str) -> list[str]:
        """The command line for a terminal: `command`, for `sh`, has it."""
        request = f"run {self.vm.uuid} exec {ssh.in_sh(command)}"
        return self.keys.ask(self.vm.box, request, terminal=True)

    def sftp(self) -> list[str]:
        """The command line that runs the VM's SFTP server, which horda.sftp talks to, after a line
        of the Gateway's as in `command`."""
        return self.command(_SFTP)

    def ask(
        self,
        command: str,
        on_answer: Callable[[process.Answer], None],
        stdin: bytes | None = None,
        fine: tuple[int, ...] = (0,),
        most: int = process.MOST_BYTES,
    ) -> None:
        """Runs a command in the VM to its end, by its login shell, as `process.ask` does. If it
        never ran, or the connection was lost, the answer's status is None or ssh.FAILED, and its
        error says why, with advice."""
        refusal = self.keys.refused.get(self.vm.box)
        if refusal is not None:
            QTimer.singleShot(0, lambda: on_answer(process.Answer(b"", refusal, None)))
            return

        def answered(answer: process.Answer) -> None:
            on_answer(self._read(answer))

        process.ask(self.command(command), answered, stdin, fine, most)

    def ask_sh(
        self,
        command: str,
        on_answer: Callable[[process.Answer], None],
        stdin: bytes | None = None,
        fine: tuple[int, ...] = (0,),
    ) -> None:
        """As `ask`, for a `sh` command, as `ssh.in_sh` takes it."""
        self.ask(ssh.in_sh(command), on_answer, stdin, fine)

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

    def dig(
        self,
        port: int,
        host: str,
        number: int,
        on_ready: Callable[[int], None],
        on_end: Callable[[str], None],
    ) -> Callable[[], None]:
        """Leads `port` of this computer to `number` in the VM, where `host` is how the VM reaches
        it. Calls `on_ready` with the port once it does; `on_end` with why not, or later with why
        the VM was lost. Returns what ends it, after which nothing is called any more. Raises
        ValueError if it can't be."""
        if host not in _LOCALHOSTS:
            raise ValueError(
                f"code-server listens on {host}, and Horda reaches only the VM's own localhost:"
                " set the address of its bind-addr to 127.0.0.1"
            )
        refusal = self.keys.refused.get(self.vm.box)
        if refusal is not None:
            raise ValueError(refusal)
        connection = self.keys.ask(self.vm.box, f"port {self.vm.uuid} {number}")
        watch = self.command(tunnel.WATCH)
        return tunnel.Listening(
            self.vm.box, self.keys, port, connection, watch, on_ready, on_end
        ).stop

    def advice(self, error: str) -> str:
        """What ssh said when it lost the VM or never reached it, with how to repair that."""
        return self.keys.advice(self.vm.box, error)
