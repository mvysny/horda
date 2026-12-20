"""Copying between this computer and a VM, and inside one, without a window: the VM is this
computer's own sftp-server and sh, the other side of the tests' ssh. And a VM that lies."""

import gc
import os
import resource
import shutil
import signal
import struct
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QLineEdit

from horda.copying import Answer, Choice, Job, Stopped
from horda.files import (
    MOST_SHOWN,
    FilesError,
    Here,
    Kind,
    Lost,
    edited,
    readable,
    start_of,
    to_edit,
)
from horda.sftp import There
from horda.worker import Worker
from tests.desktop import wait_until
from tests.sshd import SFTP_SERVER

ODD = [b"shop & co", b"it's $HOME `id`", b"two\nlines\n", b"\xff not utf-8", b"-rf", b" lead"]


def here_as_vm(first: str = "") -> There:
    """With `first`, what its shells do before anything else, such as to set a limit."""
    server = ["sh", "-c", f"{first} exec {SFTP_SERVER}"]
    vm = There(server, lambda command: ["sh", "-c", f"{first} {command}"])
    vm.open()
    return vm


FULL = 'trap "" XFSZ; ulimit -f 1000;'
"""No file gets longer than half a MiB, or a whole one: what writes more fails in the middle of it,
as on a full disk."""


class Midway:
    """One side, where something happens in the middle of the first big file that is read."""

    def __init__(self, vm: Here | There, happens: Callable[[], object]) -> None:
        self._vm = vm
        self._happens = happens

    def __getattr__(self, name: str):
        return getattr(self._vm, name)

    def read(self, path: bytes) -> Iterator[bytes]:
        for count, piece in enumerate(self._vm.read(path)):
            if count == 5:
                self._happens()
            yield piece


def mode(path: bytes) -> int:
    return os.stat(path).st_mode & 0o777


def always(choice: Choice) -> Callable[[str], Answer]:
    return lambda name: Answer(choice)


@pytest.fixture
def vm():
    vm = here_as_vm()
    yield vm
    vm.stop()


@pytest.fixture
def sides(tmp_path) -> tuple[bytes, bytes]:
    """A folder of this computer's, and one of the VM's."""
    for name in ("here", "there"):
        (tmp_path / name).mkdir()
    return os.fsencode(tmp_path / "here"), os.fsencode(tmp_path / "there")


def never(name: str) -> Answer:
    raise AssertionError(f"asked about {name}")


def tree(folder: bytes) -> dict[bytes, bytes | None]:
    """What is in the folder, at any depth: each file's content, and None for a folder."""
    found: dict[bytes, bytes | None] = {}
    for at, folders, files in os.walk(folder):
        base = at[len(folder) + 1 :]
        found |= {os.path.join(base, each): None for each in folders}
        found |= {
            os.path.join(base, each): Path(os.fsdecode(at), os.fsdecode(each)).read_bytes()
            for each in files
        }
    return found


def make(folder: bytes, files: dict[bytes, bytes]) -> None:
    for name, content in files.items():
        path = Path(os.fsdecode(os.path.join(folder, name)))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


BIG = os.urandom(3 * 2**20 + 17)


@pytest.mark.parametrize("to_vm", [True, False])
@pytest.mark.parametrize("move", [True, False])
def test_copies_and_moves_everything_both_ways(vm, sides, to_vm, move):
    mine, theirs = sides if to_vm else reversed(sides)
    make(mine, {b"src/big": BIG, b"src/deep/er/empty": b"", **{each: each for each in ODD}})
    os.mkdir(mine + b"/src/bare")
    before = tree(mine)
    source, target = (Here(), vm) if to_vm else (vm, Here())
    job = Job(never)
    paths = [mine + b"/" + name for name in os.listdir(mine)]
    job.across(source, paths, target, theirs, move=move)
    assert job.progress.problems == []
    assert tree(theirs) == before
    assert tree(mine) == ({} if move else before)
    assert job.progress.done == job.progress.total == len(BIG) + sum(map(len, ODD))
    assert job.progress.files == 2 + len(ODD)


def test_a_script_stays_executable_in_the_vm_and_never_here(vm, sides):
    mine, theirs = sides
    make(mine, {b"run": b"#!/bin/sh\n"})
    os.chmod(mine + b"/run", 0o755)
    Job(never).across(Here(), [mine + b"/run"], vm, theirs, move=False)
    assert os.access(theirs + b"/run", os.X_OK)
    os.mkdir(mine + b"/back")
    Job(never).across(vm, [theirs + b"/run"], Here(), mine + b"/back", move=False)
    assert not os.stat(mine + b"/back/run").st_mode & 0o111


def test_links_and_pipes_stay_behind_and_are_named(vm, sides):
    mine, theirs = sides
    make(theirs, {b"src/file": b"x"})
    os.symlink(b"/etc", theirs + b"/src/etc")
    os.mkfifo(theirs + b"/src/pipe")
    job = Job(never)
    job.across(vm, [theirs + b"/src"], Here(), mine, move=True)
    assert tree(mine) == {b"src": None, b"src/file": b"x"}
    assert job.progress.links == ["etc"]
    assert job.progress.problems == ["pipe: it is no file, so left out"]
    assert sorted(os.listdir(theirs + b"/src")) == [b"etc", b"pipe"]


@pytest.mark.parametrize("inside", [True, False])
def test_asks_for_each_file_that_is_there_until_told_for_all(vm, sides, inside):
    mine, theirs = sides
    make(mine, {b"src/a": b"new", b"src/b": b"new", b"src/c": b"new", b"src/sub/d": b"new"})
    make(theirs, {b"src/a": b"old", b"src/b": b"old", b"src/c": b"old", b"src/kept": b"old"})
    asked = []

    def ask(name: str) -> Answer:
        asked.append(name)
        return Answer(Choice.REPLACE if name == "a" else Choice.SKIP, for_all=name == "b")

    job = Job(ask)
    if inside:
        job.within(vm, [mine + b"/src"], theirs, move=True)
    else:
        job.across(Here(), [mine + b"/src"], vm, theirs, move=True)
    assert asked == ["a", "b"]
    assert job.progress.problems == []
    assert tree(theirs + b"/src") == {
        b"a": b"new", b"b": b"old", b"c": b"old", b"kept": b"old", b"sub": None, b"sub/d": b"new",
    }  # fmt: skip
    # What was skipped stays, with its folder.
    assert tree(mine) == {b"src": None, b"src/b": b"new", b"src/c": b"new"}


@pytest.mark.parametrize("inside", [True, False])
def test_a_file_never_takes_the_place_of_a_folder_nor_a_folder_of_a_file(vm, sides, inside):
    mine, theirs = sides
    make(mine, {b"one": b"file", b"two/in": b"x", b"three": b"file"})
    make(theirs, {b"one/in": b"old", b"two": b"old"})
    job = Job(never)
    paths = [mine + b"/one", mine + b"/two", mine + b"/three"]
    if inside:
        job.within(vm, paths, theirs, move=True)
    else:
        job.across(Here(), paths, vm, theirs, move=True)
    assert job.progress.problems == [
        "one: a folder of this name is there already",
        "two: a file of this name is there already",
    ]
    assert tree(theirs) == {b"one": None, b"one/in": b"old", b"two": b"old", b"three": b"file"}
    assert tree(mine) == {b"one": b"file", b"two": None, b"two/in": b"x"}


@pytest.mark.parametrize("move", [True, False])
def test_inside_a_vm_its_own_programs_copy_links_and_all(vm, sides, move):
    mine, theirs = sides
    make(mine, {b"src/file": b"x", **{each: each for each in ODD}})
    os.symlink(b"file", mine + b"/src/link")
    paths = [mine + b"/" + name for name in os.listdir(mine)]
    before = tree(mine)
    job = Job(never)
    job.within(vm, paths, theirs, move=move)
    assert job.progress.problems == []
    assert tree(theirs) == before and os.readlink(theirs + b"/src/link") == b"file"
    assert tree(mine) == ({} if move else before)


def test_refuses_a_folder_into_itself_and_a_copy_onto_itself(vm, sides):
    mine, _ = sides
    make(mine, {b"src/file": b"x"})
    job = Job(never)
    job.within(vm, [mine + b"/src"], mine + b"/src", move=False)
    job.within(vm, [mine + b"/src"], mine, move=True)
    assert job.progress.problems == [
        "src: a folder can't go into itself",
        "src: it is in this folder already",
    ]
    assert tree(mine) == {b"src": None, b"src/file": b"x"}


def test_deletes_in_the_vm_but_never_what_a_link_leads_to(vm, sides):
    mine, theirs = sides
    make(mine, {b"kept": b"x"})
    make(theirs, {each + b"/in": b"x" for each in ODD})
    os.symlink(mine, theirs + b"/link")
    Job(never).delete(vm, [theirs + b"/" + name for name in os.listdir(theirs)])
    assert tree(theirs) == {} and tree(mine) == {b"kept": b"x"}


def test_stopped_in_the_middle_leaves_no_half_a_file(vm, sides):
    mine, theirs = sides
    make(theirs, {b"a": b"small", b"big": BIG})
    job = Job(never)
    with pytest.raises(Stopped) as stopped:
        paths = [theirs + b"/a", theirs + b"/big"]
        job.across(Midway(vm, job.stop), paths, Here(), mine, move=True)
    assert tree(mine) == {b"a": b"small"}
    assert tree(theirs) == {b"big": BIG}
    # The connection is still good: the answers that nobody waited for are dropped.
    assert vm.look(theirs + b"/big").size == len(BIG)
    # And the file was closed in the VM by then, not once the error is forgotten, which may be on
    # another thread, in the middle of what this one asks.
    asked = vm._asked
    del stopped
    gc.collect()
    assert vm._asked == asked


def test_a_connection_lost_in_the_middle_is_said_and_leaves_no_half_a_file(vm, sides):
    mine, theirs = sides
    make(theirs, {b"big": BIG})
    source = Midway(vm, lambda: os.kill(vm._ssh.pid, signal.SIGKILL))
    with pytest.raises(Lost, match="the connection ended"):
        Job(never).across(source, [theirs + b"/big"], Here(), mine, move=True)
    assert tree(mine) == {}
    # Whatever is asked of it after that says the same.
    for ask in (vm.entries, vm.look, vm.remove, lambda path: list(vm.read(path))):
        with pytest.raises(Lost, match="the connection ended"):
            ask(theirs)


def test_says_that_half_a_copy_may_stay_where_the_connection_was_lost(vm, sides):
    """In the VM, where nobody can take it away any more."""
    mine, theirs = sides
    make(mine, {b"big": BIG})
    source = Midway(Here(), lambda: os.kill(vm._ssh.pid, signal.SIGKILL))
    job = Job(never)
    with pytest.raises(Lost):
        job.across(source, [mine + b"/big"], vm, theirs, move=True)
    assert len(tree(theirs)) == 1 and tree(mine) == {b"big": BIG}
    assert job.progress.problems == ["half a copy may stay in the VM, as .horda-….part"]


@pytest.mark.parametrize("move", [True, False])
def test_on_a_full_disk_in_the_vm_no_half_a_file_takes_the_place_of_a_whole_one(sides, move):
    mine, theirs = sides
    if move:  # to another disk, as `mv` copies only then
        theirs = other_disk(theirs)
    vm = here_as_vm(FULL)
    make(mine, {b"big": BIG, b"new": BIG, b"small": b"new", b"src/in": BIG, b"src/fits": b"x"})
    make(theirs, {b"big": b"old", b"small": b"old"})
    before = tree(mine)
    job = Job(always(Choice.REPLACE))
    job.within(vm, [mine + b"/" + name for name in os.listdir(mine)], theirs, move=move)
    assert tree(theirs) == {b"big": b"old", b"small": b"new"}
    if move:
        del before[b"small"]
    assert tree(mine) == before
    # Said of the file that the user knows, not of Horda's own name for it.
    problems = "\n".join(job.progress.problems)
    assert len(job.progress.problems) == 3 and ".part" not in problems
    assert all(f"/{name}'" in problems for name in ("big", "new", "src/in"))
    vm.stop()


_MADE: list[str] = []


def other_disk(beside: bytes) -> bytes:
    """A folder on another file system than this one, taken away after the test."""
    folder = tempfile.mkdtemp(prefix="horda-test-", dir="/dev/shm")
    _MADE.append(folder)
    if os.stat(folder).st_dev == os.stat(beside).st_dev:
        pytest.skip("/dev/shm is on the same disk as the tests' folders")
    return os.fsencode(folder)


@pytest.fixture(autouse=True)
def other_disks_gone() -> Iterator[None]:
    yield
    while _MADE:
        shutil.rmtree(_MADE.pop())


def test_moves_to_another_disk_in_the_vm(vm, sides):
    mine, theirs = sides
    theirs = other_disk(theirs)
    make(mine, {b"src/file": b"x", **{each: each for each in ODD}})
    os.symlink(b"file", mine + b"/src/link")
    before = tree(mine)
    job = Job(never)
    job.within(vm, [mine + b"/" + name for name in os.listdir(mine)], theirs, move=True)
    assert job.progress.problems == []
    assert tree(theirs) == before and os.readlink(theirs + b"/src/link") == b"file"
    assert tree(mine) == {}


@pytest.mark.parametrize("cleans", [True, False])
def test_stopped_inside_a_vm_it_cleans_up_or_says_that_it_could_not(sides, tmp_path, cleans):
    """Though the window asks for the end again each second, also while it cleans up."""
    mine, theirs = sides
    tools = tmp_path / "tools"
    tools.mkdir()
    scripts = {
        "cp": 'for into; do :; done; echo half > "$into"; exec sleep 60',
        "rm": f'{shutil.which("sleep")} 0.3; exec {shutil.which("rm")} "$@"'
        if cleans
        else 'case "$*" in *.part*) [ ! -e "$3" ] || { echo "rm: no way" >&2; exit 1; } ;; esac',
    }
    for name, script in scripts.items():
        (tools / name).write_text(f"#!/bin/sh\n{script}\n")
        (tools / name).chmod(0o755)
    vm = here_as_vm(f"PATH={tools}:$PATH; export PATH;")
    make(mine, {b"big": BIG})
    job, worker, ended = Job(never), Worker(), []
    worker.do(
        lambda: job.within(vm, [mine + b"/big"], theirs, move=False), ended.append, ended.append
    )
    wait_until(lambda: tree(theirs))
    job.stop()

    def over() -> bool:
        vm.interrupt()
        return bool(ended)

    wait_until(over)
    assert isinstance(ended[0], Stopped)
    if cleans:
        assert tree(theirs) == {} and job.progress.problems == []
    else:
        assert len(tree(theirs)) == 1
        assert "half" in job.progress.problems[0] and "no way" in job.progress.problems[0]
    worker.end()
    vm.stop()


@pytest.mark.parametrize("to_vm", [True, False])
def test_a_file_that_can_t_be_written_is_named_as_the_user_knows_it(sides, to_vm):
    mine, theirs = sides
    vm = here_as_vm(FULL if to_vm else "")
    make(mine, {b"big": BIG, b"small": b"x"})
    source, target = (Here(), vm) if to_vm else (vm, Here())
    job = Job(never)
    before = resource.getrlimit(resource.RLIMIT_FSIZE)
    if not to_vm:
        resource.setrlimit(resource.RLIMIT_FSIZE, (2**19, before[1]))
    try:
        job.across(source, [mine + b"/big", mine + b"/small"], target, theirs, move=True)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, before)
    assert job.progress.problems == ["big: Failure" if to_vm else "big: File too large"]
    assert tree(theirs) == {b"small": b"x"} and tree(mine) == {b"big": BIG}
    vm.stop()


def test_a_folder_that_could_not_be_moved_stays_with_the_empty_ones_in_it(vm, sides):
    mine, theirs = sides
    make(mine, {b"src/sub/file": b"x"})
    os.makedirs(mine + b"/src/bare/deeper")
    make(theirs, {b"src": b"a file"})
    before = tree(mine)
    job = Job(never)
    job.across(Here(), [mine + b"/src"], vm, theirs, move=True)
    assert job.progress.problems == ["src: a file of this name is there already"]
    assert tree(mine) == before and tree(theirs) == {b"src": b"a file"}


@pytest.mark.parametrize("to_vm", [True, False])
def test_what_is_private_stays_so_on_the_other_side(vm, sides, to_vm):
    mine, theirs = sides
    make(mine, {b"keys/id": b"secret", b"keys/id.pub": b"public", b"shut/in": b"x"})
    modes = {b"/keys": 0o700, b"/keys/id": 0o600, b"/keys/id.pub": 0o644, b"/shut": 0o555}
    for name, its in modes.items():
        os.chmod(mine + name, its)
    os.mkdir(theirs + b"/keys")
    os.chmod(theirs + b"/keys", 0o750)
    source, target = (Here(), vm) if to_vm else (vm, Here())
    job = Job(never)
    # As a lost connection left it, open to all.
    left = os.path.dirname(job._beside(theirs + b"/keys/id")), job._beside(theirs + b"/keys/id")
    make(left[0], {os.path.basename(left[1]): b"left"})
    os.chmod(left[1], 0o666)
    job.across(source, [mine + b"/keys", mine + b"/shut"], target, theirs, move=False)
    assert job.progress.problems == []
    assert tree(theirs) == tree(mine)
    assert mode(theirs + b"/keys/id") == 0o600 and mode(theirs + b"/keys/id.pub") == 0o644
    # A folder that was there keeps its own; a new one can always be written to by its owner.
    assert mode(theirs + b"/keys") == 0o750 and mode(theirs + b"/shut") == 0o755
    Job(never).across(source, [mine + b"/keys"], target, theirs + b"/shut", move=False)
    assert mode(theirs + b"/shut/keys") == 0o700
    os.chmod(mine + b"/shut", 0o755)  # for pytest to take it away


def trash_of_the_tests(here: bytes) -> bytes:
    """The Trash of the tests' own XDG_DATA_HOME: one for a file on another disk is at its top."""
    data = os.fsencode(os.environ["XDG_DATA_HOME"])
    assert os.stat(here).st_dev == os.stat(os.path.dirname(data)).st_dev
    return data + b"/Trash"


def test_the_trash_is_where_the_spec_has_it_but_for_a_name_that_isnt_utf8(sides):
    """Qt finds no file whose name isn't UTF-8 (R_qt_trash): an error, and it stays."""
    mine, _ = sides
    trash = trash_of_the_tests(mine)
    make(mine, {b"stale": b"z", b"odd-\xff": b"x"})
    Here().trash(mine + b"/stale")
    with open(trash + b"/files/stale", "rb") as trashed:
        assert trashed.read() == b"z"
    with open(trash + b"/info/stale.trashinfo", "rb") as info:
        assert b"\nPath=" + mine + b"/stale\n" in info.read()
    with pytest.raises(FilesError, match="a name that isn't UTF-8 can't go to the Trash"):
        Here().trash(mine + b"/odd-\xff")
    assert tree(mine) == {b"odd-\xff": b"x"}


@pytest.mark.skipif(os.geteuid() == 0, reason="root takes a file out of any folder")
def test_a_file_that_cant_leave_its_folder_is_an_error_and_not_in_the_trash(sides):
    """Qt answers that it moved it, where it only linked it into the Trash (R_qt_trash)."""
    mine, _ = sides
    trash = trash_of_the_tests(mine)
    make(mine, {b"shut/kept": b"y"})
    os.chmod(mine + b"/shut", 0o555)
    try:
        with pytest.raises(FilesError, match="kept: it can't be taken out of its folder"):
            Here().trash(mine + b"/shut/kept")
    finally:
        os.chmod(mine + b"/shut", 0o755)
    assert tree(mine) == {b"shut": None, b"shut/kept": b"y"}
    names = {*os.listdir(trash + b"/files"), *os.listdir(trash + b"/info")}
    assert not any(name.startswith(b"kept") for name in names)


def test_a_stop_holds_for_the_trash_too(sides):
    mine, _ = sides
    trashed: list[bytes] = []
    job = Job(never)

    class Trashing(Here):
        def trash(self, path: bytes) -> None:
            trashed.append(path)
            job.stop()

    paths = [mine + b"/1", mine + b"/2"]
    for _ in range(2):  # in the middle, and then before it begins
        with pytest.raises(Stopped):
            job.delete(Trashing(), paths)
    assert trashed == [mine + b"/1"]


def test_says_no_number_where_the_vm_does_the_work(vm, sides):
    mine, theirs = sides
    make(mine, {b"a/b": b"x"})
    copied, deleted = Job(never), Job(never)
    copied.within(vm, [mine + b"/a"], theirs, move=False)
    deleted.delete(vm, [mine + b"/a"])
    assert copied.progress.files is None and deleted.progress.files is None


def test_interrupt_ends_the_command_in_the_vm_too(sides):
    mine, _ = sides
    vm = here_as_vm()
    pid = Path(os.fsdecode(mine), "pid")
    worker, said = Worker(), []
    command = f'sh -c "echo \\$\\$ > {pid}; exec sleep 60"'.replace("\\$", "$")
    worker.do(lambda: vm.run(f"exec {command}", []), said.append, said.append)
    wait_until(lambda: pid.exists() and pid.read_text().strip())
    vm.interrupt()
    wait_until(lambda: said)
    assert isinstance(said[0], str)  # that it was ended, as each shell words it
    worker.end()
    vm.stop()


def test_the_start_of_a_file_is_text_unless_it_has_a_nul(vm, sides):
    mine, _ = sides
    make(mine, {b"text": "käse\n".encode(), b"binary": b"ELF\0", b"long": b"x" * (MOST_SHOWN + 1)})
    for side in (Here(), vm):
        assert start_of(side, mine + b"/text").text == "käse\n"
        assert start_of(side, mine + b"/binary").text is None
        long = start_of(side, mine + b"/long")
        assert long.more and long.text is not None and len(long.text) == MOST_SHOWN
        with pytest.raises(FilesError, match="here"):
            start_of(side, mine)
    assert start_of(vm, b"/proc/self/status").text  # though it says that it is empty


def test_lists_what_is_there_and_what_can_be_gone_into(vm, sides):
    mine, _ = sides
    make(mine, {b"folder/in": b"", b"file": b"123", b"run": b""})
    os.chmod(mine + b"/run", 0o755)
    os.symlink(b"folder", mine + b"/to-folder")
    os.symlink(b"gone", mine + b"/to-nothing")
    for side in (Here(), vm):
        found = {each.name: each for each in side.entries(mine)}
        assert {name: (each.kind, each.opens) for name, each in found.items()} == {
            b"folder": (Kind.FOLDER, True),
            b"file": (Kind.FILE, False),
            b"run": (Kind.FILE, False),
            b"to-folder": (Kind.LINK, True),
            b"to-nothing": (Kind.LINK, False),
        }
        assert found[b"file"].size == 3 and found[b"run"].permissions == 0o755
        with pytest.raises(FilesError, match="gone: No such file"):
            side.entries(mine + b"/gone")


def test_a_name_shows_as_one_line_with_nothing_hidden_in_it():
    assert readable(b"two\nlines \xff") == "two\ufffdlines \ufffd"
    assert readable("cod\u202etxt.exe".encode()) == "cod\ufffdtxt.exe"


@pytest.mark.parametrize(
    "name",
    [
        *ODD,
        "Screenshot 5\u202fPM.png".encode(),
        "a\u00a0b".encode(),
        "\U0001f468\u200d\U0001f469".encode(),
        "cod\u202etxt.exe".encode(),
        "\uef80 \uefff".encode(),  # what stands for a byte, in the name itself
        bytes(range(1, 256)).replace(b"/", b""),
    ],
)
def test_a_name_comes_back_from_the_line_to_edit_as_it_was(name):
    line = QLineEdit(to_edit(name))
    assert edited(line.text()) == name
    line.end(False)
    line.insert(".bak")
    assert edited(line.text()) == name + b".bak"


def lying(*answers: bytes) -> There:
    """A VM whose SFTP server says these after each other, whatever it is asked. `{n}`'s place is
    taken by the number of the request it answers."""
    script = (
        "import sys, struct\n"
        "def read():\n"
        "    size = sys.stdin.buffer.read(4)\n"
        "    return sys.stdin.buffer.read(struct.unpack('>I', size)[0]) if size else sys.exit()\n"
        f"for answer in {list(answers)!r}:\n"
        "    asked = read()\n"
        "    answer = answer[:1] + (asked[1:5] if answer[0] != 2 else b'') + answer[1:]\n"
        "    sys.stdout.buffer.write(struct.pack('>I', len(answer)) + answer)\n"
        "    sys.stdout.buffer.flush()\n"
        "read()\n"
    )
    vm = There([sys.executable, "-I", "-c", script], lambda command: ["false"])
    vm.open()
    return vm


HELLO = b"\x02" + struct.pack(">I", 3)
HANDLE = b"\x66" + struct.pack(">I", 1) + b"h"


def names(*said: bytes) -> bytes:
    """An answer to READDIR: files of these names."""
    answer = b"\x68" + struct.pack(">I", len(said))
    for name in said:
        answer += (
            struct.pack(">I", len(name)) + name + struct.pack(">IIIII", 0, 4, 0o100644, 0, 0)[:12]
        )
    return answer


@pytest.mark.parametrize("name", [b"../../.bashrc", b"/etc/passwd", b"a/b", b"", b"a\0b"])
def test_a_vm_can_t_name_a_file_out_of_its_folder(name):
    vm = lying(HELLO, HANDLE, names(name))
    with pytest.raises(FilesError, match="none can be"):
        vm.entries(b"/home")
    vm.stop()


def test_a_vm_can_t_fill_the_memory_with_long_names():
    vm = lying(HELLO, HANDLE, names(b"x" * 255, b"y" * 256))
    with pytest.raises(FilesError, match="256 bytes") as refused:
        vm.entries(b"/home")
    assert len(str(refused.value)) < 300
    vm.stop()


@pytest.mark.parametrize(
    "answer", [b"\x68" + struct.pack(">I", 0), b"\x68" + struct.pack(">I", 2**32 - 1), b"\x99"]
)
def test_an_answer_that_makes_no_sense_ends_the_connection(answer):
    vm = lying(HELLO, HANDLE, answer)
    with pytest.raises(Lost):
        vm.entries(b"/home")
    vm.stop()


def test_says_so_when_a_login_shell_prints_before_the_server():
    vm = There(["sh", "-c", f"echo Welcome to web; exec {SFTP_SERVER}"], lambda command: ["false"])
    with pytest.raises(Lost, match="bashrc"):
        vm.open()


def test_says_why_ssh_failed():
    vm = There(["sh", "-c", "echo no route >&2; exit 255"], lambda command: ["false"])
    with pytest.raises(Lost, match="no route"):
        vm.open()
