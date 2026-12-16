"""The window and what is in it, in Qt 6 through PySide6.

Loads Qt WebEngine before any module here can make the QApplication: Qt WebEngine has to be loaded
first, as it shares its OpenGL contexts with the window's. See R_qt_webengine.
"""

from PySide6 import QtWebEngineWidgets  # noqa: F401
