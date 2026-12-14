import os
import shutil
import signal
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from horda.boxes import LOCAL, VM, State
from horda.shell import MARK, NO_TMUX, Session, create, parse_sessions
from horda.ssh import Route, in_sh, in_vm
from tests.desktop import wait_until

SHELLS = ["bash", "fish"]


@pytest.fixture
def tmux() -> Iterator[Path]:
    """A tmux server of the test's own, ended after it; short, as a socket's path can't be long."""
    folder = Path(tempfile.mkdtemp(prefix="horda-tmux-"))
    yield folder
    subprocess.run(["tmux", "kill-server"], env=_tmux_env(folder), capture_output=True)
    shutil.rmtree(folder, ignore_errors=True)


def _tmux_env(folder: Path) -> dict[str, str]:
    return {"PATH": "/usr/bin:/bin", "TMUX_TMPDIR": str(folder)}


def run_in_vm(shell: str, command: str, home: Path, tmux: Path, path: str = "/usr/bin:/bin") -> int:
    """Runs the command as ssh does, by the VM's login shell, `shell`, in the home folder. tmux's
    login shell says where it is and what marks it, into the file `said` beside the home, and
    stays, as does the session."""
    program = shutil.which(shell)
    if program is None:
        pytest.skip(f"no {shell} here")
    login_shell = home.parent / "login-shell"
    said = home.parent / "said"
    login_shell.write_text(f'#!/bin/sh\necho "$(pwd -P) ${MARK}" > {said}\nexec sleep 600\n')
    login_shell.chmod(0o755)
    remote = in_vm(
        VM(LOCAL, "0-web", "web", State.RUNNING), Route("10.0.0.7", "web"), in_sh(command)
    )[-1]
    env = {"HOME": str(home), "PATH": path, "SHELL": str(login_shell), "TMUX_TMPDIR": str(tmux)}
    return subprocess.run([program, "-c", remote], env=env, cwd=home).returncode


def created(shell: str, command: str, home: Path, tmux: Path) -> str:
    """What the shell of the session that `command` made says."""
    said = home.parent / "said"
    said.unlink(missing_ok=True)
    assert run_in_vm(shell, command, home, tmux) == 0
    wait_until(lambda: said.exists() and said.read_text().endswith("\n"))
    return said.read_text().strip()


@pytest.mark.parametrize("shell", SHELLS)
def test_starts_in_a_folder_whatever_its_name(tmp_path, tmux, shell):
    home = tmp_path.resolve() / "home"
    name = 'it\'s $(touch pwned) `touch pwned` \\ "x" ; touch pwned'
    (home / "work" / name).mkdir(parents=True)
    said = created(shell, create(f"work/{name}", None, "1a"), home, tmux)
    assert said == f"{home}/work/{name} 1a"
    assert not list(tmp_path.rglob("pwned"))
    # From the root as well.
    said = created(shell, create(str(home / "work"), None, "2b"), home, tmux)
    assert said == f"{home}/work 2b"


@pytest.mark.parametrize("shell", SHELLS)
def test_follows_the_shell_of_another_terminal_and_not_what_it_started(tmp_path, tmux, shell):
    home = tmp_path.resolve() / "home"
    for folder in ("work/shop/src", "elsewhere"):
        (home / folder).mkdir(parents=True)
    # Another terminal's shell, which went on to `src` after it started a program elsewhere.
    other = subprocess.Popen(
        ["sh", "-c", "(cd ../../elsewhere && exec sleep 60) & cd src && exec sleep 60"],
        cwd=home / "work" / "shop",
        env={"PATH": "/usr/bin:/bin", MARK: "0f"},
        start_new_session=True,
    )
    try:
        wait_until(lambda: os.readlink(f"/proc/{other.pid}/cwd").endswith("/src"))
        said = created(shell, create("work/shop", "0f", "3c"), home, tmux)
        assert said == f"{home}/work/shop/src 3c"
    finally:
        os.killpg(other.pid, signal.SIGKILL)
        other.wait()
    # Once it has ended, in the folder where that terminal started.
    said = created(shell, create("work/shop", "0f", "4c"), home, tmux)
    assert said == f"{home}/work/shop 4c"


def test_a_folder_that_is_gone_leaves_the_shell_at_home(tmp_path, tmux):
    home = tmp_path.resolve() / "home"
    home.mkdir()
    assert created("bash", create("work/gone", None, "4d"), home, tmux) == f"{home} 4d"


def test_the_mark_is_the_sessions_alone(tmp_path, tmux):
    """The first session starts tmux's server, whose environment every later session gets."""
    home = tmp_path.resolve() / "home"
    home.mkdir()
    assert created("bash", create("", None, "5e"), home, tmux) == f"{home} 5e"
    said = home.parent / "said"
    said.unlink()
    by_hand = subprocess.run(["tmux", "new-session", "-d"], env=_tmux_env(tmux), cwd=home)
    assert by_hand.returncode == 0
    wait_until(lambda: said.exists() and said.read_text().endswith("\n"))
    assert said.read_text().strip() == str(home)


def test_says_when_the_vm_has_no_tmux(tmp_path, tmux):
    home = tmp_path.resolve() / "home"
    home.mkdir()
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "sh").symlink_to(shutil.which("sh"))
    status = run_in_vm("bash", create("", None, "6f"), home, tmux, path=str(tools))
    assert status == NO_TMUX


def test_reads_the_sessions_the_oldest_first():
    listed = "\n".join(
        [
            "/home/me/",
            "$12 1700000100 horda-0a1b:/home/me/work/shop",
            "$3 1700000000 my notes:/srv/notes",
            "$4 1700000000 home:/home/me",
            # The rest of a folder with a line break in its name, and what isn't tmux's.
            "and more:/x",
            "3 1700000000 no id:/x",
            "$5 never time:/x",
            "$6 1700000000 no colon",
            "",
        ]
    )
    assert parse_sessions(listed) == [
        Session("$3", 1700000000, "my notes", "/srv/notes"),
        Session("$4", 1700000000, "home", ""),
        Session("$12", 1700000100, "horda-0a1b", "work/shop"),
    ]
    assert [session.mark for session in parse_sessions(listed)] == [None, None, "0a1b"]
    # No tmux, or no server.
    assert parse_sessions("") == []
