"""Calls made later on Qt's main loop: soon, after a while, or from another thread.

Each call that `soon` and `after` arrange can be stopped by what they return; each is made once.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

_running: set[QTimer] = set()
"""Timers that wait: a QTimer that nothing holds is collected, and never fires."""


def soon(call: Callable[[], None]) -> Callable[[], None]:
    """Calls it once the main loop has handled what is waiting, never at once. Returns what stops
    it."""
    return _start(0, Qt.TimerType.CoarseTimer, call)


def after(seconds: int, call: Callable[[], None]) -> Callable[[], None]:
    """Calls it once, after so many seconds, give or take one, so that the computer wakes up for
    it along with other timers. Returns what stops it."""
    return _start(seconds * 1000, Qt.TimerType.VeryCoarseTimer, call)


def _start(msec: int, kind: Qt.TimerType, call: Callable[[], None]) -> Callable[[], None]:
    timer = QTimer()
    timer.setSingleShot(True)
    timer.setTimerType(kind)

    def fired() -> None:
        _running.discard(timer)
        call()

    def stop() -> None:
        timer.stop()
        _running.discard(timer)

    timer.timeout.connect(fired)
    _running.add(timer)
    timer.start(msec)
    return stop


class _Mailbox(QObject):
    """Lives on the main thread, so what is posted to it from another arrives there."""

    posted = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.posted.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _deliver(self, call: Callable[[], None]) -> None:
        call()


# Made as this module is first imported, which the main thread does.
_mailbox = _Mailbox()


def from_thread(call: Callable[[], None]) -> None:
    """From any thread: calls it on the main loop, after what is waiting there. Not QTimer, which
    a thread without a loop of its own can't run."""
    _mailbox.posted.emit(call)
