import os
import shutil
import signal
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from horda.boxes import LOCAL, VM, State
from horda.shell import (
    LIST_COMMAND,
    MARK,
    NO_PROGRAM,
    NO_TMUX,
    Program,
    Session,
    create,
    parse_sessions,
    whereabouts,
)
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


def run_in_vm(
    shell: str,
    command: str,
    home: Path,
    tmux: Path,
    path: str = "/usr/bin:/bin",
    same_login: bool = False,
) -> int:
    """Runs the command as ssh does, by the VM's login shell, `shell`, in the home folder. tmux's
    login shell says where it is and what marks it, into the file `said` beside the home, and
    stays, as does the session; with `same_login`, it is `shell` too."""
    program = shutil.which(shell)
    if program is None:
        pytest.skip(f"no {shell} here")
    login_shell = home.parent / "login-shell"
    said = home.parent / "said"
    login_shell.write_text(f'#!/bin/sh\necho "$(pwd -P) ${MARK}" > {said}\nexec sleep 600\n')
    login_shell.chmod(0o755)
    remote = in_vm(VM(LOCAL, "0-web", "web", State.RUNNING), Route("10.0.0.7"), in_sh(command))[-1]
    login = program if same_login else str(login_shell)
    env = {"HOME": str(home), "PATH": path, "SHELL": login, "TMUX_TMPDIR": str(tmux)}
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


def test_finds_a_folder_whose_name_is_not_utf_8(tmp_path):
    name = b"\xff shop"
    os.mkdir(os.fsencode(tmp_path) + b"/" + name)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    command = ["sh", "-c", whereabouts(os.fsdecode(name), None)]
    places = subprocess.run(command, env=env, capture_output=True).stdout.split(b"\0")
    home = os.fsencode(tmp_path.resolve())
    assert places == [home, home + b"/" + name, b""]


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


@pytest.mark.parametrize("shell", SHELLS)
def test_lazygit_is_where_the_login_shell_finds_it_and_takes_its_place(tmp_path, tmux, shell):
    """As on Ubuntu, whose ~/.profile puts ~/.local/bin on the PATH, or with a fish whose config
    does: the `sh` that runs the command doesn't look there."""
    home = tmp_path.resolve() / "home"
    (home / "work/shop").mkdir(parents=True)
    (home / ".profile").write_text('PATH="$HOME/.local/bin:$PATH"\n')
    (home / ".config/fish").mkdir(parents=True)
    (home / ".config/fish/config.fish").write_text("set -gx PATH $HOME/.local/bin $PATH\n")
    command = create("work/shop", None, "7a", Program.LAZYGIT)
    # Only what the command and the stand-in run: a lazygit of this computer's own isn't the VM's.
    # And gettext, which PackageKit's handler of a command not found calls: without it, the
    # handler calls itself until the memory runs out, see design/testing.md.
    tools = tmp_path / "tools"
    tools.mkdir()
    for tool in ("sh", "base64", "tmux", "sleep"):
        real = shutil.which(tool)
        assert real is not None
        (tools / tool).symlink_to(real)
    gettext = shutil.which("gettext")
    if gettext is not None:
        (tools / "gettext").symlink_to(gettext)
    # A login fish adds /usr/bin and the like to any PATH, where this computer may have a lazygit
    # of its own: then only CI, whose images have none, sees fish find none.
    fish_adds = "/usr/local/bin:/usr/bin:/bin"
    if shell != "fish" or shutil.which("lazygit", path=fish_adds) is None:
        assert run_in_vm(shell, command, home, tmux, path=str(tools), same_login=True) == NO_PROGRAM
    said = home.parent / "said"
    lazygit = home / ".local/bin/lazygit"
    lazygit.parent.mkdir(parents=True)
    lazygit.write_text(f'#!/bin/sh\necho "$(pwd -P) ${MARK} $$" > {said}\nexec sleep 600\n')
    lazygit.chmod(0o755)
    assert run_in_vm(shell, command, home, tmux, path=str(tools), same_login=True) == 0
    wait_until(lambda: said.exists() and said.read_text().endswith("\n"))
    # Started by the login shell, which gave it its place.
    panes = subprocess.run(
        ["tmux", "list-panes", "-a", "-F", "#{pane_pid}"],
        env=_tmux_env(tmux),
        capture_output=True,
        text=True,
    )
    assert said.read_text().split() == [f"{home}/work/shop", "7a", *panes.stdout.split()]


def test_reads_the_sessions_the_oldest_first():
    listed = "\n".join(
        [
            "/home/me/",
            "$12 1700000100 gd29yay9zaG9w horda-0a1b:/home/me/work/shop",
            "$13 1700000200 gd29yay9zaG9w horda-git-2c3d:/home/me/work/shop",
            "$3 1700000000  my notes:/srv/notes",
            "$4 1700000000 g home:/home/me",
            "$7 1700000300 g!notbase64 horda-4e5f:/home/me/work/api",
            "$8 1700000400 gd29yay9zaG9w horda-claude-6a7b:/home/me/work/shop",
            # The rest of a folder with a line break in its name, and what isn't tmux's.
            "and more:/x",
            "3 1700000000  no id:/x",
            "$5 never  time:/x",
            "$6 1700000000  no colon",
            "",
        ]
    )
    assert parse_sessions(listed) == [
        Session("$3", 1700000000, "my notes", "/srv/notes"),
        Session("$4", 1700000000, "home", "", group=""),
        Session("$12", 1700000100, "horda-0a1b", "work/shop", group="work/shop"),
        Session("$13", 1700000200, "horda-git-2c3d", "work/shop", group="work/shop"),
        Session("$7", 1700000300, "horda-4e5f", "work/api"),
        Session("$8", 1700000400, "horda-claude-6a7b", "work/shop", group="work/shop"),
    ]
    sessions = parse_sessions(listed)
    assert [session.mark for session in sessions] == [None, None, "0a1b", "2c3d", "4e5f", "6a7b"]
    lazygit, claude = Program.LAZYGIT, Program.CLAUDE
    assert [session.program for session in sessions] == [None, None, None, lazygit, None, claude]
    # No tmux, or no server.
    assert parse_sessions("") == []


@pytest.mark.parametrize(
    "group", ["work/shop", "", 'work/it\'s a "shop" ; touch pwned', os.fsdecode(b"\xff shop")]
)
def test_a_session_keeps_the_group_it_was_opened_in(tmp_path, tmux, group):
    home = tmp_path.resolve() / "home"
    (home / "elsewhere").mkdir(parents=True)
    created("bash", create("elsewhere", None, "8a", group=group), home, tmux)
    listed = subprocess.run(
        ["sh", "-c", LIST_COMMAND],
        env={**_tmux_env(tmux), "HOME": str(home)},
        capture_output=True,
        text=True,
    )
    [session] = parse_sessions(listed.stdout)
    assert (session.folder, session.group) == ("elsewhere", group)
    assert not list(tmp_path.rglob("pwned"))
