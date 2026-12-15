"""Starts the app: `bin/horda`, or `python3 -m horda` in the checkout."""

import logging
import sys
from pathlib import Path

from gi.repository import Gio, GLib
from PySide6.QtCore import QAbstractEventDispatcher
from PySide6.QtWidgets import QApplication

from horda.gpu import Gpu
from horda.state import StateError
from horda.ui.window import Window  # and with it Qt WebEngine, before the QApplication is made

APP_ID = "local.Horda"


def main() -> None:
    state_path = Path(GLib.get_user_state_dir()) / "horda" / "state.json"
    # One Horda: a second start shows the window of the first, through D-Bus, as GTK apps do.
    unique = Gio.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
    try:
        unique.register()
    except GLib.Error as e:
        logging.getLogger(__name__).warning("a second Horda may start: %s", e.message)
    if unique.get_is_registered() and unique.get_is_remote():
        sys.exit(unique.run([]))
    app = QApplication([sys.argv[0], *chromium_flags(state_path)])
    app.setApplicationName("Horda")
    app.setDesktopFileName(APP_ID)
    check_loop()
    window = Window(state_path)
    unique.connect("activate", lambda _: _raise(window))
    window.show()
    sys.exit(app.exec())


def chromium_flags(state_path: Path) -> list[str]:
    """What Qt WebEngine passes on to Chromium: whether it draws with the GPU, see horda.gpu.
    With a state file that is unusable, as before; the window then says what is wrong."""
    try:
        return Gpu(state_path).flags()
    except StateError:
        return []


def check_loop() -> None:
    """Horda runs its programs, ssh above all, through GLib, see horda.process: that works only
    where Qt's loop is GLib's, as on Linux it is unless QT_NO_GLIB says otherwise."""
    dispatcher = QAbstractEventDispatcher.instance()
    name = "" if dispatcher is None else dispatcher.metaObject().className()
    if "Glib" not in name:
        sys.exit(
            f"Horda needs Qt's event loop to be GLib's, not {name or 'none'}: unset QT_NO_GLIB"
        )


def _raise(window: Window) -> None:
    window.showNormal() if window.isMinimized() else window.show()
    window.raise_()
    window.activateWindow()


if __name__ == "__main__":
    main()
