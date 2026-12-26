"""A server in a VM whose page a tab shows, code-server's or Orca's: a port of the client machine
that leads to it, for as long as anybody wants it."""

from collections.abc import Callable
from functools import partial
from typing import Generic, Protocol, TypeVar

from PySide6.QtCore import QTimer

from horda import process
from horda.way import Way

RETRY_SECONDS = 3

# What a server says of itself has a few lines. It is read on the main loop, so not much more.
MOST_SAID = 65536

T = TypeVar("T")


class Place(Protocol):
    """Where a server listens, as the VM said it, and checked."""

    @property
    def host(self) -> str:
        """How it is reached from inside the VM, with brackets if it is IPv6."""

    @property
    def port(self) -> int: ...


P = TypeVar("P", bound=Place)


class Server(Generic[P]):
    """The way to it. Connects again by itself. Horda doesn't start it: it is a service in the
    VM."""

    def __init__(
        self,
        way: Way,
        command: str,
        parse: Callable[[bytes], P],
        pick: Callable[[P], int],
    ) -> None:
        """`command` asks the VM where the server is, for its login shell, and `parse` reads the
        answer; it raises ValueError, with a message for the user, if there is no server to get to.
        `pick` gives the port of the client machine that leads there, and may raise ValueError
        too."""
        self.vm = way.vm
        self._way = way
        self._command = command
        self._parse = parse
        self._pick = pick
        self.port = 0
        """The port of the client machine, there once `connected` was true."""
        self.settings: P | None = None
        """There once `connected` was true."""
        self.connected = False
        self.problem: str | None = None
        """Why there is no connection, if it was tried."""
        self._listeners: list[Callable[[], None]] = []
        self._attempt = 0
        self._stop: Callable[[], None] | None = None
        self._retry = QTimer(singleShot=True, interval=RETRY_SECONDS * 1000)
        """Connects again once it fires."""
        self._retry.timeout.connect(self._connect)
        self._fresh = False
        """Whether `settings` were read for this connection and nobody used them yet."""

    @property
    def origin(self) -> str:
        """The start of its page's address here."""
        return f"http://127.0.0.1:{self.port}"

    def listen(self, on_change: Callable[[], None]) -> Callable[[], None]:
        """Connects, and calls back when `connected` or `problem` changed. Returns what ends it."""
        self._listeners.append(on_change)
        if len(self._listeners) == 1:
            self._connect()

        def stop() -> None:
            self._listeners.remove(on_change)
            if not self._listeners:
                self._disconnect()

        return stop

    def read_settings(self, on_read: Callable[[P], None], *, strict: bool = False) -> None:
        """Calls back with what the VM says now: the user may have changed it since Horda connected.
        Only while connected, and not at all if the connection ends first.

        If the server listens elsewhere now, connects anew instead, and the listeners hear of it.
        If the VM doesn't answer, what it said when Horda connected is used. So it is if it says now
        that there is no server to get to, as the user may be in the middle of editing a config; but
        with `strict` the connection ends then, with that as its `problem`, and is tried again.
        """
        assert self.connected and self.settings is not None
        if self._fresh:
            self._fresh = False
            on_read(self.settings)
            return
        on_answer = self._unless_stopped(partial(self._read_again, on_read, strict))
        self._way.ask(self._command, on_answer, most=MOST_SAID)

    def _read_again(
        self, on_read: Callable[[P], None], strict: bool, answer: process.Answer
    ) -> None:
        assert self.settings is not None
        try:
            settings = self.settings if answer.error else self._parse(answer.output)
        except ValueError as e:
            if strict:
                self._disconnect()
                self._lost(str(e))
                return
            # Broken since then, maybe while the user edits it; the server read it before that.
            settings = self.settings
        if (settings.host, settings.port) != (self.settings.host, self.settings.port):
            # The port leads to where the server was.
            self._disconnect()
            self._tell()
            if self._listeners:
                self._connect()
            return
        self.settings = settings
        on_read(settings)

    def _connect(self) -> None:
        self._attempt += 1
        on_answer = self._unless_stopped(self._got_settings)
        self._way.ask(self._command, on_answer, most=MOST_SAID)

    def _unless_stopped(self, callback: Callable[[T], None]) -> Callable[[T], None]:
        """Drops the answer if nobody waits for this attempt any more."""
        attempt = self._attempt

        def call(answer: T) -> None:
            if attempt == self._attempt:
                callback(answer)

        return call

    def _got_settings(self, answer: process.Answer) -> None:
        if answer.error is not None:
            self._lost(answer.error)
            return
        try:
            self.settings = self._parse(answer.output)
            self.port = self._pick(self.settings)
            self._stop = self._way.dig(
                self.port, self.settings.host, self.settings.port,
                self._unless_stopped(self._forwarded), self._unless_stopped(self._lost),
            )  # fmt: skip
        except ValueError as e:
            self._lost(str(e))
            return
        self._fresh = True

    def _forwarded(self, port: int) -> None:
        self.connected, self.problem = True, None
        self._tell()

    def _lost(self, reason: str) -> None:
        self._attempt += 1  # what this attempt still has on its way is dropped
        self._stop = None
        self.connected, self.problem = False, reason or "the connection ended"
        self._retry.start()
        self._tell()

    def _disconnect(self) -> None:
        self._attempt += 1
        self.connected, self.problem = False, None
        if self._stop is not None:
            self._stop()
            self._stop = None
        self._retry.stop()

    def _tell(self) -> None:
        for on_change in list(self._listeners):
            on_change()
