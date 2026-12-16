"""Which keys, with Alt, go to the tab before or after, and with Shift too move it there."""

from pathlib import Path

from horda import state


class TabKeys:
    """The page keys, Page Up and Page Down, until the user picks the arrows, Left and Right, in
    the preferences; kept in the state file.

    It counts from the next key on. The keys that are not picked go to the page in the tab. See
    D_keys. Raises StateError if the file is unusable.
    """

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        self.arrows = state.arrows_change_tabs(state_path)

    def set_arrows(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if on == self.arrows:
            return
        self.arrows = on
        state.save_arrows_change_tabs(self._path, on)
