"""Copying between this computer and a VM, and inside one, without a window: the VM is this
computer's own sftp-server and sh, the other side of the tests' ssh. And a VM that lies."""

import os
import struct
import sys
from pathlib import Path

import pytest

from horda.copying import Answer, Choice, Job, Stopped
from horda.files import MOST_SHOWN, FilesError, Here, Kind, Lost, readable, start_of
from horda.sftp import There
from horda.worker import Worker
from tests.desktop import wait_until
from tests.sshd import SFTP_SERVER

ODD = [b"shop & co", b"it's $HOME `id`", b"two\nlines\n", b"\xff not utf-8", b"-rf", b" lead"]


def here_as_vm() -> There:
    vm = There([SFTP_SERVER], lambda command: ["sh", "-c", command])
    vm.open()
    return vm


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

    class Slow:
        """The VM's side, until the user stops it in the middle of the big file."""

        def __getattr__(self, name):
            return getattr(vm, name)

        def read(self, path):
            for count, piece in enumerate(vm.read(path)):
                if count == 5:
                    job.stop()
                yield piece

    with pytest.raises(Stopped):
        job.across(Slow(), [theirs + b"/a", theirs + b"/big"], Here(), mine, move=True)
    assert tree(mine) == {b"a": b"small"}
    assert tree(theirs) == {b"big": BIG}
    # The connection is still good: the answers that nobody waited for are dropped.
    assert vm.look(theirs + b"/big").size == len(BIG)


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
        assert found[b"file"].size == 3 and found[b"run"].executable
        with pytest.raises(FilesError, match="gone: No such file"):
            side.entries(mine + b"/gone")


def test_a_name_shows_as_one_line_with_nothing_hidden_in_it():
    assert readable(b"two\nlines \xff") == "two\ufffdlines \ufffd"
    assert readable("cod\u202etxt.exe".encode()) == "cod\ufffdtxt.exe"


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
