"""A thread for what waits: for a disk, or for a VM in the middle of a copy. The main loop never
does."""

import atexit
from collections.abc import Callable
from queue import SimpleQueue
from threading import Thread
from typing import Any, TypeVar

from PySide6.QtCore import QObject, QTimer

T = TypeVar("T")

LAST_SECONDS = 2
"""How long Horda's end waits for what is under way to clean up after itself."""

_MAIN = QObject()
"""Made on the main thread, which imports this: what the thread tells is posted to its loop, also
once the worker is gone (R_qt_webengine)."""


class Worker:
    """Does one piece of work after the other, in the order they came. What each comes to is told
    on the main loop, unless the worker was ended meanwhile."""

    def __init__(self) -> None:
        self._work: SimpleQueue[Callable[[], None] | None] = SimpleQueue()
        self._ended = False
        # A daemon, as a disk on the network may never answer, and Horda has to end all the same.
        self._thread = Thread(target=self._run, name="horda-files", daemon=True)
        self._thread.start()

    def do(
        self,
        work: Callable[[], T],
        on_done: Callable[[T], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        """Runs `work` on the thread, and then one of the others on the main loop."""

        def run() -> None:
            try:
                came_to = work()
            except Exception as e:
                self.tell(on_error, e)
            else:
                self.tell(on_done, came_to)

        self._work.put(run)

    def tell(self, call: Callable[..., None], *args: Any) -> None:
        """From the thread: calls it on the main loop, unless the worker was ended by then."""

        def run() -> None:
            if not self._ended:
                call(*args)

        QTimer.singleShot(0, _MAIN, run)

    def end(self, then: Callable[[], None] = lambda: None) -> None:
        """Nothing is told any more, and the thread ends after what is under way, which the caller
        has stopped. It isn't waited for, but at Horda's own end for a moment. Once it ended, or
        that moment is over, `then` is called, on the main loop if that still runs."""
        if self._ended:
            return
        self._ended = True

        def over() -> None:
            atexit.unregister(last)
            then()

        def last() -> None:
            self._thread.join(LAST_SECONDS)
            then()

        atexit.register(last)
        self._work.put(lambda: QTimer.singleShot(0, _MAIN, over))
        self._work.put(None)

    def _run(self) -> None:
        while (work := self._work.get()) is not None:
            work()
