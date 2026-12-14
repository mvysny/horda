import shutil
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import pytest

from tests.desktop import Desktop

# Before any test module is imported: GTK connects to the display as soon as it is.
_desktop = Desktop()

_BIN = Path(__file__).parent / "bin"

# What the commands need. Nothing else is on the PATH: no real ssh, and no real virsh either.
_TOOLS = "sh bash env cat dirname echo fzf find grep head python3 readlink sed sleep".split()  # noqa: SIM905


def pytest_unconfigure() -> None:
    _desktop.stop()


@pytest.fixture
def desktop() -> Desktop:
    """The keyboard, above all."""
    return _desktop


@dataclass
class Boxes:
    """Boxes and VMs made of folders. The box `local` is this computer, once it has virsh."""

    root: Path
    bin: Path
    _vms: int = 0

    def box(self, host: str) -> Path:
        folder = self.root / host
        if host == "local" and not folder.exists():
            (self.bin / "virsh").symlink_to(_BIN / "on_box" / "virsh")
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def vm(self, host: str, name: str, *folders: str, state: str = "running") -> Path:
        """`vm("tower", "web", "work/shop")` is a running VM with one project."""
        self._vms += 1
        vm = self.box(host) / name
        (vm / "home").mkdir(parents=True)
        for folder in folders:
            (vm / "home" / folder).mkdir(parents=True)
        (vm / "uuid").write_text(f"{UUID(int=self._vms)}\n")
        (vm / "state").write_text(f"{state}\n")
        (vm / "address").write_text(f"192.168.122.{self._vms}")
        return vm


@pytest.fixture
def boxes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Boxes:
    tools = tmp_path / "bin"
    tools.mkdir()
    for tool in _TOOLS:
        real = shutil.which(tool)
        assert real is not None, f"the tests need {tool}"
        (tools / tool).symlink_to(real)
    for stand_in in ("ssh", "gio"):
        (tools / stand_in).symlink_to(_BIN / stand_in)
    monkeypatch.setenv("PATH", str(tools))
    monkeypatch.setenv("PATH_ON_BOX", f"{_BIN / 'on_box'}:{tools}")
    monkeypatch.setenv("FAKE_BOXES", str(tmp_path / "boxes"))
    return Boxes(tmp_path / "boxes", tools)
