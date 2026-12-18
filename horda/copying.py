"""Copying, moving and deleting for the Files tab: between this computer and a VM, a file at a time
over SFTP, and inside a VM with the VM's own programs. Runs on a `horda.worker.Worker`, and asks the
user in the middle of it where a file is there already. See D_files_tab."""

import base64
import hashlib
import re
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from enum import Enum, auto
from threading import Event

from horda.files import (
    TRASHED_AT_ONCE,
    Entry,
    FilesError,
    Here,
    Kind,
    Lost,
    Side,
    inside,
    readable,
    split,
)
from horda.sftp import There

MOST_FILES = 1_000_000
"""What one copy may hold: folders in a VM could go on without end."""

MOST_PROBLEMS = 50
"""After so many, the rest isn't tried: on a full disk, every file fails."""

_PART = re.compile(r"\.horda-[0-9a-f]{16}\.part")
"""The name of a file until it is whole, see `Job._beside`."""

_COPY = """rm -rf -- "$2" && cp -aT -- "$1" "$2" && mv -fT -- "$2" "$3" || {
    rm -rf -- "$2"
    exit 1
}
"""
"""What `sh` does in the VM for each file or folder: from $1 to $3, by way of $2 beside that, where
a lost connection may have left something, to which `cp` would add."""

_TAKE_AWAY = 'rm -rf -- "$1"\n'
"""And then, to move it, once all of it is in its place: until then nothing of it is gone, whatever
ends the command. `mv` to another disk would leave half a file there."""


class Choice(Enum):
    """What to do about a file that is there already."""

    REPLACE = auto()
    SKIP = auto()
    STOP = auto()


@dataclass(frozen=True)
class Answer:
    choice: Choice
    for_all: bool = False
    """Whether it holds for every other such file of the same copy too."""


Ask = Callable[[str], Answer]
"""Asks the user about a file that is there already, by its name, and waits for the answer."""


class Stopped(Exception):
    """The user stopped it."""


@dataclass
class Progress:
    """How far it is: written by the worker's thread, and read by the window as it is drawn, which
    may see one number a moment before the other."""

    name: str = ""
    """The file under way."""
    done: int = 0
    total: int = 0
    """In bytes; 0 while it isn't known, as for what the VM does by itself."""
    files: int | None = 0
    """How many were copied or moved; None where it isn't known, as of what the VM does by
    itself."""
    links: list[str] = field(default_factory=list)
    """The links that were left out, by their names."""
    problems: list[str] = field(default_factory=list)
    """What else was left out, and why: names and words of the VM's among them, so plain text."""


@dataclass(frozen=True)
class _Step:
    """A file or a folder to be made. The folders come before what is in them."""

    source: bytes
    target: bytes
    entry: Entry


class Job:
    """One copy, move or deletion, made of one of the methods below, each of which returns once it
    is done, as far as it got: `progress` says what was left out. Raises Stopped once `stop` was
    called, and Lost if the connection ended."""

    def __init__(self, ask: Ask) -> None:
        self.progress = Progress()
        self._ask = ask
        self._always: Choice | None = None
        self._stopped = Event()
        self._left_out: list[bytes] = []
        """What `_walk` came by and left out."""
        self._meant: dict[str, str] = {}
        """The names of the files under way, by those that they have until they are whole."""

    def stop(self) -> None:
        """From any thread."""
        self._stopped.set()

    @property
    def stopped(self) -> bool:
        return self._stopped.is_set()

    def across(
        self, source: Side, paths: list[bytes], target: Side, folder: bytes, *, move: bool
    ) -> None:
        """Between this computer and a VM: each path, with all that is in it, into `folder`. A
        folder that is there already gets the files that it lacks. Links are left out, and
        so is whatever is no file. With `move`, what was copied is then gone from its place."""
        steps = []
        for step in self._walk(source, paths, folder):
            self._go_on()
            steps.append(step)
            self.progress.total += step.entry.size if step.entry.kind is Kind.FILE else 0
            if len(steps) > MOST_FILES:
                raise FilesError(f"more than {MOST_FILES} files, which is too many for Horda")
        new: set[bytes] = set()
        """The folders that were made here, in which nothing can be yet."""
        closed: set[bytes] = set()
        """The folders that couldn't be made, so nothing goes into them."""
        kept = {split(path)[0] for path in self._left_out}
        """The folders that stay, though they are moved, as something in them does."""
        for step in steps:
            self._go_on()
            into = split(step.target)[0]
            if into in closed:
                kept.add(split(step.source)[0])
                if step.entry.kind is Kind.FOLDER:
                    kept.add(step.source)
                    closed.add(step.target)
                continue
            try:
                there = None if into in new else target.look(step.target)
                if step.entry.kind is Kind.FOLDER:
                    if self._folder(target, step, there):
                        new.add(step.target)
                elif self._file(source, target, step, there):
                    if move:
                        source.remove(step.source)
                else:
                    kept.add(split(step.source)[0])
            except Lost:
                raise
            except FilesError as e:
                self._problem(str(e))
                kept.add(split(step.source)[0])
                if step.entry.kind is Kind.FOLDER:
                    kept.add(step.source)
                    closed.add(step.target)
        if move:
            self._clear(source, steps, kept)

    def within(self, vm: There, paths: list[bytes], folder: bytes, *, move: bool) -> None:
        """Inside a VM: each path, with all that is in it, into `folder`, links and all. A folder
        that is there already gets the files that it lacks. The VM's own `cp` copies; a move only
        gives them another path, unless that is on another disk, and then it is a copy too."""
        self.progress.files = None
        pairs: list[tuple[bytes, bytes]] = []
        emptied: list[bytes] = []
        for path in paths:
            self._go_on()
            if folder == path or folder.startswith(path.rstrip(b"/") + b"/"):
                self._problem(f"{_name(path)}: a folder can't go into itself")
                continue
            if split(path)[0] == folder:
                self._problem(f"{_name(path)}: it is in this folder already")
                continue
            self._pair(vm, path, inside(folder, split(path)[1]), pairs, emptied)
        if move:
            pairs = [(path, target) for path, target in pairs if not self._moved(vm, path, target)]
        self.progress.name = ""
        self._copy_in(vm, pairs, _COPY + _TAKE_AWAY if move else _COPY)
        if emptied and move:
            # The deepest first; one in which something stayed isn't empty, and stays too.
            rest = "xargs -0 -r rmdir --ignore-fail-on-non-empty --"
            self._command(vm, rest, reversed(emptied))

    def delete(self, side: Here | There, paths: list[bytes]) -> None:
        """With all that is in them: on this computer into the Trash, in a VM for good."""
        self.progress.files = None
        if isinstance(side, Here):
            for start in range(0, len(paths), TRASHED_AT_ONCE):
                self._go_on()
                side.trash(paths[start : start + TRASHED_AT_ONCE])
        else:
            self._command(side, "xargs -0 -r rm -rf --", paths)

    def _walk(self, source: Side, paths: list[bytes], folder: bytes) -> Iterator[_Step]:
        """Everything that is to be copied, the folders before what is in them."""
        todo: list[tuple[bytes, bytes, Entry]] = []
        for path in reversed(paths):
            found = source.look(path)
            if found is None:
                self._problem(f"{_name(path)}: it is gone")
            else:
                todo.append((path, inside(folder, found.name), found))
        while todo:
            path, target, found = todo.pop()
            self.progress.name = readable(found.name)
            if found.kind is Kind.FOLDER:
                yield _Step(path, target, found)
                try:
                    held = source.entries(path)
                except Lost:
                    raise
                except FilesError as e:
                    self._problem(str(e))
                    self._left_out.append(inside(path, b"?"))
                    continue
                held.sort(key=lambda each: each.name, reverse=True)
                todo += ((inside(path, e.name), inside(target, e.name), e) for e in held)
            elif found.kind is Kind.FILE:
                yield _Step(path, target, found)
            else:
                if found.kind is Kind.LINK:
                    self.progress.links.append(readable(found.name))
                else:
                    self._problem(f"{readable(found.name)}: it is no file, so left out")
                self._left_out.append(path)

    def _folder(self, target: Side, step: _Step, there: Entry | None) -> bool:
        """Makes the folder, unless it is there; returns whether it did."""
        if there is None:
            # Its owner can always write to it, or nothing could be copied into it.
            target.make_folder(step.target, step.entry.permissions | 0o700)
            return True
        if there.kind is not Kind.FOLDER:
            raise FilesError(f"{_name(step.target)}: a file of this name is there already")
        return False

    def _file(self, source: Side, target: Side, step: _Step, there: Entry | None) -> bool:
        """Copies a file under a name of its own, and then gives it the right one, so that nothing
        ever has half of it; returns whether it did."""
        name = _name(step.target)
        self.progress.name = name
        if there is not None and not self._may_replace(there, name):
            self.progress.total -= step.entry.size
            return False
        before = self.progress.done
        temporary = self._beside(step.target)
        try:
            # Closed here, not once nobody has the error any more: see Side.read.
            with closing(source.read(step.source)) as pieces:
                target.write(temporary, self._counted(pieces), step.entry.permissions)
            target.put(temporary, step.target)
        except (FilesError, Stopped) as e:
            if isinstance(e, Lost) and isinstance(target, There):
                self._half_stays()
            else:
                self._discard(target, temporary)
            if isinstance(e, Lost | Stopped):
                raise
            raise FilesError(self._as_meant(str(e))) from e
        # It may have grown or shrunk since it was listed.
        self.progress.total += self.progress.done - before - step.entry.size
        self.progress.files = (self.progress.files or 0) + 1
        return True

    def _discard(self, side: Side, path: bytes) -> None:
        try:
            if side.look(path) is not None:
                side.remove(path)
        except FilesError as e:
            self._problem(f"half a file stays: {e}")

    def _moved(self, vm: There, path: bytes, target: bytes) -> bool:
        """Gives it another path, if that is on the same disk: at once then, however much it is.
        Returns whether nothing is left to do, as also when the VM says no."""
        self._go_on()
        self.progress.name = _name(path)
        try:
            return vm.moved(path, target)
        except Lost:
            raise
        except FilesError as e:
            self._problem(str(e))
            return True

    def _copy_in(self, vm: There, pairs: list[tuple[bytes, bytes]], script: str) -> None:
        """Runs the script in the VM for each pair, one after the other: one that fails doesn't keep
        the others. Cleans up if it is stopped, which nothing stops, see There.run."""
        if not pairs:
            return
        beside = [self._beside(target) for _, target in pairs]
        # As base64 for its quotes, see ssh.in_sh.
        encoded = base64.b64encode(script.encode()).decode()
        each_by_itself = f'xargs -0 -r -n 3 sh -c "$(echo {encoded} | base64 -d)" sh'
        names = [
            name
            for (path, target), temporary in zip(pairs, beside, strict=True)
            for name in (path, temporary, target)
        ]
        try:
            self._command(vm, each_by_itself, names)
        except Stopped:
            try:
                said = vm.run("xargs -0 -r rm -rf --", beside, to_the_end=True)
            except Lost:
                self._half_stays()
                raise
            if said is not None:
                self._half_stays(said)
            raise
        except Lost:
            self._half_stays()
            raise

    def _half_stays(self, why: str = "") -> None:
        """Under Horda's own name for it, by which the user finds it; a later copy of the same file
        takes it away too."""
        said = "half a copy may stay in the VM, as .horda-….part"
        self.progress.problems.append(f"{said}: {why}" if why else said)

    def _clear(self, source: Side, steps: list[_Step], kept: set[bytes]) -> None:
        """Takes away the folders that were moved, the deepest first, but those in which something
        stays."""
        for step in reversed(steps):
            if step.entry.kind is not Kind.FOLDER:
                continue
            if step.source in kept:
                kept.add(split(step.source)[0])
                continue
            try:
                source.remove_folder(step.source)
            except Lost:
                raise
            except FilesError as e:
                self._problem(str(e))
                kept.add(split(step.source)[0])

    def _pair(
        self,
        vm: There,
        path: bytes,
        target: bytes,
        pairs: list[tuple[bytes, bytes]],
        emptied: list[bytes],
    ) -> None:
        """Adds what to copy or move: the path as a whole if nothing is at its target, and what is
        in it one by one if a folder is."""
        self._go_on()
        self.progress.name = _name(path)
        there = vm.look(target)
        if there is None:
            pairs.append((path, target))
            return
        found = vm.look(path)
        if found is None:
            self._problem(f"{_name(path)}: it is gone")
        elif found.kind is Kind.FOLDER and there.kind is Kind.FOLDER:
            emptied.append(path)
            for each in sorted(vm.entries(path), key=lambda each: each.name):
                into = inside(target, each.name)
                self._pair(vm, inside(path, each.name), into, pairs, emptied)
        elif self._may_replace(there, _name(target), found):
            pairs.append((path, target))

    def _may_replace(self, there: Entry, name: str, by: Entry | None = None) -> bool:
        """Whether a file may go, as the user says; never a folder, nor a file for a folder."""
        if there.kind is Kind.FOLDER or (by is not None and by.kind is Kind.FOLDER):
            what = "folder" if there.kind is Kind.FOLDER else "file"
            self._problem(f"{name}: a {what} of this name is there already")
            return False
        choice = self._always
        if choice is None:
            answer = self._ask(name)
            choice = answer.choice
            if answer.for_all:
                self._always = choice
        if choice is Choice.STOP:
            self.stop()
        self._go_on()
        return choice is Choice.REPLACE

    def _command(self, vm: There, command: str, names: Iterable[bytes]) -> None:
        """Runs it in the VM, and keeps what it says went wrong."""
        self._go_on()
        said = vm.run(command, names)
        self._go_on()
        if said is not None:
            lines = said.splitlines()[:MOST_PROBLEMS]
            self.progress.problems += (self._as_meant(line) for line in lines)

    def _counted(self, pieces: Iterable[bytes]) -> Iterator[bytes]:
        for piece in pieces:
            self._go_on()
            yield piece
            self.progress.done += len(piece)

    def _problem(self, said: str) -> None:
        self.progress.problems.append(said)
        if len(self.progress.problems) >= MOST_PROBLEMS:
            raise TooMany(f"Horda stopped after {MOST_PROBLEMS} problems")

    def _go_on(self) -> None:
        if self.stopped:
            raise Stopped

    def _beside(self, target: bytes) -> bytes:
        """Where a file is until it is whole: next to its place, so on the same disk, under a short
        name of its own, the same each time, so that a later copy replaces what a lost connection
        left."""
        folder, name = split(target)
        own = f".horda-{hashlib.sha256(name).hexdigest()[:16]}.part"
        self._meant[own] = readable(name)
        return inside(folder, own.encode())

    def _as_meant(self, said: str) -> str:
        """What went wrong, of the files as the user knows them."""
        return _PART.sub(lambda found: self._meant.get(found[0], found[0]), said)


class TooMany(Exception):
    """So much went wrong that the rest isn't tried."""


def _name(path: bytes) -> str:
    return readable(split(path)[1]) or "/"
