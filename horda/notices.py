"""Desktop notifications of the bells rung while Horda's window doesn't have the focus, through the
desktop's notification server: D_bell_notices, R_gnome_notifications."""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from horda import dbus, state

SERVER = "org.freedesktop.Notifications"
"""The server's name on the session bus, and its interface's."""

PATH = "/org/freedesktop/Notifications"

NORMAL, CRITICAL = 1, 2
"""The urgency hint's values, from the Desktop Notifications spec."""

CLICK = "default"
"""The action of a click on the notification itself, which no button shows."""

SIGNALS = ("ActivationToken", "ActionInvoked", "NotificationClosed")

_ENTITIES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&apos;", '"': "&quot;"}
_ESCAPED = re.compile("[&<>'\"\x01-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f]")


def markup(text: str) -> str:
    """Plain text as markup that shows it, as GLib's markup_escape_text makes it: a control
    character other than a tab or a line break as a character reference, which GLib's parser
    takes, and GNOME's with it."""
    return _ESCAPED.sub(lambda m: _ENTITIES.get(m[0]) or f"&#x{ord(m[0]):x};", text)


@dataclass(eq=False)
class _Notice:
    key: object
    on_click: Callable[[str], None]
    id: int = 0
    """The server's, once it answered; 0 until then."""
    server: str = ""
    """The unique name of the server that answered, which alone tells of it."""
    token: str = ""
    """What lets the window take the focus, as the server gives it before it tells of a click."""
    withdrawn: bool = False
    """Taken back before the server answered: closed once it does."""


class Notices:
    """A bell's notification: on until the user turns it off in the preferences, and a critical
    one, which GNOME shows over a full-screen window and through Do Not Disturb, not until the user
    turns it on; both kept in the state file.

    One for each tab at a time, however often it rang, until `withdraw` takes them all back, as
    Horda's window has the focus again. A click on one calls its `on_click` with the token that
    lets the window take the focus. The notification names Horda by `app_id`, its desktop entry's,
    which gives it Horda's name and icon, and its server forgets it once Horda ends. If the server
    can't be reached, `on_problem` gets why, at each bell. Raises StateError if the file is
    unusable.
    """

    def __init__(self, state_path: Path, app_id: str, on_problem: Callable[[str], None]) -> None:
        self._path = state_path
        self._app_id = app_id
        self._on_problem = on_problem
        saved = state.read(state_path)
        self.on = saved.notify_of_bells
        """Whether a bell shows a notification."""
        self.critical = saved.bell_notices_critical
        """Whether it is a critical one."""
        self._out: list[_Notice] = []
        """Those sent and not closed yet, withdrawn or not."""
        self._bus: dbus.Bus | None = None
        self._subscriptions: list[Callable[[], None]] = []

    def set_on(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if on == self.on:
            return
        self.on = on
        state.update(self._path, lambda saved: replace(saved, notify_of_bells=on))

    def set_critical(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if on == self.critical:
            return
        self.critical = on
        state.update(self._path, lambda saved: replace(saved, bell_notices_critical=on))

    def send(self, key: object, title: str, body: str, on_click: Callable[[str], None]) -> None:
        """A notification, unless one for `key` is out already, or the user turned them off.
        `title` and `body` are plain text, a VM's too: GNOME takes the body for markup, so it goes
        escaped. `on_click` gets the token for the focus, empty if the server gave none."""
        if not self.on or any(notice.key is key and not notice.withdrawn for notice in self._out):
            return
        bus = self._connect()
        if bus is None:
            return
        notice = _Notice(key, on_click)
        self._out.append(notice)
        hints = {
            "desktop-entry": ("s", self._app_id),
            "urgency": ("y", CRITICAL if self.critical else NORMAL),
        }
        sent = ("Horda", 0, "", title, markup(body), [CLICK, "Show"], hints, -1)
        bus.call(
            SERVER, PATH, SERVER, "Notify", "susssasa{sv}i", sent,
            lambda reply: self._sent(reply, notice),
        )  # fmt: skip

    def withdraw(self) -> None:
        """Takes back every notification that is out; one the server didn't answer for yet, once
        it does."""
        for notice in self._out:
            notice.withdrawn = True
            if notice.id:
                self._close(notice.id)
        self._out = [notice for notice in self._out if not notice.id]

    def end(self) -> None:
        """Withdraws them all, and hears nothing more of the server, as the window closes."""
        self.withdraw()
        for unsubscribe in self._subscriptions:
            unsubscribe()
        self._subscriptions = []

    def _connect(self) -> dbus.Bus | None:
        """The session bus, and the server's signals on it, the first time and once it was lost;
        None if it can't be reached."""
        if self._bus is None or self._bus.closed:
            try:
                bus = dbus.shared("SESSION")
            except OSError as e:
                self._on_problem(str(e))
                return None
            self._subscriptions = [
                bus.subscribe(SERVER, SERVER, signal, PATH, self._signalled) for signal in SIGNALS
            ]
            self._bus = bus
        return self._bus

    def _sent(self, reply: dbus.Reply, notice: _Notice) -> None:
        if reply.error is not None:
            self._out.remove(notice)
            self._on_problem(reply.error)
            return
        (notice.id,) = reply.body
        notice.server = reply.sender
        if notice.withdrawn:
            self._out.remove(notice)
            self._close(notice.id)

    def _close(self, notice_id: int) -> None:
        if self._bus is not None:
            self._bus.call(
                SERVER, PATH, SERVER, "CloseNotification", "u", (notice_id,), self._closed
            )

    def _closed(self, reply: dbus.Reply) -> None:
        """The spec lets the server answer with an error for a notification that is gone, as
        once the user clicked or dismissed it."""
        if reply.error is not None:
            logging.getLogger(__name__).info("a notification to close was gone: %s", reply.error)

    def _signalled(self, signal: dbus.Signal) -> None:
        """A click on a notification of Horda's, the token for the focus before it, or that the
        notification is gone. The server sends them to Horda alone; one that another connection
        sends is no server's."""
        notice_id, said = signal.body
        notice = next(
            (each for each in self._out if each.id == notice_id and each.server == signal.sender),
            None,
        )
        if notice is None:
            return
        if signal.member == "ActivationToken":
            notice.token = said
        elif signal.member == "ActionInvoked" and said == CLICK:
            notice.on_click(notice.token)
        elif signal.member == "NotificationClosed":
            self._out.remove(notice)
