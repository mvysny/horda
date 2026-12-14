"""The desktop entry through which GNOME knows Horda's window, its icon and how to start it."""

import re
from pathlib import Path

from gi.repository import GLib

CHECKOUT = Path(__file__).resolve().parent.parent


def write(app_id: str) -> None:
    """Writes `<app_id>.desktop` among the user's applications, unless it is there as it would be.

    GNOME shows a window's icon only from the entry named after the window's app id: Mutter takes
    none from the window itself, see R_gnome_app_icon. The entry starts this checkout and shows its
    icon, so a checkout elsewhere rewrites it. Raises OSError.
    """
    folder = Path(GLib.get_user_data_dir()) / "applications"
    path = folder / f"{app_id}.desktop"
    text = entry(CHECKOUT)
    if path.is_file() and path.read_text() == text:
        return
    folder.mkdir(parents=True, exist_ok=True)
    # Whole or not at all: GNOME reads the entry as soon as it appears.
    part = folder / f".{path.name}.part"
    part.write_text(text)
    part.replace(path)


def entry(checkout: Path) -> str:
    """The desktop entry that starts the checkout's `bin/horda` and shows its icon."""
    keys = GLib.KeyFile()
    group = "Desktop Entry"
    keys.set_string(group, "Type", "Application")
    keys.set_string(group, "Name", "Horda")
    keys.set_string(group, "Comment", "Your projects as tabs, whichever VM they live in")
    keys.set_string(group, "Exec", _argument(str(checkout / "bin" / "horda")))
    keys.set_string(group, "Icon", str(checkout / "horda" / "ui" / "icon.svg"))
    keys.set_string(group, "Categories", "Development;")
    text: str = keys.to_data()[0]
    return text


def _argument(word: str) -> str:
    """One word of `Exec`, quoted as the desktop entry spec says: the folder may hold a space.

    Not a `%`, which the spec would double: GIO then looks for the program by the doubled name."""
    return '"' + re.sub(r'(["`$\\])', r"\\\1", word) + '"'
