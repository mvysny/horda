"""A Mac's way with what Horda needs of this computer, see horda.host. A skeleton, never run on a
Mac yet: what it does is to verify in the macOS VM, and what it can't do yet it does without, as
each method says (design/ideas/macos-host.md)."""

import logging
import select
import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSocketNotifier, QTimer

from horda import tab_keys
from horda.sandbox import Problem

assert sys.platform == "darwin"  # and mypy checks the rest as on a Mac alone, see D_host

_watched: set[QSocketNotifier] = set()
"""Each program's watch until it ended: one that nothing holds is collected, and never fires."""


class Mac:
    fallback_font = "Menlo 12"
    """Menlo is on every Mac; SF Mono, Terminal's own, is not for every app on older ones. To
    verify: the size, against Monospace 10 on Linux."""

    keys = tab_keys.MAC

    def watch_wake(self, on_woken: Callable[[], None]) -> Callable[[], None]:
        """Not yet, so it never calls: a connection that died in a suspend is noticed after ssh's
        15 seconds (R_ssh_master). NSWorkspaceDidWakeNotification needs pyobjc; a timer that
        finds more time gone than it waited needs none."""
        logging.getLogger(__name__).info("no wake-ups to watch for: not yet on a Mac")
        return lambda: None

    def watch_end(self, pid: int, on_ended: Callable[[], None]) -> None:
        """Through a kqueue that waits for the program's NOTE_EXIT, and is readable once it came,
        which Qt's notifier on Cocoa's loop watches. A program that ended before the kqueue asked
        is told of at once too, whether the kqueue fires at once or refuses it with ESRCH, as
        libdispatch expects of one. tests_mac/ checks a program that ends before, and one after."""
        queue = select.kqueue()
        exit_of = select.kevent(
            pid,
            select.KQ_FILTER_PROC,
            select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
            select.KQ_NOTE_EXIT,
        )
        try:
            queue.control([exit_of], 0)
        except ProcessLookupError:
            queue.close()
            QTimer.singleShot(0, on_ended)
            return
        watch = QSocketNotifier(queue.fileno(), QSocketNotifier.Type.Read)

        def ended() -> None:
            watch.setEnabled(False)
            _watched.discard(watch)
            queue.close()
            on_ended()

        watch.activated.connect(ended)
        _watched.add(watch)

    def notices(
        self, state_path: Path, app_id: str, on_problem: Callable[[str], None]
    ) -> "_Notices":
        return _Notices()

    def sandbox_problem(self, pid: int) -> Problem | None:
        """Not yet, so nothing: Chromium's sandbox on a Mac is Seatbelt, which /proc doesn't
        show (Q_sandbox_check)."""
        return None

    def write_launcher(self, app_id: str) -> None:
        """Not yet: until Horda is an app bundle, the Dock calls it Python, with Python's icon
        (Q_app_bundle)."""


class _Notices:
    """None yet (Q_notifications): the switches turn, and are kept until Horda ends, but a bell
    shows nothing."""

    def __init__(self) -> None:
        self.on = False
        self.critical = False

    def set_on(self, on: bool) -> None:
        self.on = on

    def set_critical(self, on: bool) -> None:
        self.critical = on

    def send(self, key: object, title: str, body: str, on_click: Callable[[str], None]) -> None:
        if self.on:
            logging.getLogger(__name__).info("a bell's notification: not yet on a Mac")

    def withdraw(self) -> None:
        pass

    def end(self) -> None:
        pass
