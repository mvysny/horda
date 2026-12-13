import os
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.desktop import Desktop

# Before any test module is imported: GTK connects to the display as soon as it is.
_desktop = Desktop()


def pytest_unconfigure() -> None:
    _desktop.stop()


@pytest.fixture
def desktop() -> Desktop:
    """The keyboard, above all."""
    return _desktop


@pytest.fixture
def vm_with(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Makes a VM that ssh can reach: `vm_with("web", "work/shop")` has one project."""
    monkeypatch.setenv("FAKE_VMS", str(tmp_path / "vms"))
    monkeypatch.setenv("PATH", f"{Path(__file__).parent / 'bin'}:{os.environ['PATH']}")

    def make(name: str, *projects: str) -> None:
        (tmp_path / "vms" / name / "work").mkdir(parents=True)
        for project in projects:
            (tmp_path / "vms" / name / project / ".git").mkdir(parents=True)

    return make
