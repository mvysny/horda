"""Files as the Files tab sees them, on either side: what a folder holds, and the few things done to
it. This computer's side is `Here`; a VM's is `horda.sftp.There`. Everything here waits for the
disk or the network, so it runs on a `horda.worker.Worker`, never on the main loop. A name is bytes,
as the system has it: it need not be UTF-8. See D_files_tab."""

import os
import stat
from collections.abc import Generator, Iterable
from contextlib import closing, suppress
from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol

from PySide6.QtCore import QFile

CHUNK = 32768
"""How much is read and written at a time: what every SFTP server takes in one request."""

MOST_ENTRIES = 100_000
"""What a folder may hold to be shown: a VM could list names without end."""

LONGEST_NAME = 255
"""In bytes: Linux has none longer, whatever the file system."""

MOST_SHOWN = 2**20
"""How much of a file is shown, from its start."""

_LOOKED_AT = 8192
"""Where a file with a NUL byte in it counts as binary, from its start: as git has it."""

_BYTE = 0xEF00
"""What stands for a byte that isn't UTF-8 in a line of text, with the byte added: a character that
Unicode gives no meaning. See `to_edit`."""


class FilesError(Exception):
    """Something couldn't be done. Says why, for the user: the VM's words too, so plain text."""


class Lost(FilesError):
    """The connection to the VM ended, and nothing more can be done through it."""


class Kind(Enum):
    """What an entry is; a link is a link, wherever it leads."""

    FOLDER = auto()
    FILE = auto()
    LINK = auto()
    OTHER = auto()
    """A socket, a pipe or a device."""


@dataclass(frozen=True)
class Entry:
    """Something in a folder, as the system that has it says: a VM may lie."""

    name: bytes
    kind: Kind
    size: int = 0
    modified: int = 0
    """In seconds since 1970."""
    permissions: int = 0
    """Who may read, write and run it: the nine bits that `chmod` takes."""
    opens: bool = False
    """Whether it is a folder, or a link to one, and so can be gone into."""


def entry(name: bytes, mode: int, size: int, modified: int, opens: bool = False) -> Entry:
    """From what lstat() says, or a VM's answer to it."""
    if stat.S_ISDIR(mode):
        kind = Kind.FOLDER
    elif stat.S_ISREG(mode):
        kind = Kind.FILE
    else:
        kind = Kind.LINK if stat.S_ISLNK(mode) else Kind.OTHER
    return Entry(name, kind, size, modified, mode & 0o777, opens or kind is Kind.FOLDER)


def readable(name: bytes) -> str:
    """For the user to read: one line, and nothing that a name could pass for something else with,
    such as a line break or a mark that turns the direction of the text round."""
    text = name.decode(errors="replace")
    return "".join(each if each.isprintable() else "\ufffd" for each in text)


def to_edit(name: bytes) -> str:
    """For the user to change in a line of text, from which `edited` has the name back, whatever is
    in it: `readable` loses what it doesn't show. A byte that isn't UTF-8 becomes a character of its
    own, as Qt drops what os.fsdecode() makes of it; and so do the bytes of such a character that
    is in the name itself."""
    text = name.decode(errors="surrogateescape")
    return "".join(
        "".join(chr(_BYTE + byte) for byte in each.encode(errors="surrogateescape"))
        if "\udc80" <= each <= "\udcff" or _BYTE + 0x80 <= ord(each) <= _BYTE + 0xFF
        else each
        for each in text
    )


def edited(text: str) -> bytes:
    """The name that a line from `to_edit` says."""
    return b"".join(
        bytes([ord(each) - _BYTE]) if _BYTE + 0x80 <= ord(each) <= _BYTE + 0xFF else each.encode()
        for each in text
    )


def inside(folder: bytes, name: bytes) -> bytes:
    """The path of `name` in `folder`."""
    return folder.rstrip(b"/") + b"/" + name


def split(path: bytes) -> tuple[bytes, bytes]:
    """A path's folder and its own name; the root is in itself, without a name."""
    folder, _, name = path.rstrip(b"/").rpartition(b"/")
    return folder or b"/", name


class Side(Protocol):
    """One side's files. Every path is a whole one, from the root. Raises FilesError."""

    def entries(self, folder: bytes) -> list[Entry]:
        """What the folder holds, in no order."""

    def look(self, path: bytes) -> Entry | None:
        """What is at the path, a link itself rather than what it leads to; None if nothing is."""

    def read(self, path: bytes) -> Generator[bytes, None, None]:
        """The content of a file, or of one that a link leads to, CHUNK or less at a time. Who
        doesn't read it to its end closes it, on the same thread: to close the file in a VM is a
        request like any other."""

    def write(self, path: bytes, pieces: Iterable[bytes], permissions: int) -> None:
        """Makes a file of these pieces, each of CHUNK at the most, with these permissions less the
        umask, from the start; one that is there is replaced."""

    def put(self, path: bytes, target: bytes) -> None:
        """Gives a file or a folder another path on the same disk; a file that is there goes."""

    def make_folder(self, path: bytes, permissions: int = 0o777) -> None:
        """With these permissions less the umask."""

    def remove(self, path: bytes) -> None:
        """A file, for good."""

    def remove_folder(self, path: bytes) -> None:
        """An empty one."""


@dataclass(frozen=True)
class Start:
    """The start of a file, to be shown."""

    text: str | None
    """None if it is binary."""
    more: bool
    """Whether the file goes on."""


def start_of(side: Side, path: bytes) -> Start:
    """Reads the file's first MOST_SHOWN bytes."""
    data = bytearray()
    with closing(side.read(path)) as pieces:
        for piece in pieces:
            data += piece
            if b"\0" in data[:_LOOKED_AT]:
                return Start(None, False)
            if len(data) > MOST_SHOWN:
                break
    text = data[:MOST_SHOWN].decode(errors="replace")
    return Start(text.replace("\0", "\ufffd"), len(data) > MOST_SHOWN)


class Here:
    """This computer's files."""

    def entries(self, folder: bytes) -> list[Entry]:
        with _told(folder), os.scandir(folder) as found:
            return [self._entry(each) for each in found]

    def look(self, path: bytes) -> Entry | None:
        with _told(path):
            try:
                seen = os.lstat(path)
            except (FileNotFoundError, NotADirectoryError):
                return None
            return entry(split(path)[1], seen.st_mode, seen.st_size, int(seen.st_mtime))

    def read(self, path: bytes) -> Generator[bytes, None, None]:
        with _told(path):
            # Not waiting for whoever writes to a pipe, should it be one.
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            with open(fd, "rb", buffering=0) as file:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise FilesError(f"{readable(split(path)[1])} is no file to read")
                while piece := file.read(CHUNK):
                    yield piece

    def write(self, path: bytes, pieces: Iterable[bytes], permissions: int) -> None:
        """Never executable, whatever the VM says: see D_files_tab."""
        with _told(path):
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
            mode = permissions & 0o666
            try:
                fd = os.open(path, flags, mode)
            except FileExistsError:
                os.unlink(path)
                fd = os.open(path, flags, mode)
            with open(fd, "wb", buffering=0) as file:
                for piece in pieces:
                    left = memoryview(piece)
                    while left:
                        left = left[file.write(left) :]

    def put(self, path: bytes, target: bytes) -> None:
        with _told(target):
            os.rename(path, target)

    def make_folder(self, path: bytes, permissions: int = 0o777) -> None:
        with _told(path):
            os.mkdir(path, permissions)

    def remove(self, path: bytes) -> None:
        with _told(path):
            os.unlink(path)

    def remove_folder(self, path: bytes) -> None:
        with _told(path):
            os.rmdir(path)

    def trash(self, path: bytes) -> None:
        """Moves a file or folder to the Trash of its own disk, from where the user can have it
        back, through Qt (R_qt_trash), which takes no name that isn't UTF-8."""
        name = readable(split(path)[1]) or "/"
        try:
            file = QFile(path.decode())
        except UnicodeDecodeError:
            raise FilesError(f"{name}: a name that isn't UTF-8 can't go to the Trash") from None
        if not file.moveToTrash():
            raise FilesError(f"{name}: {file.errorString()}")
        if os.path.lexists(path):
            # Qt says so also where it only linked a file into the Trash: that goes again.
            trashed = os.fsencode(file.fileName())
            trash, kept = split(split(trashed)[0])[0], split(trashed)[1]
            for each in (trashed, trash + b"/info/" + kept + b".trashinfo"):
                with suppress(OSError):
                    os.unlink(each)
            raise FilesError(f"{name}: it can't be taken out of its folder")

    def _entry(self, found: os.DirEntry[bytes]) -> Entry:
        try:
            seen = found.stat(follow_symlinks=False)
            opens = found.is_dir()
        except OSError:
            return Entry(found.name, Kind.OTHER)  # gone meanwhile, or not for this user to see
        return entry(found.name, seen.st_mode, seen.st_size, int(seen.st_mtime), opens)


class _told:
    """Makes an OSError a FilesError that names the file."""

    def __init__(self, path: bytes) -> None:
        self._path = path

    def __enter__(self) -> None: ...

    def __exit__(self, _kind: object, error: BaseException | None, _traceback: object) -> None:
        if isinstance(error, OSError):
            name = readable(split(self._path)[1]) or "/"
            raise FilesError(f"{name}: {error.strerror or error}") from error
