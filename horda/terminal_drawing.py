"""Whether qtermwidget draws the terminals, in C++, or Horda's own, pyte's screen painted in
Python; see D_qtermwidget."""

from dataclasses import replace
from pathlib import Path

from horda import state


class TerminalDrawing:
    """qtermwidget until the user turns it off in the preferences, and kept in the state file:
    it takes an eighth of the processor that Horda's own does, which lazygit's diff needs while it
    scrolls (R_qtermwidget).
    Horda's own is there for when qtermwidget isn't, or draws something wrong. A change counts from
    the next terminal on. Raises StateError if the file is unusable.
    """

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        self.qtermwidget = state.read(state_path).terminals_use_qtermwidget
        """Whether the next terminal is drawn by qtermwidget, as the user said last."""

    def use_qtermwidget(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError; the terminals of this run still
        heed it."""
        if on == self.qtermwidget:
            return
        self.qtermwidget = on
        state.update(self._path, lambda saved: replace(saved, terminals_use_qtermwidget=on))
