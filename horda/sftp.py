"""A VM's files, over SFTP, version 3, which OpenSSH's server speaks, and through commands of the
VM's own for what it does by itself. A name is bytes with their length in SFTP and comes on stdin to
a command, so none ever becomes part of one. Whatever the VM answers is checked. See D_files_tab."""

import logging
import secrets
import struct
import subprocess
import tempfile
from collections import deque
from collections.abc import Callable, Generator, Iterable
from contextlib import suppress
from dataclasses import replace
from threading import Lock

from horda import gateway, process
from horda.files import (
    CHUNK,
    LONGEST_NAME,
    MOST_ENTRIES,
    Entry,
    FilesError,
    Kind,
    Lost,
    entry,
    readable,
    split,
)
from horda.ssh import in_sh

VERSION = 3

(
    _INIT, _VERSION, _OPEN, _CLOSE, _READ, _WRITE, _LSTAT, _FSTAT, _SETSTAT, _FSETSTAT, _OPENDIR,
    _READDIR, _REMOVE, _MKDIR, _RMDIR, _REALPATH, _STAT, _RENAME,
) = range(1, 19)  # fmt: skip
_STATUS, _HANDLE, _DATA, _NAME, _ATTRS = range(101, 106)
_EXTENDED = 200
_OK, _EOF, _NO_SUCH_FILE, _NOT_ALLOWED, _FAILURE = range(5)
_TO_READ, _TO_WRITE, _CREATE, _NEW_ALONE = 1, 2, 8, 32
_SIZE, _OWNER, _PERMISSIONS, _TIMES, _MORE = 1, 2, 4, 8, 0x80000000

AHEAD = 64
"""How many requests are under way at once while a file is copied, so that a slow network isn't
waited for after each."""

MOST_BYTES = 2**19
"""The longest answer taken: OpenSSH's are half as long at the most."""

GROWN = 2**24
"""How much longer than it said a file may be, as a log that grows while it is read; or as one of
/proc's, which say 0."""

MOST_SAID = 2**16
"""How much is kept of what ssh or a command says went wrong."""

WORK = "HORDA_WORK"
"""The variable in the environment of a command that `There.run` runs in the VM, and of all that it
starts, by which `There.interrupt` finds them."""


class There:
    """A VM's files, through an ssh that runs the VM's SFTP server, `argv`; `in_vm` makes the
    command line that runs a command in the VM. A line of the Gateway's comes first in both. All but
    `interrupt` and `stop` wait for the VM, see `horda.files`."""

    def __init__(self, argv: list[str], in_vm: Callable[[str], list[str]]) -> None:
        self._argv = argv
        self._in_vm = in_vm
        self.reached = False
        """Whether `open` got to the Gateway: what is said after that may be the VM's words, see
        `gateway.advice`."""
        self._ssh: subprocess.Popen[bytes] | None = None
        self._asked = 0
        """The number of the last request."""
        self._early: dict[int, tuple[int, _Reader]] = {}
        """The answers that came while another was waited for."""
        self._unwanted: set[int] = set()
        """The requests whose answers nobody waits for any more."""
        self._running: set[subprocess.Popen[bytes]] = set()
        self._mark = ""
        """What marks the command under way in the VM; empty if none is that may be interrupted."""
        self._why = ""
        """Why the connection ended, once it did."""
        self._stopped = False
        self._lock = Lock()

    def open(self) -> None:
        """Connects. Raises Lost, with ssh's words, if that fails."""
        self._ssh = self._start(self._argv, subprocess.PIPE, subprocess.PIPE)
        self._greeting(self._ssh)
        self._write(struct.pack(">BI", _INIT, VERSION))
        kind, answer = self._packet()
        if kind != _VERSION or answer.number() < VERSION:
            raise self._garbled()

    def stop(self) -> None:
        """From any thread: ends the connection and whatever waits for it, which raises Lost."""
        with self._lock:
            self._stopped = True
            for each in self._running:
                each.kill()

    def interrupt(self) -> None:
        """From the main loop: ends the command under way in the VM, and all that it started.
        Ending its ssh alone would leave a `cp` running there."""
        if not self._mark:
            return
        command = (
            f"p=$(grep -lzx {WORK}={self._mark} /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3);"
            ' [ -z "$p" ] || kill $p'
        )

        def answered(answer: process.Answer) -> None:
            if answer.error is not None:
                logging.getLogger(__name__).warning("the VM's command goes on: %s", answer.error)

        process.ask(self._in_vm(in_sh(command)), answered)

    def run(self, command: str, names: Iterable[bytes], *, to_the_end: bool = False) -> str | None:
        """Runs a `sh` command in the VM that takes names on stdin, each ended by a NUL, as
        `xargs -0` does. Returns what went wrong, if anything, in the command's own words. With
        `to_the_end`, `interrupt` leaves it alone."""
        mark = secrets.token_hex(8)
        # A file with no name, not a pipe: ssh may end before it read them all.
        with tempfile.TemporaryFile(prefix="horda-names-") as file:
            file.writelines(name + b"\0" for name in names)
            file.seek(0)
            marked = in_sh(f"export {WORK}={mark}; {command}")
            self._mark = "" if to_the_end else mark
            try:
                running = self._start(self._in_vm(marked), file.fileno(), subprocess.STDOUT)
                self._greeting(running)
                assert running.stdout is not None
                said = running.stdout.read(MOST_SAID)
                while running.stdout.read(MOST_SAID):
                    pass  # without end, until the user stops it
                status = running.wait()
            finally:
                self._mark = ""
        self._forget(running)
        if self._stopped:
            raise Lost("the connection was ended")
        if status == 0:
            return None
        return said.decode(errors="replace").strip() or f"the command failed with status {status}"

    def _greeting(self, running: subprocess.Popen[bytes]) -> None:
        """Reads the Gateway's own line, which comes first. Raises Lost if it lets nobody through:
        with its words, or with ssh's, which never got there.

        For a command, what ssh says comes on stdout too, and before that line: also as it only
        complains of the shared connection, and then connects by itself (R_ssh_master)."""
        assert running.stdout is not None
        before = ""
        while line := running.stdout.readline(MOST_SAID).decode(errors="replace"):
            if running is self._ssh:
                self.reached = True
            try:
                gateway.parse(line)
                return
            except gateway.GatewayError as e:
                before = e.message
                break
            except ValueError:
                before += line
                if running is self._ssh or len(before) > MOST_SAID:
                    break
        if not before and running is self._ssh:
            raise self._lost()  # ssh says why on stderr
        running.kill()
        running.wait()
        self._forget(running)
        raise Lost(before.strip() or "the connection ended")

    def entries(self, folder: bytes) -> list[Entry]:
        handle = self._open(_OPENDIR, folder, b"")
        found: list[Entry] = []
        seen = 0
        try:
            while (answer := self._answer(self._send(_READDIR, handle), _NAME)) is not None:
                count = answer.number()
                if not count:
                    raise self._garbled()  # it could say so without end
                seen += count
                for _ in range(count):
                    name = answer.text()
                    answer.text()  # the line that `ls -l` would show
                    each = answer.entry(name)
                    if name not in (b".", b".."):
                        found.append(_checked(each))
                if seen > MOST_ENTRIES:
                    raise FilesError(f"{_name(folder)} holds more than {MOST_ENTRIES} files")
        finally:
            self._close_quietly(handle)
        return self._followed(folder, found)

    def look(self, path: bytes) -> Entry | None:
        kind, answer = self._result(self._send(_LSTAT, _text(path)))
        if kind == _ATTRS:
            return answer.entry(split(path)[1])
        code, said = answer.status(kind)
        if code == _NO_SUCH_FILE:
            return None
        raise FilesError(f"{_name(path)}: {said}")

    def read(self, path: bytes) -> Generator[bytes, None, None]:
        _, about = self._attributes(_STAT, path)
        # The server would wait for whoever writes to a pipe, and Horda for the server.
        if about.kind is not Kind.FILE:
            raise FilesError(f"{_name(path)} is no file to read")
        handle = self._open(_OPEN, path, struct.pack(">II", _TO_READ, 0))
        under_way: deque[int] = deque()
        ask_at = have = 0
        try:
            while True:
                while len(under_way) < AHEAD and (ask_at < about.size or not under_way):
                    wanted = handle + struct.pack(">QI", ask_at, CHUNK)
                    under_way.append(self._send(_READ, wanted))
                    ask_at += CHUNK
                answer = self._answer(under_way.popleft(), _DATA, path)
                if answer is None:
                    return
                piece = answer.text()
                if not 0 < len(piece) <= CHUNK:
                    raise self._garbled()
                have += len(piece)
                if have > about.size + GROWN:
                    raise FilesError(f"{_name(path)} goes on and on, so Horda stopped it")
                yield piece
                if len(piece) < CHUNK:  # its end, or the server gave less than it could
                    self._unwanted.update(under_way)
                    under_way.clear()
                    ask_at = have
        finally:
            self._unwanted.update(under_way)
            self._close_quietly(handle)

    def write(self, path: bytes, pieces: Iterable[bytes], permissions: int) -> None:
        # New, as one that is there would keep its own permissions, which may let others read it.
        how = struct.pack(">III", _TO_WRITE | _CREATE | _NEW_ALONE, _PERMISSIONS, permissions)
        try:
            handle = self._open(_OPEN, path, how)
        except Lost:
            raise
        except FilesError:
            if self.look(path) is None:
                raise
            self.remove(path)
            handle = self._open(_OPEN, path, how)
        under_way: deque[int] = deque()
        at = 0
        try:
            for piece in pieces:
                under_way.append(self._send(_WRITE, handle + struct.pack(">Q", at) + _text(piece)))
                at += len(piece)
                if len(under_way) >= AHEAD:
                    self._done(under_way.popleft(), path)
            while under_way:
                self._done(under_way.popleft(), path)
        except BaseException:
            self._unwanted.update(under_way)
            self._close_quietly(handle)
            raise
        self._done(self._send(_CLOSE, handle), path)

    def put(self, path: bytes, target: bytes) -> None:
        self._done(self._rename(path, target), target)

    def moved(self, path: bytes, target: bytes) -> bool:
        """As `put`, but returns False where the server says only that it failed, as it does of a
        target on another disk, for which it has no word of its own."""
        kind, answer = self._result(self._rename(path, target))
        code, said = answer.status(kind)
        if code not in (_OK, _FAILURE):
            raise FilesError(f"{_name(target)}: {said}")
        return code == _OK

    def make_folder(self, path: bytes, permissions: int = 0o777) -> None:
        if self.look(path) is not None:
            raise FilesError(f"{_name(path)}: it is there already")  # the server says "Failure"
        how = struct.pack(">II", _PERMISSIONS, permissions)
        self._done(self._send(_MKDIR, _text(path) + how), path)

    def remove(self, path: bytes) -> None:
        self._done(self._send(_REMOVE, _text(path)), path)

    def remove_folder(self, path: bytes) -> None:
        self._done(self._send(_RMDIR, _text(path)), path)

    def _followed(self, folder: bytes, found: list[Entry]) -> list[Entry]:
        """With each link that leads to a folder marked as one to go into, and each that leads
        nowhere as broken."""
        base = folder.rstrip(b"/") + b"/"
        links = [place for place, each in enumerate(found) if each.kind is Kind.LINK]
        for start in range(0, len(links), AHEAD):
            some = links[start : start + AHEAD]
            asked = [self._send(_STAT, _text(base + found[place].name)) for place in some]
            for place, number in zip(some, asked, strict=True):
                kind, answer = self._result(number)
                if kind != _ATTRS:
                    found[place] = replace(found[place], broken=True)
                elif answer.entry(b"").kind is Kind.FOLDER:
                    found[place] = replace(found[place], opens=True)
        return found

    def _attributes(self, kind: int, path: bytes) -> tuple[int, Entry]:
        number = self._send(kind, _text(path))
        answer = self._answer(number, _ATTRS, path)
        if answer is None:
            raise self._garbled()
        return number, answer.entry(split(path)[1])

    def _rename(self, path: bytes, target: bytes) -> int:
        """Asks for it in OpenSSH's own way: the protocol's never replaces a file."""
        wanted = _text(b"posix-rename@openssh.com") + _text(path) + _text(target)
        return self._send(_EXTENDED, wanted)

    def _open(self, kind: int, path: bytes, how: bytes) -> bytes:
        """Opens a file or a folder; returns its handle, as a request has it."""
        answer = self._answer(self._send(kind, _text(path) + how), _HANDLE, path)
        if answer is None:
            raise self._garbled()
        return _text(answer.text())

    def _close_quietly(self, handle: bytes) -> None:
        """Whatever comes of it: nothing was written, or what was is thrown away."""
        with suppress(Lost):  # which whatever comes next raises again
            self._unwanted.add(self._send(_CLOSE, handle))

    def _done(self, number: int, path: bytes) -> None:
        """Waits until the request is done; raises FilesError if it isn't."""
        kind, answer = self._result(number)
        code, said = answer.status(kind)
        if code != _OK:
            raise FilesError(f"{_name(path)}: {said}")

    def _answer(self, number: int, wanted: int, path: bytes = b"") -> "_Reader | None":
        """The answer, of the kind `wanted`; None if there is nothing more. Raises FilesError with
        the VM's words if it says no."""
        kind, answer = self._result(number)
        if kind == wanted:
            return answer
        code, said = answer.status(kind)
        if code == _EOF:
            return None
        raise FilesError(f"{_name(path)}: {said}" if path else said)

    def _result(self, number: int) -> "tuple[int, _Reader]":
        while number not in self._early:
            kind, answer = self._packet()
            came = answer.number()
            if came in self._unwanted:
                self._unwanted.discard(came)
            elif 0 < came <= self._asked:
                self._early[came] = kind, answer
            else:
                raise self._garbled()
        return self._early.pop(number)

    def _send(self, kind: int, body: bytes) -> int:
        self._asked += 1
        self._write(struct.pack(">BI", kind, self._asked) + body)
        return self._asked

    def _write(self, packet: bytes) -> None:
        if self._ssh is None or self._stopped:
            raise Lost("the connection was ended")
        if self._why:
            raise self._lost()
        assert self._ssh.stdin is not None
        try:
            self._ssh.stdin.write(struct.pack(">I", len(packet)) + packet)
            self._ssh.stdin.flush()
        except OSError:
            raise self._lost() from None

    def _packet(self) -> "tuple[int, _Reader]":
        size = struct.unpack(">I", self._exactly(4))[0]
        if not 5 <= size <= MOST_BYTES:
            raise self._garbled()
        packet = self._exactly(size)
        return packet[0], _Reader(packet[1:])

    def _exactly(self, size: int) -> bytes:
        assert self._ssh is not None and self._ssh.stdout is not None
        got = self._ssh.stdout.read(size)
        if len(got) < size:
            raise self._lost()
        return got

    def _lost(self) -> Lost:
        """The connection ended: with what ssh said of it, unless Horda ended it. The same each
        time."""
        if self._ssh is None:
            return Lost("the connection was ended")
        if not self._why:
            self._ssh.kill()  # it has closed one of its ends already
            assert self._ssh.stdin is not None and self._ssh.stderr is not None
            with suppress(OSError):  # a request that it never read
                self._ssh.stdin.close()
            said = self._ssh.stderr.read(MOST_SAID).decode(errors="replace").strip()
            self._ssh.wait()
            self._forget(self._ssh)
            self._why = said or "the connection ended"
        return Lost("the connection was ended" if self._stopped else self._why)

    def _garbled(self) -> Lost:
        """What came is no SFTP, so nothing after it can be read either."""
        self.stop()
        return Lost(
            "what the VM's SFTP server says makes no sense. Does ~/.bashrc there, or another file"
            " that its login shell reads, print something?"
        )

    def _start(self, argv: list[str], stdin: int, stderr: int) -> subprocess.Popen[bytes]:
        with self._lock:
            if self._stopped:
                raise Lost("the connection was ended")
            try:
                started = subprocess.Popen(argv, stdin=stdin, stdout=subprocess.PIPE, stderr=stderr)
            except OSError as e:
                raise Lost(f"{argv[0]} doesn't start: {e}") from e
            self._running.add(started)
            return started

    def _forget(self, ended: subprocess.Popen[bytes]) -> None:
        with self._lock:
            self._running.discard(ended)


class _Reader:
    """Takes an answer apart, from its start. Raises Lost if it is shorter than it has to be."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._at = 0

    def number(self) -> int:
        return int.from_bytes(self._take(4))

    def text(self) -> bytes:
        return self._take(self.number())

    def entry(self, name: bytes) -> Entry:
        """What the server says of a file."""
        has = self.number()
        size = int.from_bytes(self._take(8)) if has & _SIZE else 0
        if has & _OWNER:
            self._take(8)
        mode = self.number() if has & _PERMISSIONS else 0
        modified = 0
        if has & _TIMES:
            self._take(4)  # when it was read last
            modified = self.number()
        if has & _MORE:
            for _ in range(self.number()):
                self.text()
                self.text()
        return entry(name, mode, size, modified)

    def status(self, kind: int) -> tuple[int, str]:
        """Its code, and what the server says of it, for the user."""
        if kind != _STATUS:
            raise Lost("the VM's SFTP server gave an answer to another question")
        code = self.number()
        return code, readable(self.text()[:200]) or f"it failed with code {code}"

    def _take(self, size: int) -> bytes:
        taken = self._data[self._at : self._at + size]
        if len(taken) < size:
            raise Lost("the VM's SFTP server gave half an answer")
        self._at += size
        return taken


def _text(data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + data


def _name(path: bytes) -> str:
    return readable(split(path)[1]) or "/"


def _checked(each: Entry) -> Entry:
    """Refuses a name that no file can have: on the client machine it would lead out of the folder
    that the user copies to; or names of half a MiB each would fill the memory."""
    if len(each.name) > LONGEST_NAME:
        start, size = readable(each.name[:50]), len(each.name)
        raise FilesError(
            f"the VM says that a file is called {start!r}… of {size} bytes: none can be"
        )
    if not each.name or b"/" in each.name or b"\0" in each.name:
        raise FilesError(f"the VM says that a file is called {readable(each.name)!r}: none can be")
    return each
