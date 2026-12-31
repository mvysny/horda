"""Starts the app: `bin/horda`, or `python3 -m horda` in the checkout."""

import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from horda import flatpak
from horda.gpu import Gpu
from horda.state import StateError
from horda.ui.window import Window  # and with it Qt WebEngine, before the QApplication is made
from horda.unique import Unique

APP_ID = flatpak.ID or "local.Horda"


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
    window = Window(state_path)
    sys.excepthook = window.bug  # in a toast, rather than only where nobody looks
    unique.on_raise(window.come_forward)
    window.showMaximized()  # see D_maximized
    sys.exit(app.exec())


def chromium_flags(state_path: Path) -> list[str]:
    """What Qt WebEngine passes on to Chromium: whether it draws with the GPU, see horda.gpu.
    With a state file that is unusable, as before; the window then says what is wrong."""
    try:
        return Gpu(state_path).flags()
    except StateError:
        return []


if __name__ == "__main__":
    main()
