"""A host's reports, through the connection that every other one to the host goes through."""

import logging
from collections.abc import Callable

from PySide6.QtCore import QTimer

from horda import gateway, process, ssh, wake
from horda.gateway import GatewayError, Keys
from horda.hosts import Report, VmHost

RECONNECT_SECONDS = 5

REFUSED_SECONDS = 60
"""How soon to come again with a key that the host refused: sshd adds up 5 seconds for each, and
from 15 on it takes no connection from the client machine for a while, the user's own neither
(R_sshd_boot)."""

QUIET_SECONDS = 5
"""How long the host's connection may say nothing after the client machine woke up, with a report
due every two seconds, before it is taken for dead and made anew. Its clients would otherwise wait
for it until ssh noticed, 15 seconds, before connecting by themselves (R_ssh_master)."""

SILENT_SECONDS = 45
"""After how long without a report its Gateway is taken to have ended: it gives virsh 30 seconds to
answer. ssh doesn't tell while others use the connection, see `HostWatch`."""


class HostWatch:
    """The host's report, every two seconds, from the start until `stop`. The connection that
    brings them is the host's master, which every other connection to the host goes through, and
    those to its VMs: see D_shared_connections. Made anew after a wake if it says nothing, and
    again RECONNECT_SECONDS after it broke, or REFUSED_SECONDS if the host didn't take Horda's key.

    The reports may end alone, as when virsh doesn't answer: the master ends with the last that goes
    through it, so a terminal keeps it. It is then left as it is, and asked for reports anew after
    RECONNECT_SECONDS, by a client as any other.

    `on_report` gets each report; `on_garbled` why one can't be read, as the connection goes on;
    `on_lost` why the reports ended or the connection broke, with advice, after which reports come
    once it is back. Every callback is on the main loop.
    """

    def __init__(
        self,
        host: VmHost,
        keys: Keys,
        on_report: Callable[[Report], None],
        on_garbled: Callable[[str], None],
        on_lost: Callable[[str], None],
    ) -> None:
        self.host = host
        self._keys = keys
        self._on_report = on_report
        self._on_garbled = on_garbled
        self._on_lost = on_lost
        self._stop: Callable[[], None] | None = None
        """What ends the connection, while there is one."""
        self._stop_client: Callable[[], None] | None = None
        """What ends the client that brings the reports, if the connection doesn't any more."""
        self._stopped = False
        self._again = QTimer(singleShot=True)
        """Asks for reports again once it fires, and connects first if there is no connection."""
        self._again.timeout.connect(self._watch)
        self._silent = QTimer(singleShot=True, interval=SILENT_SECONDS * 1000)
        self._silent.timeout.connect(
            lambda: self._reports_ended(f"{host.name}'s Gateway doesn't report any more")
        )
        self._quiet = wake.Quiet(QUIET_SECONDS, self._too_quiet)
        self._unwake = wake.watch(self._woken)
        self._watch()

    def stop(self) -> None:
        """The host is gone from the list, or the window closed: no more watching, and nothing is
        called any more."""
        self._stopped = True
        self._keys.refused.pop(self.host, None)
        self._unwake()
        self._unwake = lambda: None
        self._unwatch()

    def _watch(self) -> None:
        if self._stopped:
            return
        self._silent.start()
        if self._stop is not None:
            self._stop_client = process.follow(
                self._keys.ask(self.host, "report"), self._got_line, self._client_lost
            )
            return
        try:
            ssh.fresh_socket(ssh.host_socket(self.host))
        except OSError as e:
            # The other connections then go alone, as each would without a master.
            logging.getLogger(__name__).warning("%s shares no connection: %s", self.host.name, e)

        def got_line(line: str) -> None:
            if not self._again.isActive() and self._stop_client is None:  # not given up as silent
                self._got_line(line)

        self._stop = process.follow(gateway.watch(self._keys, self.host), got_line, self._lost)

    def _unwatch(self) -> None:
        if self._stop is not None:
            self._stop()
            self._stop = None
        self._end_client()
        self._forget_socket()
        self._quiet.heard()
        self._silent.stop()
        self._again.stop()

    def _end_client(self) -> None:
        if self._stop_client is not None:
            self._stop_client()
            self._stop_client = None

    def _forget_socket(self) -> None:
        """A killed ssh leaves its socket behind, and the clients would say so in their output
        before connecting by themselves (R_ssh_master)."""
        ssh.host_socket(self.host).unlink(missing_ok=True)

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
        self._silent.start()
        try:
            report = gateway.parse_report(self.host, line)
        except GatewayError as e:
            self._reports_ended(e.message)
        except ValueError as e:
            self._on_garbled(str(e))
        else:
            self._keys.refused.pop(self.host, None)
            self._on_report(report)

    def _reports_ended(self, why: str, seconds: int = 0) -> None:
        """Not the connection, as far as is known: says why, and asks for reports again later."""
        self._end_client()
        self._silent.stop()
        self._on_lost(why)
        self._again.start((seconds or RECONNECT_SECONDS) * 1000)

    def _client_lost(self, reason: str) -> None:
        """Not `Keys.advice`: a client that found no room on the connection logged in by itself,
        and may have been refused where the others still get through."""
        self._stop_client = None
        refused = gateway.refused(self.host, reason)
        why = gateway.advice(self.host, reason or "the reports ended")
        self._reports_ended(why, REFUSED_SECONDS if refused else RECONNECT_SECONDS)

    def _lost(self, reason: str) -> None:
        """The connection ended: says why, and connects again later."""
        self._stop = None
        self._end_client()
        self._forget_socket()
        self._quiet.heard()
        self._silent.stop()
        refused = gateway.refused(self.host, reason)
        self._keys.refused.pop(self.host, None)
        if self._again.isActive():
            return  # the reports ended first, and why is said
        self._on_lost(self._keys.advice(self.host, reason))
        self._again.start((REFUSED_SECONDS if refused else RECONNECT_SECONDS) * 1000)
