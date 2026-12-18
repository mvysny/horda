"""Files as the Files tab sees them, on either side: what a folder holds, and the few things done to
it. This computer's side is `Here`; a VM's is `horda.sftp.There`. Everything here waits for the
disk or the network, so it runs on a `horda.worker.Worker`, never on the main loop. A name is bytes,
as the system has it: it need not be UTF-8. See D_files_tab."""

import os
import stat
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol

CHUNK = 32768
"""How much is read and written at a time: what every SFTP server takes in one request."""

MOST_ENTRIES = 100_000
"""What a folder may hold to be shown: a VM could list names without end."""

MOST_SHOWN = 2**20
"""How much of a file is shown, from its start."""

_LOOKED_AT = 8192
"""Where a file with a NUL byte in it counts as binary, from its start: as git has it."""

_TRASHED_AT_ONCE = 500
"""Files that one `gio trash` gets, as a command line has room for only so much."""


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
    executable: bool = False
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
    runs = kind is Kind.FILE and bool(mode & 0o100)
    return Entry(name, kind, size, modified, runs, opens or kind is Kind.FOLDER)


def readable(name: bytes) -> str:
    """For the user to read: one line, and nothing that a name could pass for something else with,
    such as a line break or a mark that turns the direction of the text round."""
    text = name.decode(errors="replace")
    return "".join(each if each.isprintable() else "\ufffd" for each in text)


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

    def read(self, path: bytes) -> Iterator[bytes]:
        """The content of a file, or of one that a link leads to, CHUNK or less at a time."""

    def write(self, path: bytes, pieces: Iterable[bytes], executable: bool) -> None:
        """Makes a file of these pieces, each of CHUNK at the most; one that is there is
        replaced."""

    def put(self, path: bytes, target: bytes) -> None:
        """Gives a file or a folder another path on the same disk; a file that is there goes."""

    def make_folder(self, path: bytes) -> None: ...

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
    pieces = side.read(path)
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

    def read(self, path: bytes) -> Iterator[bytes]:
        with _told(path):
            # Not waiting for whoever writes to a pipe, should it be one.
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            with open(fd, "rb", buffering=0) as file:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise FilesError(f"{readable(split(path)[1])} is no file to read")
                while piece := file.read(CHUNK):
                    yield piece

    def write(self, path: bytes, pieces: Iterable[bytes], executable: bool) -> None:
        """Never executable, whatever the VM says: see D_files_tab."""
        with _told(path):
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
            try:
                fd = os.open(path, flags, 0o666)
            except FileExistsError:
                os.unlink(path)
                fd = os.open(path, flags, 0o666)
            with open(fd, "wb", buffering=0) as file:
                for piece in pieces:
                    left = memoryview(piece)
                    while left:
                        left = left[file.write(left) :]

    def put(self, path: bytes, target: bytes) -> None:
        with _told(target):
            os.rename(path, target)

    def make_folder(self, path: bytes) -> None:
        with _told(path):
            os.mkdir(path)

    def remove(self, path: bytes) -> None:
        with _told(path):
            os.unlink(path)

    def remove_folder(self, path: bytes) -> None:
        with _told(path):
            os.rmdir(path)

    def trash(self, paths: list[bytes]) -> None:
        """Moves files and folders to the Trash, from where the user can have them back."""
        for start in range(0, len(paths), _TRASHED_AT_ONCE):
            some = paths[start : start + _TRASHED_AT_ONCE]
            try:
                done = subprocess.run(["gio", "trash", "--", *some], capture_output=True)
            except OSError as e:
                raise FilesError(f"gio, which moves files to the Trash, doesn't start: {e}") from e
            if done.returncode:
                said = done.stderr.decode(errors="replace").strip()
                raise FilesError(said or "gio couldn't move it to the Trash")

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
