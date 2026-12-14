"""This computer waking up from a suspend, as logind tells of it."""

import logging
from collections.abc import Callable

from gi.repository import Gio, GLib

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
