"""A port of the client machine that leads to one in a VM, until the VM is lost: horda/listen.py
listens at it, and asks the VM's Gateway for each connection."""

import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QTimer

from horda import gateway, process, ssh
from horda.gateway import GatewayError, Keys
from horda.hosts import VmHost

WATCH = ssh.in_sh("cat /proc/sys/kernel/random/boot_id; while echo ready; do sleep 5; done")
"""What runs in the VM beside a port that leads there: it says which start of the VM's this
is, and ends with the connection."""

PATIENCE_SECONDS = 30
"""How long the VM may be out of reach before the port is given up. code-server's page waits for its
server that long and longer, and goes on where it was."""

AGAIN_SECONDS = 1


class Listening:
    """A port of the client machine at which horda/listen.py listens, and what watches the VM
    meanwhile.

    A connection to the host that drops, as in a suspend, ends every connection through the port,
    but not the port: `on_end` waits for PATIENCE_SECONDS, in which the VM may answer again, and
    whoever has a page open there connects again by itself. It is called at once if the Gateway
    refuses, if the VM was started anew meanwhile, or if the port is lost: then what listened in the
    VM is gone, or another program may take the port here.
    """

    def __init__(
        self,
        host: VmHost,
        keys: Keys,
        port: int,
        connection: list[str],
        watch: list[str],
        on_ready: Callable[[int], None],
        on_end: Callable[[str], None],
    ) -> None:
        """`connection` and `watch` are the command lines that ask the host's Gateway for a
        connection and to run WATCH."""
        self._host = host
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
        self._reached = False
        """Whether this watch got to the Gateway: what is said after that may be the VM's words,
        see `gateway.advice`."""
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
        self._reached = False

        def said(line: str) -> None:
            nonlocal lines
            lines += 1
            if lines == 1:
                self._greeted(line)
            elif lines == 2:
                self._answers(line)

        self._stop_watch = process.follow(self._watch_argv, said, self._lost)

    def _greeted(self, line: str) -> None:
        self._reached = True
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
        reason = reason or "the connection ended"
        refused = not self._reached and gateway.refused(self._host, reason)
        said = reason if self._reached else self._keys.advice(self._host, reason)
        self._why = self._refusal or said
        # A key that was refused isn't tried again in a moment, see `gateway.Keys.refused`.
        if not self._ready or refused:
            self._end(self._why)
            return
        if not self._patience.isActive():
            self._patience.start()
        self._again.start()

    def _end(self, reason: str) -> None:
        if not self._over:
            self.stop()
            self._on_end(reason)
