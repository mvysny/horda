"""A connection to a D-Bus bus on Qt's main loop. jeepney makes the messages and reads them:
PySide6's QtDBus sends every number as a signed one, which the notification server refuses
(R_pyside_dbus). Linux's, as D-Bus is."""

import itertools
import logging
import socket
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from jeepney import (
    DBusAddress,
    HeaderFields,
    MatchRule,
    Message,
    MessageType,
    Parser,
    message_bus,
    new_method_call,
)
from jeepney.auth import BEGIN, Authenticator
from jeepney.bus import get_bus
from PySide6.QtCore import QSocketNotifier, QTimer

_TIMEOUT = 5
"""Seconds that connecting and the bus's authentication may take."""

_PIECE = 65536


@dataclass(frozen=True)
class Reply:
    """A method's answer: its values, or what went wrong; and who answered, by unique name."""

    body: tuple[Any, ...]
    error: str | None
    sender: str


@dataclass(frozen=True)
class Signal:
    member: str
    body: tuple[Any, ...]
    sender: str
    """The unique name of the connection that sent it."""


class Bus:
    """A connection of its own to `bus`: SESSION, SYSTEM or an address. Made at once, as
    connecting and the authentication are local and short. Raises OSError if it can't. Every
    callback is on the main loop.

    A method call's reply goes to its `on_reply`, as do, once the connection is lost, the calls
    that still wait. `on_call` gets the method calls that come to this connection, for a server.
    """

    def __init__(
        self, bus: str = "SESSION", on_call: Callable[[Message], None] | None = None
    ) -> None:
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        try:
            self._socket.settimeout(_TIMEOUT)
            self._socket.connect(get_bus(bus))
            authenticator = Authenticator()
            for line in authenticator:
                self._socket.sendall(line)
                answer = self._socket.recv(1024)
                if not answer:
                    raise ConnectionError("the bus hung up")
                authenticator.feed(answer)
            self._socket.sendall(BEGIN)
        except (KeyError, RuntimeError, ValueError) as e:  # no address, or one not D-Bus's
            self._socket.close()
            raise ConnectionError(f"no D-Bus to connect to: {e}") from e
        except OSError:
            self._socket.close()
            raise
        self._socket.setblocking(False)
        self._parser = Parser()
        self._serials = itertools.count(1)
        self._unsent = bytearray()
        self._waiting: dict[int, Callable[[Reply], None]] = {}
        self._subscribed: list[tuple[MatchRule, Callable[[Signal], None]]] = []
        self._on_call = on_call
        self.closed = False
        self._reading = QSocketNotifier(self._socket.fileno(), QSocketNotifier.Type.Read)
        self._reading.activated.connect(self._read)
        self._sending = QSocketNotifier(self._socket.fileno(), QSocketNotifier.Type.Write)
        self._sending.setEnabled(False)
        self._sending.activated.connect(self._send)
        # The first message, as the bus wants it; the others may follow before it answers.
        self.send(message_bus.Hello())

    def call(
        self,
        destination: str,
        path: str,
        interface: str,
        method: str,
        signature: str | None = None,
        body: tuple[Any, ...] = (),
        on_reply: Callable[[Reply], None] | None = None,
    ) -> None:
        """Calls a method; `on_reply` gets its reply, an error's too."""
        address = DBusAddress(path, bus_name=destination, interface=interface)
        self.send(new_method_call(address, method, signature, body), on_reply)

    def subscribe(
        self,
        sender: str,
        interface: str,
        member: str,
        path: str,
        on_signal: Callable[[Signal], None],
    ) -> Callable[[], None]:
        """Calls `on_signal` with each of the signal that `sender`, a bus name, sends. Returns what
        stops it."""
        rule = MatchRule(
            type="signal", sender=sender, interface=interface, member=member, path=path
        )
        # What arrives names its sender by its unique name, which the bus matched to `sender`.
        mine = MatchRule(type="signal", interface=interface, member=member, path=path)
        entry = (mine, on_signal)
        self._subscribed.append(entry)
        self.send(message_bus.AddMatch(rule))

        def stop() -> None:
            if entry in self._subscribed:
                self._subscribed.remove(entry)
                if not self.closed:
                    self.send(message_bus.RemoveMatch(rule))

        return stop

    def send(self, message: Message, on_reply: Callable[[Reply], None] | None = None) -> None:
        """Any message, as a server sends a reply or a signal."""
        if self.closed:
            if on_reply is not None:
                gone = Reply((), "the connection to D-Bus is gone", "")
                QTimer.singleShot(0, lambda: on_reply(gone))
            return
        serial = next(self._serials)
        if on_reply is not None:
            self._waiting[serial] = on_reply
        self._unsent += message.serialise(serial)
        self._send()

    def close(self) -> None:
        """Nothing is called any more."""
        self._waiting.clear()
        self._subscribed.clear()
        self._end()

    def _end(self) -> None:
        if not self.closed:
            self.closed = True
            self._reading.setEnabled(False)
            self._sending.setEnabled(False)
            self._socket.close()

    def _lost(self, reason: str) -> None:
        logging.getLogger(__name__).warning("the connection to D-Bus is lost: %s", reason)
        self._end()
        waiting, self._waiting = self._waiting, {}
        for on_reply in waiting.values():
            on_reply(Reply((), f"the connection to D-Bus is lost: {reason}", ""))

    def _send(self) -> None:
        while self._unsent and not self.closed:
            try:
                sent = self._socket.send(self._unsent)
            except BlockingIOError:
                self._sending.setEnabled(True)
                return
            except OSError as e:
                self._lost(str(e))
                return
            del self._unsent[:sent]
        self._sending.setEnabled(False)

    def _read(self) -> None:
        while not self.closed:
            try:
                data = self._socket.recv(_PIECE)
            except BlockingIOError:
                return
            except OSError as e:
                self._lost(str(e))
                return
            if not data:
                self._lost("the bus hung up")
                return
            for message in self._parser.feed(data):
                try:
                    self._take(message)
                except Exception:  # a callback's bug, which spares the messages after it
                    sys.excepthook(*sys.exc_info())

    def _take(self, message: Message) -> None:
        kind, fields = message.header.message_type, message.header.fields
        sender = fields.get(HeaderFields.sender, "")
        if kind in (MessageType.method_return, MessageType.error):
            on_reply = self._waiting.pop(fields.get(HeaderFields.reply_serial), None)
            if on_reply is not None:
                on_reply(Reply(message.body, _error(message), sender))
        elif kind == MessageType.signal:
            for rule, on_signal in list(self._subscribed):
                if rule.matches(message):
                    on_signal(Signal(fields[HeaderFields.member], message.body, sender))
        elif kind == MessageType.method_call and self._on_call is not None:
            self._on_call(message)


def _error(message: Message) -> str | None:
    if message.header.message_type != MessageType.error:
        return None
    name = message.header.fields.get(HeaderFields.error_name, "an error")
    said = message.body[0] if message.body and isinstance(message.body[0], str) else ""
    return f"{name}: {said}" if said else str(name)


_shared: dict[str, Bus] = {}


def shared(bus: str) -> Bus:
    """The connection to SESSION or SYSTEM that Horda's own code shares, made anew once lost.
    Raises OSError if it can't be made."""
    connection = _shared.get(bus)
    if connection is None or connection.closed:
        connection = _shared[bus] = Bus(bus)
    return connection
