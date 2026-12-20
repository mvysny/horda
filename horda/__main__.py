"""Starts the app: `bin/horda`, or `python3 -m horda` in the checkout."""

import sys
from pathlib import Path

from PySide6.QtCore import QAbstractEventDispatcher, QStandardPaths
from PySide6.QtWidgets import QApplication

from horda.gpu import Gpu
from horda.state import StateError
from horda.ui.window import Window  # and with it Qt WebEngine, before the QApplication is made
from horda.unique import Unique

APP_ID = "local.Horda"


def main() -> None:
    state = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericStateLocation)
    state_path = Path(state) / "horda" / "state.json"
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
    unique.on_raise(window.come_forward)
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


if __name__ == "__main__":
    main()
