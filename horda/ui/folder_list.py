"""The folders that match what was typed."""

from collections.abc import Callable, Mapping

from gi.repository import Adw, Gtk

from horda.boxes import VM, State
from horda.folders import Folder, Haystack


class FolderRow(Adw.ActionRow):
    """One folder: its name, its VM and where it is, and whether the VM is off."""

    def __init__(self, folder: Folder) -> None:
        # Without use_markup=False, a folder called "<b>" in a VM would be read as markup.
        super().__init__(use_markup=False, activatable=True)
        self.folder = folder
        self.set_title(folder.name)
        about = f"{folder.vm.label} · ~/{folder.path}"
        if folder.vm.state is not State.RUNNING:
            about += f" · {folder.vm.state.value}"
        self.set_subtitle(about)


class FolderList(Gtk.ListBox):
    """Takes the folders of the VMs and what was typed, and shows the matches, best first.

    `on_open` gets the folder the user picked.
    """

    def __init__(self, on_open: Callable[[Folder], None]) -> None:
        super().__init__(css_classes=["boxed-list"], valign=Gtk.Align.START)
        self._haystack = Haystack({})
        self._looking = False
        self._typed = ""
        self._search = 0
        self._up_to_date = False
        self._open_best = False
        self._on_open = on_open
        self.connect("row-activated", lambda _, row: on_open(row.folder))
        self._empty = Gtk.Label(margin_top=24, margin_bottom=24, wrap=True)

    def set_listings(self, listings: Mapping[VM, bytes], looking: bool) -> None:
        """Each VM's folders, as folders.LIST_COMMAND printed them; `looking` if more may come."""
        self._haystack = Haystack(listings)
        self._looking = looking
        self._find()

    def set_typed(self, typed: str) -> None:
        if typed != self._typed:
            self._typed = typed
            self._open_best = False
            self._find()

    def open_best(self) -> None:
        """Opens the first match; if what was typed is still being searched for, or folders are
        still to come, then as soon as all are there. Never a match of what was typed before."""
        self._open_best = True
        if self._up_to_date and not self._looking:
            self._open_first()

    def _open_first(self) -> None:
        self._open_best = False
        first = self.get_row_at_index(0)
        if first is not None:
            self._on_open(first.folder)

    def _find(self) -> None:
        self._search += 1
        self._up_to_date = False
        if not self._typed:
            return
        search = self._search

        def found(folders: list[Folder], error: str | None) -> None:
            # A slower answer to what was typed before must not replace the present one.
            if search != self._search:
                return
            # The match the user went to with the keys stays chosen; if it is gone, the best one.
            focused = self.get_focus_child()
            chosen = isinstance(focused, FolderRow) and focused.is_focus()
            self.remove_all()
            self.set_placeholder(self._empty)  # remove_all() removes that too
            for folder in folders:
                self.append(FolderRow(folder))
            if chosen and folders:
                nth = folders.index(focused.folder) if focused.folder in folders else 0
                self.get_row_at_index(nth).grab_focus()
            nothing = (
                "Still looking for folders…" if self._looking else "No such folder in a running VM"
            )
            self._empty.set_label(error or nothing)
            self._up_to_date = True
            if self._open_best and not self._looking:
                self._open_first()

        self._haystack.search(self._typed, found)
