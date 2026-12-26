"""The terminals' colours: the themes of alacritty-theme, https://github.com/alacritty/alacritty-theme,
whose files are in `alacritty-themes/` as they were at its commit 52d0530, under the Apache License
beside them.

Copied rather than cloned when Horda runs, so the client machine needs no git and no network for
them, and an update brings new ones to be read like any other change. To update them, copy the
folder `themes` of a fresh clone over them.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).parent / "alacritty-themes"

DEFAULT = "catppuccin_latte"
"""The theme of a terminal until the user picks another one."""

_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
_CELL = ("CellForeground", "CellBackground")
"""What Alacritty puts where a colour is the cell's own, as for a cursor that swaps them."""
_NAMES = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")


@dataclass(frozen=True)
class Theme:
    """A terminal's colours, each `#rrggbb`. None where the theme leaves it to the terminal, which
    swaps the cell's own colours for the cursor and the selection."""

    id: str
    """The file's name without `.toml`, as the state file keeps it."""
    foreground: str
    background: str
    palette: tuple[str, ...]
    """The 16 colours that programs pick by number: black, red, green, yellow, blue, magenta, cyan
    and white, then the bright ones. The terminal works out the 240 after them."""
    cursor: str | None
    cursor_text: str | None
    selection: str | None
    selection_text: str | None

    @property
    def name(self) -> str:
        """As the user reads it: `catppuccin_latte` is `Catppuccin Latte`."""
        return " ".join(word[:1].upper() + word[1:] for word in re.split(r"[_-]", self.id))


def ids() -> list[str]:
    """Every theme there is, in the order of the names, case ignored."""
    return sorted((path.stem for path in FOLDER.glob("*.toml")), key=str.casefold)


def read(theme_id: str) -> Theme:
    """The theme of that id, one of `ids`. Raises OSError if it can't be read, ValueError if it
    has no colours a terminal can use.

    A colour the theme leaves out is its twin's, the normal one's or the bright one's: Doom One has
    no bright colours, City Lights no normal yellow. Its other colours, for Alacritty's search and
    hints, mean nothing to a terminal here.
    """
    path = FOLDER / f"{theme_id}.toml"
    try:
        colours = tomllib.loads(path.read_text(encoding="utf-8"))["colors"]
        primary, cursor = colours["primary"], colours.get("cursor", {})
        selection = colours.get("selection", {})
        normal, bright = colours.get("normal", {}), colours.get("bright", {})
        palette = [_colour(normal.get(n) or bright[n]) for n in _NAMES]
        palette += [_colour(bright.get(n) or normal[n]) for n in _NAMES]
        return Theme(
            id=theme_id,
            foreground=_colour(primary["foreground"]),
            background=_colour(primary["background"]),
            palette=tuple(palette),
            cursor=_optional(cursor.get("cursor")),
            cursor_text=_optional(cursor.get("text")),
            selection=_optional(selection.get("background")),
            selection_text=_optional(selection.get("text")),
        )
    except (tomllib.TOMLDecodeError, KeyError, TypeError, AttributeError, ValueError) as e:
        raise ValueError(f"{path} is no theme: {e!r}") from e


def _colour(value: object) -> str:
    if not isinstance(value, str) or not _COLOUR.fullmatch(value):
        raise ValueError(f"{value!r} is not #rrggbb")
    return value.lower()


def _optional(value: object) -> str | None:
    return None if value is None or value in _CELL else _colour(value)
