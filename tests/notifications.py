"""A desktop's notification server on the tests' own D-Bus, as GNOME Shell is one on a desktop's:
what Horda asks of it, and a user's click on a notification."""

import os
from dataclasses import dataclass

from gi.repository import Gio, GLib

from horda.notices import PATH, SERVER

_INTERFACE = f"""<node><interface name="{SERVER}">
  <method name="Notify">
    <arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
    <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
    <arg type="a{{sv}}" direction="in"/><arg type="i" direction="in"/>
    <arg type="u" direction="out"/>
  </method>
  <method name="CloseNotification"><arg type="u" direction="in"/></method>
</interface></node>"""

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
    hints: dict[str, object]
    sender: str


class NotificationServer:
    """Holds the server's name on a connection of its own, as another program would. `shown` has
    the notifications that are open, by their id, and `closed` the ids of those the app closed,
    in that order."""

    def __init__(self) -> None:
        flags = (
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
            | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        )
        self._bus = Gio.DBusConnection.new_for_address_sync(
            os.environ["DBUS_SESSION_BUS_ADDRESS"], flags, None, None
        )
        interface = Gio.DBusNodeInfo.new_for_xml(_INTERFACE).interfaces[0]
        self._object = self._bus.register_object(PATH, interface, self._called, None, None)
        (answer,) = self._call("RequestName", GLib.Variant("(su)", (SERVER, _DO_NOT_QUEUE)))
        assert answer == _PRIMARY_OWNER, "another notification server is on the tests' bus"
        self.shown: dict[int, Notification] = {}
        self.closed: list[int] = []
        self.sent = 0
        """How many notifications it was sent."""

    def stop(self) -> None:
        self._call("ReleaseName", GLib.Variant("(s)", (SERVER,)))
        self._bus.unregister_object(self._object)
        self._bus.close_sync(None)

    def only(self) -> Notification:
        """The one notification that is open."""
        (notification,) = self.shown.values()
        return notification

    def click(self, notification: Notification, token: str) -> None:
        """What GNOME Shell does as the user clicks a notification that has a default action: it
        gives the app a token for the focus, tells of the click, and closes the notification."""
        given = GLib.Variant("(us)", (notification.id, token))
        self._signal(notification, "ActivationToken", given)
        clicked = GLib.Variant("(us)", (notification.id, "default"))
        self._signal(notification, "ActionInvoked", clicked)
        del self.shown[notification.id]
        closed = GLib.Variant("(uu)", (notification.id, _DISMISSED))
        self._signal(notification, "NotificationClosed", closed)

    def _called(self, *args: object) -> None:
        sender, method, parameters, invocation = args[1], args[4], args[5], args[6]
        assert isinstance(sender, str) and isinstance(parameters, GLib.Variant)
        assert isinstance(invocation, Gio.DBusMethodInvocation)
        if method == "Notify":
            app, replaces, _, title, body, actions, hints, _ = parameters.unpack()
            assert replaces == 0
            self.sent += 1
            shown = Notification(self.sent, app, title, body, actions, hints, sender)
            self.shown[shown.id] = shown
            invocation.return_value(GLib.Variant("(u)", (shown.id,)))
        else:
            (closed,) = parameters.unpack()
            self.closed.append(closed)
            self.shown.pop(closed, None)
            invocation.return_value(None)

    def _signal(self, notification: Notification, name: str, parameters: GLib.Variant) -> None:
        """To the app that sent the notification alone, as GNOME Shell sends it."""
        self._bus.emit_signal(notification.sender, PATH, SERVER, name, parameters)

    def _call(self, method: str, parameters: GLib.Variant) -> tuple[object, ...]:
        answer = self._bus.call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", method,
            parameters, None, Gio.DBusCallFlags.NONE, 5000, None,
        )  # fmt: skip
        unpacked: tuple[object, ...] = answer.unpack()
        return unpacked
