import logging
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Generator, Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from horda import releases, sandbox, state
from horda.hosts import at
from horda.state import StateError
from tests.support.code_server import CodeServer
from tests.support.desktop import Desktop, wait_until
from tests.support.hosts import Hosts, make
from tests.support.notifications import NotificationServer
from tests.support.orca import Orca
from tests.support.sshd import RealSsh

# The user may have a tmux of their own running, which no test may touch: where it is, before the
# tests give tmux a folder of theirs. A test's tmux has its own, see tests.support.hosts.own_tmux,
# and one started without lands in the run's. See design/testing.md.
_USERS_TMUX = {
    Path(folder) / f"tmux-{os.getuid()}" / "default"
    for folder in (os.environ.get("TMUX_TMPDIR") or "/tmp", "/tmp")
}
_RUNS_TMUX = tempfile.mkdtemp(prefix="horda-tmux-")
os.environ["TMUX_TMPDIR"] = _RUNS_TMUX
os.environ.pop("TMUX", None)

# Qt opens a link with the first program it finds, and keeps that one: the tools' folder of
# whichever test came first, gone by the next. So the browser's stand-in, whatever the PATH.
os.environ["DEFAULT_BROWSER"] = str(Path(__file__).parents[1] / "support/bin/browser")

# The tests run where pages have no whole sandbox, in podman or CI as root or in the Flatpak:
# only the tests of the check look. See design/testing.md.
os.environ[sandbox.SKIP] = "1"

# No test asks GitHub: nothing listens there. Those of the releases have a GitHub of their own.
releases.LATEST = "http://127.0.0.1:9/"

# Before the QApplication, which connects to the display as it is made.
_desktop = Desktop()

from PySide6.QtWidgets import QApplication  # noqa: E402

from horda.ui.projects_tab import SIDE_BY_SIDE  # noqa: E402
from horda.ui.tab_tree import TREE_WIDTH  # noqa: E402
from horda.ui.window import Window  # noqa: E402
from tests.support.window import close, has_keys, seen  # noqa: E402

# Once for all the tests, as Qt allows only one. Without the GPU, which the container has none
# of; Chromium takes the switch only now, see horda.gpu.
_app = QApplication(["horda-tests", "--disable-gpu"])
_app.setDesktopFileName("local.HordaTest")


def pytest_unconfigure() -> None:
    _desktop.stop()
    subprocess.run(["tmux", "kill-server"], capture_output=True)  # the run's, in _RUNS_TMUX
    shutil.rmtree(_RUNS_TMUX, ignore_errors=True)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """A test that fails says what its windows showed then, as a flake in CI is seen only once."""
    report = yield
    if report.when == "call" and report.failed:
        for window in QApplication.topLevelWidgets():
            if isinstance(window, Window) and window.isVisible():
                try:
                    report.sections.append(("The window", seen(window)))
                except Exception as e:  # the test's own failure is what matters
                    report.sections.append(("The window", f"couldn't be read: {e!r}"))
    return report


def _users_tmux() -> dict[Path, int | None]:
    """Each place of the user's own tmux socket, with its inode; None where there is none."""
    return {path: path.stat().st_ino if path.exists() else None for path in _USERS_TMUX}


@pytest.fixture(autouse=True)
def users_tmux_untouched() -> Iterator[None]:
    """Fails the test after which the user's own tmux is gone, new, or another: a test that got
    there would have ended or changed the user's sessions. Should the user have started or ended
    their tmux during the test, it fails too: run it again."""
    before = _users_tmux()
    yield
    assert _users_tmux() == before, "the user's own tmux changed: did a test's tmux get there?"


@pytest.fixture
def desktop() -> Desktop:
    """The keyboard, above all."""
    return _desktop


@pytest.fixture
def hosts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Hosts]:
    made = make(tmp_path, monkeypatch.setenv)
    yield made
    made.stop()


@pytest.fixture
def real_ssh(hosts: Hosts) -> Iterator[RealSsh]:
    real_ssh = RealSsh(hosts)
    yield real_ssh
    real_ssh.stop()


@pytest.fixture
def state_path(tmp_path: Path) -> Path:
    return tmp_path / "state" / "state.json"


@pytest.fixture
def open_window(state_path: Path, hosts: Hosts) -> Iterator[Callable[..., Window]]:
    windows = []

    def open_with(*names: str, wide: bool = False) -> Window:
        """Opens Horda as if these hosts had been added before, or without any given, those that the
        test made. In a window whose
        pages are narrower than SIDE_BY_SIDE, where the hosts are below the projects and a search
        takes their place too, unless `wide`."""
        try:
            made = [at(name) for name in names or hosts.names]
            if made and state.read(state_path).hosts != made:
                state.update(state_path, lambda saved: replace(saved, hosts=made))
        except (StateError, OSError) as e:
            # A test of a state file that Horda can't read or keep.
            logging.getLogger(__name__).info("hosts as the state file says: %s", e)
        window = Window(state_path)
        windows.append(window)
        page = SIDE_BY_SIDE + 20 if wide else SIDE_BY_SIDE - 100
        window.resize(TREE_WIDTH + page, window.height())
        window.show()
        # Not isActiveWindow, which says so up to 120 ms before mutter gives the window the keys.
        wait_until(lambda: has_keys(window))
        return window

    yield open_with
    for window in windows:
        close(window)


@pytest.fixture
def notification_server() -> Iterator[NotificationServer]:
    """GNOME Shell's part: the notifications that Horda shows, and the user's clicks on them."""
    server = NotificationServer()
    yield server
    server.stop()


@pytest.fixture
def orca() -> Iterator[Callable[..., Orca]]:
    servers = []

    def serve(vm: Path, **how: str | bool) -> Orca:
        servers.append(Orca(vm, **how))
        return servers[-1]

    yield serve
    for server in servers:
        server.stop()


@pytest.fixture
def code_server() -> Iterator[Callable[..., CodeServer]]:
    servers = []

    def serve(vm: Path, **settings: str | int | None) -> CodeServer:
        servers.append(CodeServer(vm, **settings))
        return servers[-1]

    yield serve
    for server in servers:
        server.stop()
