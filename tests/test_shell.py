import os
import shutil
import signal
import subprocess
from pathlib import Path

import pytest

from horda.boxes import LOCAL, VM, State
from horda.shell import MARK, start
from horda.ssh import login
from tests.desktop import wait_until

SHELLS = ["bash", "fish"]


def logged_in(shell: str, command: str, home: Path) -> str:
    """What the login shell says, as `ssh -t` runs it: by the VM's login shell, `shell`, in the
    home folder. The login shell at the end says where it is and what marks it."""
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell} here")
    login_shell = home.parent / "login-shell"
    login_shell.write_text(f'#!/bin/sh\necho "$(pwd -P) ${MARK}"\n')
    login_shell.chmod(0o755)
    remote = login(VM(LOCAL, "0-web", "web", State.RUNNING), "10.0.0.7", command)[-1]
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "SHELL": str(login_shell)}
    answer = subprocess.run([shell, "-c", remote], env=env, cwd=home, capture_output=True)
    assert answer.returncode == 0, answer.stderr
    return answer.stdout.decode().strip()


@pytest.mark.parametrize("shell", SHELLS)
def test_starts_in_a_folder_whatever_its_name(tmp_path, shell):
    home = tmp_path.resolve() / "home"
    name = 'it\'s $(touch pwned) `touch pwned` \\ "x" ; touch pwned'
    (home / "work" / name).mkdir(parents=True)
    said = logged_in(shell, start(f"work/{name}", None, "1a"), home)
    assert said == f"{home}/work/{name} 1a"
    assert not list(tmp_path.rglob("pwned"))
    # From the root as well.
    assert logged_in(shell, start(str(home / "work"), None, "2b"), home).startswith(f"{home}/work ")


@pytest.mark.parametrize("shell", SHELLS)
def test_follows_the_shell_of_another_terminal_and_not_what_it_started(tmp_path, shell):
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
        said = logged_in(shell, start("work/shop", "0f", "3c"), home)
        assert said == f"{home}/work/shop/src 3c"
    finally:
        os.killpg(other.pid, signal.SIGKILL)
        other.wait()
    # Once it has ended, in the folder where that terminal started.
    said = logged_in(shell, start("work/shop", "0f", "3c"), home)
    assert said == f"{home}/work/shop 3c"


def test_a_folder_that_is_gone_leaves_the_shell_at_home(tmp_path):
    home = tmp_path.resolve() / "home"
    home.mkdir()
    assert logged_in("bash", start("work/gone", None, "4d"), home) == f"{home} 4d"
