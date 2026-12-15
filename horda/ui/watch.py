"""Watching every key and click of a window, before any widget in it gets them."""

import shiboken6
from PySide6.QtCore import QObject
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QWidget


def follow_window(widget: QWidget, watcher: QObject, watched: QWindow | None) -> QWindow | None:
    """Puts `watcher`, an event filter, on the window that `widget` is in now, and takes it off
    `watched`, the one it was on, if that is another one that is still there. Returns the window
    it is on now, if any.

    Called whenever `widget` is shown: Qt makes the window anew, hidden and shown again, as the
    first web view comes into it, whose drawing needs another kind of surface. A key comes to the
    window before it comes to a widget, also to the page in a web view. Not the application's
    filter, which sees Qt Quick's own objects inside Qt WebEngine too, and PySide crashes on those.
    """
    window = widget.window().windowHandle()
    if window is watched:
        return watched
    if watched is not None and shiboken6.isValid(watched):
        watched.removeEventFilter(watcher)
    if window is not None:
        window.installEventFilter(watcher)
    return window
