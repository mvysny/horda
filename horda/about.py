"""Which Horda runs, for the About dialog."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import qVersion
from PySide6.QtWebEngineCore import (
    qWebEngineChromiumSecurityPatchVersion,
    qWebEngineChromiumVersion,
)

from horda import flatpak, process

HOMEPAGE = "https://horda-ai.de/"
SOURCE = "https://github.com/mvysny/horda"

ROOT = Path(__file__).resolve().parent.parent
"""The checkout, or the Flatpak's copy of what Horda needs of it."""

BUILT = ROOT / "version"
"""What `flatpak/version.sh` printed as the Flatpak was built; a checkout has no such file."""


class Version:
    """The version, the commit and its day, as `flatpak/version.sh` prints them. Looked up at once,
    as Horda starts: a checkout may move on under a Horda that runs, which is still the old one."""

    def __init__(self) -> None:
        self._text: str | None = None
        self._waiting: list[Callable[[str], None]] = []
        self.installed: str | None = None
        """The version alone, such as `0.3`, if this is the Flatpak; None in a checkout."""
        if BUILT.is_file():
            self._text = BUILT.read_text().strip()
            self.installed = self._text.partition(" ")[0]
        else:
            process.ask([str(ROOT / "flatpak" / "version.sh")], self._answered)

    def tell(self, on_text: Callable[[str], None]) -> None:
        """Calls `on_text` with it, or with why it isn't known: now, or once git answered."""
        if self._text is None:
            self._waiting.append(on_text)
        else:
            on_text(self._text)

    def _answered(self, answer: process.Answer) -> None:
        if answer.error is None:
            self._text = answer.output.decode(errors="replace").strip()
        else:
            self._text = f"unknown: {answer.error}"
        for on_text in self._waiting:
            on_text(self._text)
        self._waiting.clear()


def origin() -> str:
    """Where this Horda comes from."""
    return "Installed as a Flatpak" if flatpak.ID is not None else f"Runs from {ROOT}"


def engine() -> str:
    """The Qt and the Chromium that it runs on: Qt takes later fixes into an older Chromium."""
    # Both are str, whatever PySide's stubs say.
    chromium, fixes = (
        str(qWebEngineChromiumVersion()),
        str(qWebEngineChromiumSecurityPatchVersion()),
    )
    return f"Qt {qVersion()}, Chromium {chromium} with the security fixes up to {fixes}"
