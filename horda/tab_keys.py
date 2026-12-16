"""Which keys, with Alt, go to the tab before or after, and with Shift too move it there."""

from pathlib import Path

from horda import state


class TabKeys:
    """The page keys, Page Up and Page Down, until the user picks the arrows, Left and Right, in
    the preferences; kept in the state file.

    The arrows show the tab before or after; moving it with them, which takes code-server's
    shrinking and expanding of the selection, is a choice of its own. A pair that is not picked
    goes to the page in the tab. It counts from the next key on. See D_keys. Raises StateError if
    the file is unusable.
    """

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        self.arrows = state.arrows_change_tabs(state_path)
        """Whether Alt with the arrows shows the tab before or after, in place of the page keys."""
        self.arrows_move = state.arrows_move_tabs(state_path)
        """Whether Shift+Alt with the arrows moves the tab too, in place of the page keys; only
        while `arrows` is on."""

    def set_arrows(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if on == self.arrows:
            return
        self.arrows = on
        state.save_arrows_change_tabs(self._path, on)

    def set_arrows_move(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if on == self.arrows_move:
            return
        self.arrows_move = on
        state.save_arrows_move_tabs(self._path, on)
