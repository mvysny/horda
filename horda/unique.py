"""One Horda for each user: a second start shows the first one's window and ends, through a local
socket in the user's runtime folder."""

import logging
import os
from collections.abc import Callable

from PySide6.QtCore import QLockFile, QStandardPaths
from PySide6.QtNetwork import QLocalServer, QLocalSocket

TOKEN = "XDG_ACTIVATION_TOKEN"
"""Where a launcher puts the token that lets the window it starts take the focus, and where Qt's
Wayland looks for one as a window asks for the focus (R_qt_webengine)."""

LOCK_MSEC = 10_000
"""How long a start waits for another one that is still making its window."""

_MOST_TOKEN = 4096
"""What a later start may send; a token is far shorter."""


class Unique:
    """The first start listens on a socket named after the app id, in the runtime folder, which
    only the user may enter. A later one connects, hands on its own token, and ends: mutter gives
    the focus to a window that asks with the token of a start made from another app, and none to
    one that asks with a token of its own while another app has the focus (R_qt_webengine).

    A lock is held from the look for a first start until this one listens, if it is the first: so
    two that start together don't both stay. A socket that a Horda left as it crashed answers
    nobody; the first start takes its place."""

    def __init__(self, app_id: str) -> None:
        runtime = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
        self._path = os.path.join(runtime, app_id)
        self._lock = QLockFile(self._path + ".lock")
        if not self._lock.tryLock(LOCK_MSEC):
            logging.getLogger(__name__).warning("a second Horda may start: the lock is taken")
        self._first = QLocalSocket()
        self._first.connectToServer(self._path)
        self.remote: bool = self._first.waitForConnected(1000)
        """Whether another Horda is there."""
        if self.remote:
            self._lock.unlock()
        self._server: QLocalServer | None = None
        self._show: Callable[[str], None] = lambda token: None

    def ask_first(self) -> None:
        """Asks the Horda that is there to show its window, with this start's token, if the
        launcher gave it one."""
        self._first.write(os.environ.get(TOKEN, "").encode() + b"\n")
        self._first.waitForBytesWritten(1000)
        self._first.disconnectFromServer()

    def on_raise(self, show: Callable[[str], None]) -> None:
        """In the first Horda, once Qt's application is there, which a server needs: listens, and
        `show` is called with each later start's token, empty if it had none."""
        self._show = show
        QLocalServer.removeServer(self._path)
        self._server = QLocalServer()
        self._server.newConnection.connect(self._connected)
        if not self._server.listen(self._path):
            logging.getLogger(__name__).warning(
                "a second Horda may start: %s", self._server.errorString()
            )
        self._lock.unlock()

    def _connected(self) -> None:
        assert self._server is not None
        while (later := self._server.nextPendingConnection()) is not None:
            later.readyRead.connect(lambda later=later: self._read(later))
            later.disconnected.connect(later.deleteLater)

    def _read(self, later: QLocalSocket) -> None:
        if later.canReadLine():
            token = bytes(later.readLine(_MOST_TOKEN).data()).decode(errors="replace").strip()
            later.disconnectFromServer()
            self._show(token)
        elif later.bytesAvailable() > _MOST_TOKEN:
            later.disconnectFromServer()
