"""A desktop's notification server on the tests' own D-Bus, as GNOME Shell is one on a desktop's:
what Horda asks of it, and a user's click on a notification."""

from dataclasses import dataclass
from typing import Any

from jeepney import DBusAddress, HeaderFields, Message, new_error, new_method_return, new_signal

from horda.dbus import Bus, Reply
from horda.notices import PATH, SERVER
from tests.support.desktop import wait_until

_SIGNATURES = {"Notify": "susssasa{sv}i", "CloseNotification": "u"}
"""What each method takes, as GNOME Shell's server says it: GDBus refuses a call of other types."""

_DO_NOT_QUEUE, _PRIMARY_OWNER = 4, 1
"""RequestName's flag and answer, from the D-Bus spec."""

_DISMISSED = 2
"""NotificationClosed's reason for one that the user closed, from the Desktop Notifications spec."""


@dataclass(frozen=True)
class Notification:
    id: int
    app: str
    title: str
    body: str
    actions: list[str]
    hints: dict[str, tuple[str, Any]]
    """Each hint's type, as D-Bus writes it, and its value."""
    sender: str


class NotificationServer:
    """Holds the server's name on a connection of its own, as another program would. `shown` has
    the notifications that are open, by their id, and `closed` the ids of those the app closed,
    in that order."""

    def __init__(self) -> None:
        self._bus = Bus("SESSION", on_call=self._called)
        (answer,) = self._ask("RequestName", "su", (SERVER, _DO_NOT_QUEUE))
        assert answer == _PRIMARY_OWNER, "another notification server is on the tests' bus"
        self.shown: dict[int, Notification] = {}
        self.closed: list[int] = []
        self.sent = 0
        """How many notifications it was sent."""

    def stop(self) -> None:
        self._ask("ReleaseName", "s", (SERVER,))
        self._bus.close()

    def only(self) -> Notification:
        """The one notification that is open."""
        (notification,) = self.shown.values()
        return notification

    def click(self, notification: Notification, token: str) -> None:
        """What GNOME Shell does as the user clicks a notification that has a default action: it
        gives the app a token for the focus, tells of the click, and closes the notification."""
        self._signal(notification, "ActivationToken", "us", (notification.id, token))
        self._signal(notification, "ActionInvoked", "us", (notification.id, "default"))
        del self.shown[notification.id]
        self._signal(notification, "NotificationClosed", "uu", (notification.id, _DISMISSED))

    def _called(self, call: Message) -> None:
        fields = call.header.fields
        method, sender = fields.get(HeaderFields.member), fields[HeaderFields.sender]
        signature = fields.get(HeaderFields.signature, "")
        if _SIGNATURES.get(method) != signature:
            said = f"{method} takes ({_SIGNATURES.get(method)}), not ({signature})"
            self._bus.send(new_error(call, "org.freedesktop.DBus.Error.InvalidArgs", "s", (said,)))
        elif method == "Notify":
            app, replaces, _, title, body, actions, hints, _ = call.body
            assert replaces == 0
            self.sent += 1
            shown = Notification(self.sent, app, title, body, actions, hints, sender)
            self.shown[shown.id] = shown
            self._bus.send(new_method_return(call, "u", (shown.id,)))
        else:
            (closed,) = call.body
            self.closed.append(closed)
            self.shown.pop(closed, None)
            self._bus.send(new_method_return(call))

    def _signal(self, notification: Notification, name: str, signature: str, body: tuple) -> None:
        """To the app that sent the notification alone, as GNOME Shell sends it."""
        signal = new_signal(DBusAddress(PATH, interface=SERVER), name, signature, body)
        signal.header.fields[HeaderFields.destination] = notification.sender
        self._bus.send(signal)

    def _ask(self, method: str, signature: str, body: tuple) -> tuple[Any, ...]:
        """Of the bus itself."""
        replies: list[Reply] = []
        bus = "org.freedesktop.DBus"
        self._bus.call(bus, "/org/freedesktop/DBus", bus, method, signature, body, replies.append)
        wait_until(lambda: replies)
        assert replies[0].error is None, replies[0].error
        return replies[0].body
