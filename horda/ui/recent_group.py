"""The folders opened last."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from pathlib import Path

from horda import recent, state
from horda.colours import Colours
from horda.folders import Folder, Listing
from horda.hosts import VM
from horda.recent import Recent
from horda.state import StateError
from horda.ui.folder_list import FolderGroup
from horda.ui.rows import label


class RecentGroup(FolderGroup):
    """The folders opened last, newest first, also those in a VM that is off: their tab starts it.

    Only those that can be opened, see recent.shown, and nothing at all if there are none. Each has
    its VM's colour, from `colours`. `on_open` gets the folder the user picked, `on_forget` the one
    they want off the list, with its x or Delete. Keeps them in the file at `state_path`; raises
    StateError if that file is unusable.
    """

    def __init__(
        self,
        state_path: Path,
        colours: Colours,
        on_open: Callable[[Folder], None],
        on_forget: Callable[[Folder], None],
    ) -> None:
        super().__init__("Recent", colours, on_open, on_forget)
        self.setVisible(False)
        self._state_path = state_path
        self._recent = state.read(state_path).recent
        self._vms: list[VM] = []
        self._listings: Mapping[VM, Listing] = {}
        self._problem = label(wrap=True, error=True)
        self._problem.setVisible(False)
        self.add(self._problem)

    def set_vms(self, vms: Iterable[VM], listings: Mapping[VM, Listing]) -> None:
        """Every VM that the hosts report, and the folders of those that listed them."""
        self._vms, self._listings = list(vms), listings
        self._show()

    def opened(self, folder: Folder) -> None:
        """Puts the folder first; if that can't be kept, says why."""
        self._keep(recent.opened(self._recent, folder))

    def forget(self, folder: Folder) -> None:
        """Takes the folder off; if that can't be kept, says why. If the focus was in its row, it
        goes to the row now in its place."""
        self._keep(recent.forgotten(self._recent, folder))

    def _keep(self, changed: Recent) -> None:
        self._recent = changed
        problem = ""
        try:
            state.update(self._state_path, lambda saved: replace(saved, recent=changed))
        except (StateError, OSError) as e:
            problem = f"The folders opened last are gone once Horda ends: {e}"
        self._problem.setText(problem)
        self._problem.setVisible(bool(problem))
        self._show()

    def _show(self) -> None:
        # The folder the user went to with the keys stays chosen, also once its VM runs; if it is
        # gone, the one now in its place.
        lost = self.set_folders(recent.shown(self._recent, self._vms, self._listings))
        if lost is not None:
            self.focus_row(lost)
        self.setVisible(bool(self.folders) or not self._problem.isHidden())
