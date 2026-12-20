"""This computer waking up from a suspend, as logind tells of it, and whether a connection still
answers after it."""

import logging
from collections.abc import Callable

from gi.repository import Gio, GLib

from horda import later

_LOGIND = "org.freedesktop.login1"


def watch(on_woken: Callable[[], None]) -> Callable[[], None]:
    """Calls `on_woken` each time this computer has woken up, on GTK's main loop. Returns what
    stops it. Without logind, as in a container, it never calls.
    """
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    except GLib.Error as e:
        logging.getLogger(__name__).info("no wake-ups to watch for: %s", e.message)
        return lambda: None

    def signalled(*args: object) -> None:
        parameters = args[5]
        assert isinstance(parameters, GLib.Variant)
        if not parameters.unpack()[0]:  # true before the suspend, false after it
            on_woken()

    subscription = bus.signal_subscribe(
        _LOGIND, f"{_LOGIND}.Manager", "PrepareForSleep", "/org/freedesktop/login1",
        None, Gio.DBusSignalFlags.NONE, signalled,
    )  # fmt: skip
    return lambda: bus.signal_unsubscribe(subscription)


class Quiet:
    """Whether a connection still answers after this computer woke up: `woken` gives it `seconds`,
    unless it has them already, and `heard`, which its next line calls, ends them; once they
    passed with nothing heard, `on_quiet` is called, to make the connection anew. A connection
    that died in the suspend would otherwise keep those that wait for it until ssh noticed, 15
    seconds (R_ssh_master). Every callback is on the main loop."""

    def __init__(self, seconds: int, on_quiet: Callable[[], None]) -> None:
        self._seconds = seconds
        self._on_quiet = on_quiet
        self._stop: Callable[[], None] | None = None

    @property
    def waiting(self) -> bool:
        """Whether it waits for the connection to say something."""
        return self._stop is not None

    def woken(self) -> None:
        if self._stop is None:
            self._stop = later.after(self._seconds, self._quiet)

    def heard(self) -> None:
        """The connection said something, or is gone: nothing more to wait for."""
        if self._stop is not None:
            self._stop()
            self._stop = None

    def _quiet(self) -> None:
        self._stop = None
        self._on_quiet()
