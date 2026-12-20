"""Whether a connection still answers after this computer woke up from a suspend, which
`HOST.watch_wake` tells of (horda.host)."""

from collections.abc import Callable

from PySide6.QtCore import QTimer


class Quiet:
    """Whether a connection still answers after this computer woke up: `woken` gives it `seconds`,
    unless it has them already, and `heard`, which its next line calls, ends them; once they
    passed with nothing heard, `on_quiet` is called, to make the connection anew. A connection
    that died in the suspend would otherwise keep those that wait for it until ssh noticed, 15
    seconds (R_ssh_master). Every callback is on the main loop."""

    def __init__(self, seconds: int, on_quiet: Callable[[], None]) -> None:
        self._timer = QTimer(singleShot=True, interval=seconds * 1000)
        self._timer.timeout.connect(on_quiet)

    @property
    def waiting(self) -> bool:
        """Whether it waits for the connection to say something."""
        return self._timer.isActive()

    def woken(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def heard(self) -> None:
        """The connection said something, or is gone: nothing more to wait for."""
        self._timer.stop()
