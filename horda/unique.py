"""One Horda for each user: a second start shows the first one's window and ends, through D-Bus,
as a GTK app does."""

import logging
import os
from collections.abc import Callable

from gi.repository import Gio, GLib

RAISE = "raise"
"""The action that shows the window: its parameter is the token of the start that asks."""

TOKEN = "XDG_ACTIVATION_TOKEN"
"""Where a launcher puts the token that lets the window it starts take the focus, and where Qt's
Wayland looks for one as a window asks for the focus (R_qt_webengine)."""


class Unique:
    """Horda's application id on the session bus. The first start holds it. A later one asks the
    first to show its window and hands on its own token: mutter gives the focus to a window that
    asks with the token of a start made from another app, and none to one that asks with a token
    of its own while another app has the focus (R_qt_webengine)."""

    def __init__(self, app_id: str) -> None:
        self._app = Gio.Application(application_id=app_id, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self._raise = Gio.SimpleAction(name=RAISE, parameter_type=GLib.VariantType("s"))
        self._app.add_action(self._raise)
        try:
            self._app.register()
        except GLib.Error as e:
            logging.getLogger(__name__).warning("a second Horda may start: %s", e.message)
        self.remote: bool = self._app.get_is_registered() and self._app.get_is_remote()
        """Whether another Horda holds the id."""

    def ask_first(self) -> None:
        """Asks the Horda that holds the id to show its window, with this start's token, if the
        launcher gave it one."""
        self._app.activate_action(RAISE, GLib.Variant("s", os.environ.get(TOKEN, "")))
        connection = self._app.get_dbus_connection()
        if connection is not None:
            connection.flush_sync(None)

    def on_raise(self, show: Callable[[str], None]) -> None:
        """In the Horda that holds the id: `show` is called with each later start's token, empty if
        it had none."""
        self._raise.connect("activate", lambda _, token: show(token.get_string()))
