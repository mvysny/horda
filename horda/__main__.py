"""Starts the app: `bin/horda`, or `python3 -m horda` in the checkout."""

import os
import sys
from pathlib import Path

from gi.repository import GLib
from PySide6.QtCore import QAbstractEventDispatcher
from PySide6.QtWidgets import QApplication

from horda.gpu import Gpu
from horda.state import StateError
from horda.ui.window import Window  # and with it Qt WebEngine, before the QApplication is made
from horda.unique import TOKEN, Unique

APP_ID = "local.Horda"


def main() -> None:
    state_path = Path(GLib.get_user_state_dir()) / "horda" / "state.json"
    unique = Unique(APP_ID)
    if unique.remote:
        unique.ask_first()
        return
    app = QApplication([sys.argv[0], *chromium_flags(state_path)])
    app.setApplicationName("Horda")
    app.setDesktopFileName(APP_ID)
    check_loop()
    window = Window(state_path)
    sys.excepthook = window.bug  # in a toast, rather than only where nobody looks
    unique.on_raise(lambda token: _raise(window, token))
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


def _raise(window: Window, token: str) -> None:
    """Shows the window, and asks for the focus with the token of the start that asked: Qt's
    Wayland takes it from the environment, once (R_qt_webengine)."""
    if token:
        os.environ[TOKEN] = token
    window.showNormal() if window.isMinimized() else window.show()
    window.raise_()
    window.activateWindow()


if __name__ == "__main__":
    main()
