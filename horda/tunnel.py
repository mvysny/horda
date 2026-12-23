"""A port of this computer that leads to one in a VM, until the VM is lost: by an ssh to the VM that
forwards it, `dig`, or by a program that asks the VM's Gateway for each connection, `listen`."""

import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QTimer

from horda import gateway, process, ssh
from horda.boxes import VM, Box
from horda.gateway import GatewayError, Keys

WATCH = ssh.in_sh("cat /proc/sys/kernel/random/boot_id; while echo ready; do sleep 5; done")
"""What runs in the VM beside a port that `listen` leads there: it says which start of the VM's this
is, and ends with the connection."""

PATIENCE_SECONDS = 30
"""How long the VM may be out of reach before the port is given up. code-server's page waits for its
server that long and longer, and goes on where it was."""

AGAIN_SECONDS = 1


def dig(
    vm: VM,
    route: ssh.Route,
    control: Path,
    port: int,
    target: str,
    on_ready: Callable[[int], None],
    on_end: Callable[[str], None],
) -> Callable[[], None]:
    """Connects to the VM and forwards `port` on this computer to `target`, `host:port` as the VM
    reaches it. Calls `on_ready` with the port once ssh has it; `on_end` with why not, or later with
    why it ended. Returns what ends it, after which nothing is called any more.

    The port goes through the connection's own `control` socket, gone once the port is added, so
    nothing else uses the connection; see D_own_forward. Raises OSError if its folder can't be made.
    """
    ssh.fresh_socket(control)
    ended = forwarding = False
    stop_ssh: Callable[[], None] | None = None

    def got_line(line: str) -> None:
        """ssh runs the command once it has connected, and from then on it can forward the port."""
        nonlocal forwarding
        if line == "ready" and not forwarding:
            forwarding = True
            process.ask(ssh.forward(str(control), f"127.0.0.1:{port}:{target}"), forwarded)

    def forwarded(answer: process.Answer) -> None:
        """Once ssh has the port, it is ours and not another program's; see D_own_forward."""
        if ended:
            return
        control.unlink(missing_ok=True)
        if answer.error is not None:
            stop()
            on_end(f"Port {port} on this computer is taken: {answer.error}")
            return
        on_ready(port)

    def lost(reason: str) -> None:
        nonlocal ended
        ended = True  # and an answer of `forwarded` still on its way is dropped
        on_end(reason or "the connection ended")

    def stop() -> None:
        nonlocal ended
        ended = True
        if stop_ssh is not None:
            stop_ssh()

    # The loop ends when its output has nowhere to go any more.
    command = ssh.in_sh("while echo ready; do sleep 5; done")
    stop_ssh = process.follow(ssh.in_vm(vm, route, command, str(control)), got_line, lost)
    return stop


class Listening:
    """A port of this computer at which horda/listen.py listens, and what watches the VM meanwhile.

    A connection to the box that drops, as in a suspend, ends every connection through the port, but
    not the port: `on_end` waits for PATIENCE_SECONDS, in which the VM may answer again, and whoever
    has a page open there connects again by itself. It is called at once if the Gateway refuses, if
    the VM was started anew meanwhile, or if the port is lost: then what listened in the VM is gone,
    or another program may take the port here.
    """

    def __init__(
        self,
        box: Box,
        keys: Keys,
        port: int,
        connection: list[str],
        watch: list[str],
        on_ready: Callable[[int], None],
        on_end: Callable[[str], None],
    ) -> None:
        """`connection` and `watch` are the command lines that ask the box's Gateway for a
        connection and to run WATCH."""
        self._box = box
        self._keys = keys
        self._port = port
        self._watch_argv = watch
        self._on_ready = on_ready
        self._on_end = on_end
        self._listens = False
        self._boot = ""
        """Which start of the VM's it is; empty until it said so."""
        self._ready = False
        self._over = False
        self._why = ""
        """Why the VM was out of reach the last time."""
        self._refusal = ""
        """What the Gateway said was wrong before this watch ended."""
        self._stop_watch: Callable[[], None] = lambda: None
        self._again = QTimer(singleShot=True, interval=AGAIN_SECONDS * 1000)
        self._again.timeout.connect(self._watch)
        self._patience = QTimer(singleShot=True, interval=PATIENCE_SECONDS * 1000)
        self._patience.timeout.connect(lambda: self._end(self._why))
        # On its own: nothing of Horda's to import, and whatever folder Horda was started in.
        program = str(Path(__file__).with_name("listen.py"))
        self._stop_port = process.follow(
            [sys.executable, "-I", program, str(port), *connection], self._said, self._end
        )
        self._watch()

    def stop(self) -> None:
        """After this nothing is called any more."""
        self._over = True
        self._stop_port()
        self._stop_watch()
        self._again.stop()
        self._patience.stop()

    def _said(self, line: str) -> None:
        self._listens = True
        self._maybe_ready()

    def _maybe_ready(self) -> None:
        if self._listens and self._boot and not self._ready:
            self._ready = True
            self._on_ready(self._port)

    def _watch(self) -> None:
        lines = 0
        self._refusal = ""

        def said(line: str) -> None:
            nonlocal lines
            lines += 1
            if lines == 1:
                self._greeted(line)
            elif lines == 2:
                self._answers(line)

        self._stop_watch = process.follow(self._watch_argv, said, self._lost)

    def _greeted(self, line: str) -> None:
        try:
            gateway.parse(line)
        except GatewayError as e:
            if e.code == "VM_UNREACHABLE" and self._ready:
                self._refusal = e.message  # it may be back in a moment
            else:
                self._end(e.message)
        except ValueError as e:
            self._end(str(e))

    def _answers(self, boot: str) -> None:
        if self._boot and boot != self._boot:
            self._end("it was started anew")
            return
        self._boot = boot
        self._patience.stop()
        self._maybe_ready()

    def _lost(self, reason: str) -> None:
        """The watch ended, and so did the connections, as they share its way."""
        self._why = self._refusal or self._keys.advice(self._box, reason or "the connection ended")
        # A key that was refused isn't tried again in a moment, see `gateway.Keys.refused`.
        if not self._ready or gateway.refused(self._box, reason):
            self._end(self._why)
            return
        if not self._patience.isActive():
            self._patience.start()
        self._again.start()

    def _end(self, reason: str) -> None:
        if not self._over:
            self.stop()
            self._on_end(reason)
