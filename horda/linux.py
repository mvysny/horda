"""Linux's way with what Horda needs of this computer, see horda.host: logind's wake-ups and the
desktop's notification server over D-Bus, pidfds, /proc, and GNOME's desktop entry."""

import logging
import os
import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSocketNotifier

from horda import dbus, desktop_entry, flatpak, sandbox, tab_keys
from horda.notices import Notices

assert sys.platform == "linux"  # and mypy checks the rest as on Linux alone, see D_host

_LOGIND = "org.freedesktop.login1"

_watched: set[QSocketNotifier] = set()
"""Each program's watch until it ended: one that nothing holds is collected, and never fires."""


class Linux:
    fallback_font = "Monospace 10"
    """VTE's own, see R_vte. Not GNOME's, which Qt doesn't give (R_qt_fonts), and which the
    preferences pick from all the same."""

    keys = tab_keys.LINUX

    def watch_wake(self, on_woken: Callable[[], None]) -> Callable[[], None]:
        """As logind tells of it. Without logind, as in a container, it never calls."""
        try:
            bus = dbus.shared("SYSTEM")
        except OSError as e:
            logging.getLogger(__name__).info("no wake-ups to watch for: %s", e)
            return lambda: None

        def signalled(signal: dbus.Signal) -> None:
            if not signal.body[0]:  # true before the suspend, false after it
                on_woken()

        return bus.subscribe(
            _LOGIND, f"{_LOGIND}.Manager", "PrepareForSleep", "/org/freedesktop/login1", signalled
        )

    def watch_end(self, pid: int, on_ended: Callable[[], None]) -> None:
        """Through a pidfd, which is readable once the program ended (D_qt_not_glib, R_pty)."""
        pidfd = os.pidfd_open(pid)
        watch = QSocketNotifier(pidfd, QSocketNotifier.Type.Read)

        def ended() -> None:
            watch.setEnabled(False)
            _watched.discard(watch)
            os.close(pidfd)
            on_ended()

        watch.activated.connect(ended)
        _watched.add(watch)

    def notices(self, state_path: Path, app_id: str, on_problem: Callable[[str], None]) -> Notices:
        return Notices(state_path, app_id, on_problem)

    def sandbox_problem(self, pid: int) -> sandbox.Problem | None:
        return sandbox.problem(pid)

    def write_launcher(self, app_id: str) -> None:
        if flatpak.ID is None:  # else the package brings the entry, and this one nobody would see
            desktop_entry.write(app_id)
