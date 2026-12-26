"""When the client machine woke up from a suspend, and whether a connection still answers after
it."""

import logging
from collections.abc import Callable

from PySide6.QtCore import QTimer

from horda import dbus

_LOGIND = "org.freedesktop.login1"


def watch(on_woken: Callable[[], None]) -> Callable[[], None]:
    """Calls `on_woken` each time the client machine has woken up, on the main loop, as logind tells
    of it. Returns what stops it. Without logind, as in a container, it never calls."""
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


class Quiet:
    """Whether a connection still answers after the client machine woke up: `woken` gives it
    `seconds`, unless it has them already, and `heard`, which its next line calls, ends them; once
    they passed with nothing heard, `on_quiet` is called, to make the connection anew. A connection
    that died in the suspend would otherwise keep those that wait for it until ssh noticed, 15
    seconds (R_ssh_master). Every callback is on the main loop."""

    def __init__(self, seconds: int, on_quiet: Callable[[], None]) -> None:
        self._timer = QTimer(singleShot=True, interval=seconds * 1000)
        self._timer.timeout.connect(on_quiet)

    @property
    def waiting(self) -> bool:
        """Whether it waits for the connection to say something."""
        return self._timer.isActive()

    def woken(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def heard(self) -> None:
        """The connection said something, or is gone: nothing more to wait for."""
        self._timer.stop()
