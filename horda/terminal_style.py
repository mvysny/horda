"""How the terminals look: their colours and their font."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from gi.repository import Gio

from horda import state, themes
from horda.themes import Theme

FALLBACK_FONT = "Monospace 10"
"""VTE's own, where GNOME's settings aren't there to give one, see R_vte."""


class TerminalStyle:
    """The terminals' theme and font, as the state file keeps them.

    Until the user picks a theme, it is the default one, and so is a theme that an update took
    away; until the user picks a font, it is the one GNOME's settings give terminals. `on_change`
    is called when either changes. Raises StateError if the file is unusable.
    """

    def __init__(self, state_path: Path, on_change: Callable[[], None]) -> None:
        self._path = state_path
        self._on_change = on_change
        saved = state.read(state_path)
        self.theme = themes.read(saved.theme if saved.theme in themes.ids() else themes.DEFAULT)
        """The terminals' theme now."""
        self.font = saved.font or desktop_font()
        """The terminals' font now, as Pango describes it, such as `DejaVu Sans Mono 11`."""

    def set_theme(self, theme: Theme) -> None:
        """If the theme can't be kept, raises StateError or OSError, and it lasts until Horda
        ends."""
        if theme == self.theme:
            return
        self.theme = theme
        self._on_change()
        state.update(self._path, lambda saved: replace(saved, theme=theme.id))

    def set_font(self, font: str) -> None:
        """As `set_theme`."""
        if font == self.font:
            return
        self.font = font
        self._on_change()
        state.update(self._path, lambda saved: replace(saved, font=font))


def desktop_font() -> str:
    """The font that GNOME's settings give terminals, if they are there."""
    source = Gio.SettingsSchemaSource.get_default()
    schema = None if source is None else source.lookup("org.gnome.desktop.interface", True)
    if schema is None:
        return FALLBACK_FONT
    font: str = Gio.Settings.new_full(schema, None, None).get_string("monospace-font-name")
    return font or FALLBACK_FONT
