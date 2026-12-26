"""Whether Horda runs in a Flatpak, and what of the client machine's files it sees there: see
design/ideas/flatpak.md."""

import os
from configparser import ConfigParser
from pathlib import Path

from PySide6.QtCore import QStandardPaths

INFO = Path("/.flatpak-info")
"""What Flatpak tells the app about its sandbox, as the user's overrides left it."""

ID: str | None = os.environ.get("FLATPAK_ID") if INFO.is_file() else None
"""The app id that the package gives Horda, and so its window and its desktop entry; None outside a
Flatpak. By the file, which Flatpak alone puts there, as any shell can set the variable."""


def shared() -> list[str]:
    """The folders of the client machine that the Flatpak may reach, as the user would name them,
    such as `~/Downloads`; what Flatpak calls `host` or `home` as it is. Without settings,
    such as KDE's `xdg-config/kdeglobals`, which a user may share with all apps."""
    info = ConfigParser(interpolation=None)
    info.read(INFO)
    said = info.get("Context", "filesystems", fallback="").split(";")
    names = [each.rsplit(":", 1)[0] for each in said if each and not each.startswith("!")]
    names = [name for name in names if not name.startswith("xdg-config/")]
    # In the user's language, as the desktop named the folder.
    downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    downloads = downloads.replace(str(Path.home()), "~", 1)
    return [name.replace("xdg-download", downloads, 1) for name in names]


def hides(folder: bytes) -> str:
    """Why this folder of the computer looks emptier than it is, as the home folder does, or one
    that holds it: there Flatpak shows only what is shared. Empty where it hides nothing."""
    home = os.fsencode(Path.home())
    if ID is None or not (home + b"/").startswith(folder.rstrip(b"/") + b"/"):
        return ""
    folders = shared()
    if any(each in ("host", "home") for each in folders):
        return ""
    return f"A Flatpak sees only {', '.join(folders) or 'its own folder'} here"
