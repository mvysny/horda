"""The terminals that herdr-core keeps, by the commands alone, on the real one: see horda.herdr.
Those in the whole window are test_herdr_terminals.py's."""

import contextlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from horda import herdr, shell
from horda.shell import MARK, Program, Session
from horda.ssh import in_sh
from horda.terminal import PaintFilter
from tests.support.desktop import wait_until
from tests.support.herdr import needs_herdr
from tests.support.hosts import HERDR_CORE, own_herdr

SHELLS = ["bash", "fish"]


class VM:
    """A home folder and a core of its own, whose login shell says where it is and what marks it."""

    def __init__(self, folder: Path) -> None:
        self.home = folder.resolve() / "home"
        self.home.mkdir()
        self.said = folder / "said"
        self.runtime = Path(tempfile.mkdtemp(prefix="horda-hc-"))
        self.environment = own_herdr(self.runtime, self.home)
        # Not the PATH of whoever runs the tests: a claude of theirs would run in place of the VM's.
        core = folder / "core"
        core.mkdir()
        if HERDR_CORE is not None:
            (core / "herdr-core").symlink_to(HERDR_CORE)
        self.environment["PATH"] = f"{core}:/usr/bin:/bin"
        self.login("exec sleep 600")

    def login(self, then: str) -> None:
        login = self.home.parent / "login-shell"
        login.write_text(
            f'#!/bin/sh\n[ "$1" != -c ] || exec sh -c "$2"\n[ "$2" != -c ] || exec sh -c "$3"\n'
            f'echo "$(pwd -P) ${MARK}" > {self.said}\n{then}\n'
        )
        login.chmod(0o755)
        self.environment["SHELL"] = str(login)

    def run(self, command: str, shell: str = "bash") -> subprocess.CompletedProcess[str]:
        """As ssh does, by the VM's login shell, in the home folder."""
        program = shutil.which(shell)
        if program is None:
            pytest.skip(f"no {shell} here")
        argv = [program, "-c", in_sh(command)]
        return subprocess.run(
            argv, env=self.environment, cwd=self.home, capture_output=True, text=True
        )

    def created(self, command: str, shell: str = "bash") -> str:
        """What the shell of the terminal that `command` made says."""
        self.said.unlink(missing_ok=True)
        answer = self.run(command, shell)
        assert answer.returncode == 0, answer.stderr
        wait_until(lambda: self.said.exists() and self.said.read_text().endswith("\n"))
        return self.said.read_text().strip()

    def sessions(self) -> list[Session]:
        return herdr.parse_sessions(self.run(herdr.LIST_COMMAND).stdout)

    def hc(self, *args: str) -> str:
        assert HERDR_CORE is not None
        argv = [HERDR_CORE, *args]
        return subprocess.run(argv, env=self.environment, capture_output=True, text=True).stdout


@pytest.fixture
def vm(tmp_path: Path) -> Iterator[VM]:
    made = VM(tmp_path)
    yield made
    made.hc("server", "stop")
    shutil.rmtree(made.runtime, ignore_errors=True)


@needs_herdr
@pytest.mark.parametrize("shell_", SHELLS)
def test_starts_in_a_folder_whatever_its_name_and_keeps_its_group(vm, tmp_path, shell_):
    name = 'it\'s $(touch pwned) `touch pwned` \\ "x" ; touch pwned'
    (vm.home / "work" / name).mkdir(parents=True)
    command = herdr.create(f"work/{name}", None, "1a", group=f"work/{name}")
    assert vm.created(command, shell_) == f"{vm.home}/work/{name} 1a"
    command = herdr.create(str(vm.home / "work"), None, "2b", Program.CLAUDE, "")
    claude = vm.home / ".local/bin/claude"
    claude.parent.mkdir(parents=True)
    claude.write_text(f'#!/bin/sh\necho "$(pwd -P) ${MARK}" > {vm.said}\nexec sleep 600\n')
    claude.chmod(0o755)
    vm.environment["PATH"] += f":{claude.parent}"  # as a login shell's profile does
    assert vm.created(command, shell_) == f"{vm.home}/work 2b"
    assert not list(tmp_path.rglob("pwned"))
    one, two = vm.sessions()
    assert (one.mark, one.program, one.folder, one.group) == ("1a", None, *[f"work/{name}"] * 2)
    assert (two.mark, two.program, two.folder, two.group) == ("2b", Program.CLAUDE, "work", "")


@needs_herdr
def test_follows_the_shell_of_another_terminal(vm):
    (vm.home / "work/shop/src").mkdir(parents=True)
    vm.login("cd src; exec sleep 600")
    vm.created(herdr.create("work/shop", None, "0f"))
    wait_until(lambda: vm.run(herdr.pane_folder("=horda-0f")).stdout.strip().endswith("/src"))
    vm.login("exec sleep 600")
    assert vm.created(herdr.create("work", "0f", "3c")) == f"{vm.home}/work/shop/src 3c"


@needs_herdr
def test_says_what_is_missing(vm, tmp_path):
    assert vm.run(herdr.create("", None, "4d", Program.CLAUDE)).returncode == shell.NO_PROGRAM
    tools = tmp_path / "bin"
    tools.mkdir()
    for tool in ("sh", "base64"):
        (tools / tool).symlink_to(shutil.which(tool))
    vm.environment["PATH"] = str(tools)
    assert vm.run(herdr.create("", None, "4d")).returncode == shell.NO_TMUX
    listed = vm.run(herdr.LIST_COMMAND)
    assert (listed.returncode, listed.stdout) == (0, "")
    assert not any(vm.runtime.iterdir())


@needs_herdr
def test_ends_a_terminal_but_first_says_what_runs_in_it(vm):
    vm.login("sleep 601 & exec sleep 600")
    vm.created(herdr.create("", None, "5e"))
    [session] = vm.sessions()
    for target in (session.target, "=horda-5e"):
        assert vm.run(herdr.running(target)).stdout == "sleep\n"
        refused = vm.run(herdr.end(target, False))
        assert (refused.returncode, refused.stdout) == (shell.RUNNING, "sleep\n")
    assert vm.run(herdr.end("=horda-5e", True)).returncode == 0
    assert vm.sessions() == []
    # Once more, and of one that never was.
    assert vm.run(herdr.end("=horda-5e", False)).returncode == 0
    assert vm.run(herdr.end("=horda-99", True)).returncode == 0
    assert vm.run(herdr.running("=horda-5e")).stdout == ""


Attach = Callable[..., tuple[subprocess.Popen[bytes], Callable[[str], bytes]]]


@pytest.fixture
def attach(vm: VM) -> Iterator[Attach]:
    """Attaches in a pty of its own, and gives the program and what reads until some text came."""
    started = []

    def begin(target: str) -> tuple[subprocess.Popen[bytes], Callable[[str], bytes]]:
        ours, its = os.openpty()
        program = subprocess.Popen(
            ["sh", "-c", herdr.attach(target)], env=vm.environment, cwd=vm.home,
            stdin=its, stdout=its, stderr=its, start_new_session=True,
        )  # fmt: skip
        os.close(its)
        os.set_blocking(ours, False)
        started.append((program, ours))
        shown = bytearray()

        def until(text: str) -> bytes:
            def came() -> bool:
                with contextlib.suppress(OSError):  # nothing there now, or nothing will come
                    shown.extend(os.read(ours, 65536))
                return text.encode() in shown

            wait_until(came)
            return bytes(shown)

        begin.type = lambda typed: os.write(ours, typed)
        return program, until

    yield begin
    for program, ours in started:
        program.kill()
        program.wait()
        os.close(ours)


@needs_herdr
def test_attach_empties_the_history_and_says_how_it_ended(vm, attach):
    vm.login("stty -echo; echo ready; read a; echo $a; read b; exit 3")
    vm.created(herdr.create("", None, "6f"))
    program, until = attach("=horda-6f")
    assert until("ready").index(b"\x1b[3J") < until("ready").index(b"\x18")
    attach.type(b"typed\n")
    until("typed")
    config = [each for each in vm.runtime.iterdir() if each.name.startswith("horda.")]
    assert len(config) == 1
    # Of a shell, an exit status is no failure.
    attach.type(b"\n")
    assert program.wait(10) == 0
    assert not [each for each in vm.runtime.iterdir() if each.name.startswith("horda.")]
    program, _ = attach("=horda-6f")
    assert program.wait(10) == 0
    program, _ = attach("=horda-77")
    assert program.wait(10) == shell.GONE


@needs_herdr
def test_ctrl_backslash_reaches_the_program_and_the_users_config_stays(vm, attach):
    own = vm.home / ".config/herdr-core/config.toml"
    own.parent.mkdir(parents=True)
    own.write_text('history_mb = 1\ndetach_key = "ctrl+\\\\"\n')
    vm.login("trap 'echo quit' QUIT; echo ready; while :; do sleep 0.1; done")
    vm.created(herdr.create("", None, "8a"))
    program, until = attach("=horda-8a")
    until("ready")
    attach.type(b"\x1c")
    until("quit")
    assert program.poll() is None
    assert own.read_text() == 'history_mb = 1\ndetach_key = "ctrl+\\\\"\n'
    # The one key that is left for that; Horda doesn't send it. The terminal goes on.
    attach.type(herdr.DETACH_KEY)
    assert program.wait(10) not in (0, shell.GONE, shell.TMUX_FAILED, shell.FAILED)
    assert [session.mark for session in vm.sessions()] == ["8a"]
    # What a hangup leaves behind: nothing.
    program, until = attach("=horda-8a")
    until("\x18")
    os.killpg(program.pid, signal.SIGHUP)
    program.wait(10)
    assert not [each for each in vm.runtime.iterdir() if each.name.startswith("horda.")]


@needs_herdr
def test_a_program_that_failed_says_so_with_what_it_said(vm, attach):
    claude = vm.home / ".local/bin/claude"
    claude.parent.mkdir(parents=True)
    vm.environment["PATH"] += f":{claude.parent}"
    for mark, status, ended in (("a1", 1, shell.FAILED), ("a2", 0, 0)):
        claude.write_text(f"#!/bin/sh\necho so sorry\nexit {status}\n")
        claude.chmod(0o755)
        assert vm.run(herdr.create("", None, mark, Program.CLAUDE)).returncode == 0
        wait_until(lambda: vm.sessions() == [])
        program, until = attach(f"=horda-claude-{mark}")
        until("so sorry")
        assert program.wait(10) == ended


@needs_herdr
def test_a_core_that_crashed_is_started_again_with_its_terminals(vm):
    vm.created(herdr.create("", None, "b1"))
    pid = json.loads(vm.hc("server", "status", "--json"))["pid"]
    os.kill(pid, signal.SIGKILL)
    time.sleep(0.2)
    assert [session.mark for session in vm.sessions()] == ["b1"]


def record(address: str, created: object = 1, cwd: object = "/home/me", **more: object) -> object:
    return {"address": address, "created_ms": created, "cwd": cwd, "labels": {}, **more}


def test_reads_the_terminals_the_oldest_first():
    group = shell.kept_group("work/shop")
    made = {"horda": "2c3d", "horda_group": group, "horda_program": "lazygit"}
    records = [
        record("t12", 30, "/home/me/work/shop", labels={"horda": "0a1b", "horda_group": group}),
        record("t13", 30, "/home/me/work/shop", labels=made),
        record("t1b", 20, "/srv/notes", name="notes"),
        record("t2", 10, labels={"horda": "$(x)", "horda_group": "g!", "horda_program": "sh"}),
        # Of another machine that is joined to the core, and what isn't herdr-core's.
        record("phone/t1"),
        record("t3; touch pwned"),
        record("t4", "soon"),
        record("t5", cwd=None),
        record("t6", labels=[]),
        "t7",
    ]
    said = json.dumps({"id": 1, "result": {"terminals": records}})
    # What an `echo` in ~/.bashrc says comes first.
    assert herdr.parse_sessions(f"Welcome!\n/home/me/\n{said}\n") == [
        Session("t2", 10, "", ""),
        Session("t1b", 20, "notes", "/srv/notes"),
        Session("t12", 30, "horda-0a1b", "work/shop", "work/shop"),
        Session("t13", 30, "horda-git-2c3d", "work/shop", "work/shop"),
    ]
    for nothing in ("", "/home/me\n", "/home/me\n{", '/home/me\n{"error": 1}\n', "/h\n{}\n[]"):
        assert herdr.parse_sessions(nothing) == []


@pytest.mark.parametrize("target", ["t0", "t1;x", "phone/t1", "=horda-x", "$3", "=t1", ""])
def test_only_names_that_need_no_quotes_get_into_a_command(target):
    for command in (herdr.attach, herdr.running, herdr.pane_folder):
        with pytest.raises(AssertionError):
            command(target)


def test_a_paint_clears_without_the_screen_going_into_the_history():
    paint = b"\x18\x1b[!p\x1b[?47l\x1b[H\x1b[2J1\r\n2\x1b[0m\r\n\n\n\x1b[H\x1b[2Jnow"
    fits = b"\x1b\\\x1b[!p\x1b[?47l\x1b[H\x1b[J1\r\n2\x1b[0m\r\n\n\n\x1b[H\x1b[Jnow"
    assert PaintFilter()(paint) == fits
    # In pieces, cut between control sequences alone, as WindowOpsFilter passes them on.
    pieces, at = PaintFilter(), paint.index(b"\x1b[2J")
    end = paint.rindex(b"\x1b[2J")
    cut = [paint[:at], paint[at : at + 4], paint[at + 4 : end - 4], paint[end - 4 : end]]
    assert b"".join(map(pieces, [*cut, b"", paint[end:]])) == fits
    # A program's own.
    clear = b"$ clear\r\n\x1b[H\x1b[2J$ \x1b[2J"
    assert PaintFilter()(clear) == clear
