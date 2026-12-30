"""The Flatpak as it is installed for this user, in its own sandbox and with its own libraries: real
keys go into its window, and what arrives outside is looked at. The rest of Horda is for
`tests/python`, which look into its window. These can't, and need neither Qt nor PySide here, so
they are beside `tests/python`, whose conftest.py loads both.

`python3 -m pytest tests/smoke` runs them. See "The Flatpak" in design/testing.md."""

import json
import os
import re
import signal
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.support.code_server import CodeServer
from tests.support.desktop import Desktop
from tests.support.hosts import make
from tests.support.sshd import RealSsh, below

ID = "io.github.mvysny.Horda"

_PATH = os.environ["PATH"]
_USERS = dict(os.environ)
"""The environment before the first Desktop, which changes it for good: Flatpak finds the user's
installation by XDG_DATA_HOME."""
_PORTAL = next(
    path
    for path in map(Path, ("/usr/libexec/flatpak-portal", "/usr/lib/flatpak/flatpak-portal"))
    if path.exists()
)
"""What makes a page's sandbox. D-Bus starts it on a desktop; the tests' own can start nothing."""


def wait(what: str, condition: Callable[[], object], seconds: float = 30) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, f"waited in vain for {what}"
        time.sleep(0.05)


class Installed:
    """The Flatpak, running in a home folder of its own, with a host `tower` that has the VM `web`:
    nothing of the user's own Horda is read or changed, and it may run meanwhile."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        # Desktop points XDG_DATA_HOME, below which Flatpak looks, to a folder of the tests'.
        data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
        monkeypatch.setenv(
            "FLATPAK_USER_DIR", os.environ.get("FLATPAK_USER_DIR", f"{data}/flatpak")
        )
        self.home = tmp_path / "me"
        self.downloads = self.home / "Downloads"
        self.downloads.mkdir(parents=True)
        (self.home / ".config").mkdir()
        (self.home / ".config/user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/Downloads"\n')
        self.desktop = Desktop()
        self._log = (tmp_path / "horda.log").open("w+b")
        environment = {**os.environ, "HOME": str(self.home), "PATH": _PATH}
        for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
            environment.pop(name, None)
        self._environment = environment
        self._portal = subprocess.Popen(
            [_PORTAL], env=environment, stdout=self._log, stderr=self._log
        )

        self._hosts = make(tmp_path, monkeypatch.setenv)
        self.vm = self._hosts.vm("tower", "web", "work/shop")
        self.shop = self.vm / "home/work/shop"
        self.ssh = RealSsh(self._hosts, horda=True)
        self.ssh.vm(self.vm)
        self.code_server = CodeServer(self.vm)
        kept = self.home / ".var/app" / ID / ".local/state/horda"
        host = self.ssh.client(kept, "tower")
        # It asks GitHub for no release: a test needs nothing of the internet.
        (kept / "state.json").write_text(json.dumps({"hosts": [host], "look_for_releases": False}))
        self._horda = subprocess.Popen(
            ["flatpak", "run", ID], env=environment, stdout=self._log, stderr=self._log
        )

    def said(self) -> str:
        """What Horda, and Flatpak's portal, wrote to the terminal."""
        self._log.flush()
        return Path(self._log.name).read_text(errors="replace")

    def open_shop(self) -> None:
        """Opens the project `shop` with the search on Projects, which nobody outside can see: so
        again until its page came."""
        wait("a login to the VM", lambda: self.ssh.logins("web.tower"))
        for _ in range(5):
            time.sleep(3)
            if self.code_server.sockets.listed:
                break
            self.desktop.press("Ctrl+a")
            self.desktop.type("shop")
            self.desktop.press("Enter")
        wait("the page of code-server", lambda: self.code_server.sockets.listed)

    def do(self, key: str) -> None:
        """An action of Alt+T's menu, by its key."""
        # Held while the menu opens, as `Desktop.press` says.
        with self.desktop.holding("Alt"), self.desktop.holding("t"):
            time.sleep(1)
        self.desktop.press(key)

    def process(self, part: str) -> Path:
        """The folder in /proc of the first process of the Flatpak with this in its command line."""
        for pid in below(self._horda.pid):
            folder = Path("/proc", str(pid))
            if part in (folder / "cmdline").read_bytes().decode(errors="replace"):
                return folder
        raise AssertionError(f"no process has {part}")

    def stop(self) -> None:
        subprocess.run(["flatpak", "kill", ID], env=self._environment, capture_output=True)
        self._horda.wait(10)
        self.code_server.stop()
        self.ssh.stop()
        self._hosts.stop()
        self._portal.send_signal(signal.SIGTERM)
        self._portal.wait()
        self.desktop.stop()


def filters(process: Path) -> int:
    """How many seccomp filters it is behind."""
    status = dict(line.split(":", 1) for line in (process / "status").read_text().splitlines())
    return int(status["Seccomp_filters"])


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Installed]:
    running = Installed(tmp_path, monkeypatch)
    yield running
    print(running.said())  # pytest shows it if the test failed
    running.stop()


def test_a_project_a_terminal_and_files(installed: Installed) -> None:
    """All in one start of Horda, as each takes seconds."""
    installed.open_shop()
    assert installed.code_server.logins == 1

    # The page has the sandbox that Flatpak's portal makes: files, processes and a network of
    # its own, and Chromium's filters on top of Flatpak's.
    horda, its_page = installed.process("bin/horda"), installed.process("--type=renderer")
    for kind in ("mnt", "pid", "net"):
        assert os.readlink(its_page / "ns" / kind) != os.readlink(horda / "ns" / kind), kind
    assert filters(its_page) > filters(horda)

    installed.do("t")
    time.sleep(3)
    installed.desktop.type("echo $PWD > typed")
    installed.desktop.press("Enter")
    typed = installed.shop / "typed"
    wait("the terminal to take a command", lambda: typed.exists() and typed.read_text())
    assert typed.read_text() == f"{installed.shop}\n"

    installed.do("f")
    time.sleep(3)
    # The VM's pane has the keys, in the folder of the tab before.
    installed.desktop.press("Ctrl+a")
    installed.desktop.press("F5")
    time.sleep(1)
    installed.desktop.press("Enter")
    copied = installed.downloads / "typed"
    wait("the file to come to ~/Downloads", lambda: copied.exists() and copied.read_text())
    assert copied.read_text() == typed.read_text()


def test_it_holds_the_version_that_about_shows() -> None:
    """What build.sh wrote: which Horda it is, with its commit and that commit's day."""
    said = subprocess.run(
        ["flatpak", "run", "--command=cat", ID, "/app/share/horda/version"],
        env=_USERS,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert re.fullmatch(r"\S+ \([0-9a-f]{7,}(-dirty)?, \d{4}-\d\d-\d\d\)\n", said), said
