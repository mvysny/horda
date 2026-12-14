from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from horda import state
from horda.boxes import at
from tests.boxes import Boxes, make
from tests.code_server import CodeServer
from tests.desktop import Desktop, wait_until
from tests.sshd import RealSsh

# Before the window is imported, here or in a test: GTK connects to the display as soon as it is.
_desktop = Desktop()

from horda.ui.window import Window  # noqa: E402

from gi.repository import Adw  # noqa: E402  # isort: skip - after horda.ui, which picks the versions

_desktop.set_up_gtk()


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


@pytest.fixture(scope="session")
def app() -> Adw.Application:
    app = Adw.Application(application_id="local.HordaTest")
    app.register()
    return app


@pytest.fixture
def state_path(tmp_path: Path) -> Path:
    return tmp_path / "state" / "state.json"


@pytest.fixture
def open_window(
    app: Adw.Application, state_path: Path, boxes: Boxes
) -> Iterator[Callable[..., Window]]:
    windows = []

    def open_with(*hosts: str) -> Window:
        """Opens Horda as if these boxes had been added before."""
        if hosts:
            state.save(state_path, [at(host) for host in hosts])
        window = Window(app, state_path)
        windows.append(window)
        window.present()
        wait_until(window.is_active)
        return window

    yield open_with
    for window in windows:
        window.destroy()


@pytest.fixture
def code_server() -> Iterator[Callable[..., CodeServer]]:
    servers = []

    def serve(vm: Path, **settings: str | None) -> CodeServer:
        servers.append(CodeServer(vm, **settings))
        return servers[-1]

    yield serve
    for server in servers:
        server.stop()
