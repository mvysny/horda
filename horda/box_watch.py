"""A box's reports, through the connection that every other one to the box goes through."""

import logging
from collections.abc import Callable

from PySide6.QtCore import QTimer

from horda import boxes, gateway, process, ssh, wake
from horda.boxes import Box, Report
from horda.gateway import GatewayError, Keys
from horda.host import HOST

RECONNECT_SECONDS = 5

REFUSED_SECONDS = 60
"""How soon to come again with a key that the box refused: sshd adds up 5 seconds for each, and
from 15 on it takes no connection from this computer for a while, the user's own neither
(R_sshd_boot)."""

QUIET_SECONDS = 5
"""How long the box's connection may say nothing after this computer woke up, with a report due
every two seconds, before it is taken for dead and made anew. Its clients would otherwise wait for
it until ssh noticed, 15 seconds, before connecting by themselves (R_ssh_master)."""


class BoxWatch:
    """The box's report, every two seconds, from the start until `stop`. The connection that
    brings them is the box's master, which every other connection to the box goes through, and
    those to its VMs: see D_shared_connections. Made anew after a wake if it says nothing, and
    again RECONNECT_SECONDS after it broke, or REFUSED_SECONDS if the box didn't take Horda's key.
    Over ssh the box's Gateway reports; this computer has none yet (design/ideas/gateway.md).

    `on_report` gets each report; `on_garbled` why one can't be read, as the connection goes on;
    `on_lost` why the connection broke, with advice, after which reports come once it is back.
    Every callback is on the main loop.
    """

    def __init__(
        self,
        box: Box,
        keys: Keys,
        on_report: Callable[[Report], None],
        on_garbled: Callable[[str], None],
        on_lost: Callable[[str], None],
    ) -> None:
        self.box = box
        self._keys = keys
        self._on_report = on_report
        self._on_garbled = on_garbled
        self._on_lost = on_lost
        self._lines: list[str] = []
        self._refusal: str | None = None
        """What the Gateway said was wrong before it ended the connection."""
        self._stop: Callable[[], None] | None = None
        """What ends the connection, while there is one."""
        self._stopped = False
        self._again = QTimer(singleShot=True)
        """Connects again once it fires."""
        self._again.timeout.connect(self._watch)
        self._quiet = wake.Quiet(QUIET_SECONDS, self._too_quiet)
        self._unwake = HOST.watch_wake(self._woken)
        self._watch()

    def stop(self) -> None:
        """The box is gone from the list, or the window closed: no more watching, and nothing is
        called any more."""
        self._stopped = True
        self._keys.refused.pop(self.box, None)
        self._unwake()
        self._unwake = lambda: None
        self._unwatch()
        self._again.stop()

    def _watch(self) -> None:
        if self._stopped:
            return
        socket = ssh.box_socket(self.box)
        if socket is not None:
            try:
                ssh.fresh_socket(socket)
            except OSError as e:
                # The other connections then go alone, as each would without a master.
                logging.getLogger(__name__).warning("%s shares no connection: %s", self.box.name, e)
        self._refusal = None
        if self.box.host is None:
            here = ssh.on_box(self.box, boxes.REPORT_COMMAND)
            self._stop = process.follow(here, self._got_line_here, self._lost)
        else:
            self._stop = process.follow(
                gateway.watch(self._keys, self.box), self._got_line, self._lost
            )

    def _unwatch(self) -> None:
        if self._stop is not None:
            self._stop()
            self._stop = None
        self._forget_socket()
        self._quiet.heard()

    def _forget_socket(self) -> None:
        """A killed ssh leaves its socket behind, and the clients would say so in their output
        before connecting by themselves (R_ssh_master)."""
        socket = ssh.box_socket(self.box)
        if socket is not None:
            socket.unlink(missing_ok=True)

    def _woken(self) -> None:
        """The connection may be dead, and ssh would take a while to notice."""
        if self._stop is not None:
            self._quiet.woken()

    def _too_quiet(self) -> None:
        """Its clients that wait for it connect by themselves once it is gone. A connection that
        lasted the suspend is kept, with the pages that go through it."""
        self._unwatch()
        self._watch()

    def _got_line(self, line: str) -> None:
        self._quiet.heard()  # it still answers
        try:
            report = gateway.parse_report(self.box, line)
        except GatewayError as e:
            self._refusal = e.message
        except ValueError as e:
            self._on_garbled(str(e))
        else:
            self._keys.refused.pop(self.box, None)
            self._on_report(report)

    def _got_line_here(self, line: str) -> None:
        if line == "report":
            self._lines = []
        elif line == "end":
            try:
                report = boxes.parse_report(self.box, self._lines)
            except ValueError as e:
                self._on_garbled(str(e))
                return
            self._on_report(report)
        else:
            self._lines.append(line)

    def _lost(self, reason: str) -> None:
        """The connection ended: says why, and connects again later."""
        self._stop = None
        self._forget_socket()
        self._quiet.heard()
        refused = self.box.host is not None and gateway.refused(self.box, reason)
        if self.box.host is not None:
            self._keys.refused.pop(self.box, None)
            reason = self._refusal or self._keys.advice(self.box, reason)
        self._on_lost(reason)
        self._again.start((REFUSED_SECONDS if refused else RECONNECT_SECONDS) * 1000)
