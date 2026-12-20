"""The tests of what only a Mac can tell of horda.mac, which CI's macOS job runs (D_host). None of
tests/'s stand-ins: those need mutter and D-Bus, which a Mac has neither of."""

from PySide6.QtWidgets import QApplication

import horda.ui  # noqa: F401  Qt WebEngine, before the QApplication is made

# Once for all the tests, as Qt allows only one: Cocoa's, as Horda's own is on a Mac.
_app = QApplication(["horda-mac-tests"])
