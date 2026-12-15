"""The folders opened last."""

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from gi.repository import Adw, Gtk

from horda import recent, state
from horda.boxes import VM
from horda.colours import Colours
from horda.folders import Folder, Listing
from horda.recent import Recent
from horda.state import StateError
from horda.ui.folder_list import FolderRow


class RecentGroup(Adw.PreferencesGroup):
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
        super().__init__(title="Recent", visible=False)
        self._state_path = state_path
        self._colours = colours
        self._recent = state.recent(state_path)
        self._on_open = on_open
        self._on_forget = on_forget
        self._vms: list[VM] = []
        self._listings: Mapping[VM, Listing] = {}
        self._rows: list[FolderRow] = []
        # A label of our own: the group's description would read the error as markup.
        self._problem = Gtk.Label(wrap=True, xalign=0, visible=False, css_classes=["error"])
        self.add(self._problem)

    @property
    def shown(self) -> list[Folder]:
        """Those it shows, newest first."""
        return [row.folder for row in self._rows]

    def set_vms(self, vms: Iterable[VM], listings: Mapping[VM, Listing]) -> None:
        """Every VM that the boxes report, and the folders of those that listed them."""
        self._vms, self._listings = list(vms), listings
        self._show()

    def paint(self, vm: VM) -> None:
        """Gives the VM's folders its colour, which the user changed."""
        for row in self._rows:
            if row.folder.vm.id == vm.id:
                row.paint(self._colours.of(vm))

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
            state.save_recent(self._state_path, self._recent)
        except (StateError, OSError) as e:
            problem = f"The folders opened last are gone once Horda ends: {e}"
        self._problem.set_label(problem)
        self._problem.set_visible(bool(problem))
        self._show()

    def _show(self) -> None:
        shown = recent.shown(self._recent, self._vms, self._listings)
        if shown != self.shown:
            # The folder the user went to with the keys stays chosen, also once its VM runs; if it
            # is gone, the one now in its place. Not in a tab in the background: the row would keep
            # the focus when that tab is shown again.
            place = self._focused()
            chosen = self._rows[place].folder.key if place is not None else None
            for row in self._rows:
                self.remove(row)
            self._rows = [
                FolderRow(folder, self._colours.of(folder.vm), self._on_forget) for folder in shown
            ]
            for row in self._rows:
                row.connect("activated", lambda row: self._on_open(row.folder))
                self.add(row)
            if place is not None and self._rows:
                keys = [row.folder.key for row in self._rows]
                place = keys.index(chosen) if chosen in keys else min(place, len(keys) - 1)
                self._rows[place].grab_focus()
        self.set_visible(bool(self._rows) or self._problem.get_visible())

    def _focused(self) -> int | None:
        """Where the row is that has the focus, or its x; None if none does, or it isn't shown."""
        root = self.get_root()
        focus = root.get_focus() if root is not None else None
        for place, row in enumerate(self._rows):
            if focus is not None and row.get_mapped() and (focus == row or focus.is_ancestor(row)):
                return place
        return None
