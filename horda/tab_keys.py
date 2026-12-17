"""Which keys, with Alt, go to the tab before or after."""

from dataclasses import replace
from pathlib import Path

from horda import state


class TabKeys:
    """The page keys, Page Up and Page Down, until the user picks the arrows, Left and Right, in
    the preferences; kept in the state file.

    A pair that is not picked goes to the page in the tab. Shift+Alt with the page keys goes to the
    group before or after, whichever pair is picked: Shift+Alt with the arrows stays code-server's
    shrinking and expanding of the selection. It counts from the next key on. See D_keys. Raises
    StateError if the file is unusable.
    """

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        self.arrows = state.read(state_path).arrows_change_tabs
        """Whether Alt with the arrows shows the tab before or after, in place of the page keys."""

    def set_arrows(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if on == self.arrows:
            return
        self.arrows = on
        state.update(self._path, lambda saved: replace(saved, arrows_change_tabs=on))
