"""Whether Horda runs in a Flatpak, a trial for now: see design/ideas/flatpak.md."""

import os
from pathlib import Path

ID: str | None = os.environ.get("FLATPAK_ID") if Path("/.flatpak-info").is_file() else None
"""The app id that the package gives Horda, and so its window and its desktop entry; None outside a
Flatpak. By the file, which Flatpak alone puts there, as any shell can set the variable."""
