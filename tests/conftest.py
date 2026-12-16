import logging
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from horda import state
from horda.boxes import at
from horda.state import StateError
from tests.boxes import Boxes, make
from tests.code_server import CodeServer
from tests.desktop import Desktop, wait_until
from tests.sshd import RealSsh

# Before the QApplication, which connects to the display as it is made.
_desktop = Desktop()

from PySide6.QtWidgets import QApplication  # noqa: E402

from horda.ui.projects_tab import SIDE_BY_SIDE  # noqa: E402
from horda.ui.window import Window  # noqa: E402
from tests.window import close  # noqa: E402

# Once for all the tests, as Qt allows only one. Without the GPU, which the container has none
# of; Chromium takes the switch only now, see horda.gpu.
_app = QApplication(["horda-tests", "--disable-gpu"])
_app.setDesktopFileName("local.HordaTest")


def pytest_unconfigure() -> None:
    _desktop.stop()


@pytest.fixture
def desktop() -> Desktop:
    """The keyboard, above all."""
    return _desktop


@pytest.fixture
def boxes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Boxes]:
    made = make(tmp_path, monkeypatch.setenv)
    yield made
    made.stop()


@pytest.fixture
def real_ssh(boxes: Boxes) -> Iterator[RealSsh]:
    real_ssh = RealSsh(boxes)
    yield real_ssh
    real_ssh.stop()


@pytest.fixture
def state_path(tmp_path: Path) -> Path:
    return tmp_path / "state" / "state.json"


@pytest.fixture
def open_window(state_path: Path, boxes: Boxes) -> Iterator[Callable[..., Window]]:
    windows = []

    def open_with(*hosts: str, wide: bool = False, qtermwidget: bool = False) -> Window:
        """Opens Horda as if these boxes had been added before. In a window narrower than
        SIDE_BY_SIDE, where the boxes are below the projects and a search takes their place too,
        unless `wide`. Its terminals are Horda's own, TerminalViews, unless `qtermwidget`: the
        tests of their cells and pixels are written for those."""
        if hosts:
            state.save(state_path, [at(host) for host in hosts])
        try:
            if state.terminals_use_qtermwidget(state_path) != qtermwidget:
                state.save_terminals_use_qtermwidget(state_path, qtermwidget)
        except (StateError, OSError) as e:
            # A test of a state file that Horda can't read or keep: it opens no terminal.
            logging.getLogger(__name__).info("terminals as the state file says: %s", e)
        window = Window(state_path)
        windows.append(window)
        if not wide:
            window.resize(SIDE_BY_SIDE - 100, window.height())
        window.show()
        wait_until(window.isActiveWindow)
        return window

    yield open_with
    for window in windows:
        close(window)


@pytest.fixture
def code_server() -> Iterator[Callable[..., CodeServer]]:
    servers = []

    def serve(vm: Path, **settings: str | None) -> CodeServer:
        servers.append(CodeServer(vm, **settings))
        return servers[-1]

    yield serve
    for server in servers:
        server.stop()
