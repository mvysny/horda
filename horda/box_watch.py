"""A box's reports, through the connection that every other one to the box goes through."""

import logging
from collections.abc import Callable

from gi.repository import GLib

from horda import boxes, process, ssh, wake
from horda.boxes import Box, Report

RECONNECT_SECONDS = 5

QUIET_SECONDS = 5
"""How long the box's connection may say nothing after this computer woke up, with a report due
every two seconds, before it is taken for dead and made anew. Its clients would otherwise wait for
it until ssh noticed, 15 seconds, before connecting by themselves (R_ssh_master)."""


class BoxWatch:
    """The box's report, every two seconds, from the start until `stop`. The connection that
    brings them is the box's master, which every other connection to the box goes through, and
    those to its VMs: see D_shared_connections. Made anew after a wake if it says nothing, and
    again RECONNECT_SECONDS after it broke.

    `on_report` gets each report; `on_garbled` why one can't be read, as the connection goes on;
    `on_lost` why the connection broke, with advice, after which reports come once it is back.
    Every callback is on the main loop.
    """

    def __init__(
        self,
        box: Box,
        on_report: Callable[[Report], None],
        on_garbled: Callable[[str], None],
        on_lost: Callable[[str], None],
    ) -> None:
        self.box = box
        self._on_report = on_report
        self._on_garbled = on_garbled
        self._on_lost = on_lost
        self._lines: list[str] = []
        self._stop: Callable[[], None] | None = None
        """What ends the connection, while there is one."""
        self._stopped = False
        self._again = 0
        """The timer that connects again, while one waits."""
        self._quiet = wake.Quiet(QUIET_SECONDS, self._too_quiet)
        self._unwake = wake.watch(self._woken)
        self._watch()

    def stop(self) -> None:
        """The box is gone from the list, or the window closed: no more watching, and nothing is
        called any more."""
        self._stopped = True
        self._unwake()
        self._unwake = lambda: None
        self._unwatch()
        if self._again:
            GLib.source_remove(self._again)
            self._again = 0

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
        command = ssh.on_box(self.box, boxes.REPORT_COMMAND, master=True)
        self._stop = process.follow(command, self._got_line, self._lost)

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
        self._on_lost(ssh.advice_for_box(self.box, reason))
        self._again = GLib.timeout_add_seconds(RECONNECT_SECONDS, self._connect_again)

    def _connect_again(self) -> bool:
        self._again = 0
        self._watch()
        return False  # once
