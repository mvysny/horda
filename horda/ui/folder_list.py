"""The folders that match what was typed."""

from collections.abc import Callable, Mapping

from gi.repository import Adw, Gdk, Gtk

from horda import folders
from horda.boxes import VM, State
from horda.colours import Colours
from horda.folders import Folder, Haystack, Listing
from horda.ui import tint


class FolderRow(Adw.ActionRow):
    """One folder: its name, where it is and whether its VM is off; at the end, its VM's name on a
    pill of the VM's colour, `#rrggbb` or None, which looks like the tab the folder opens in.

    With `on_forget`, also an x after the pill: it, or Delete on the row, hands the folder to
    `on_forget`, at once, as nothing is lost that opening the folder again wouldn't bring back.

    Not the name in the VM's colour: as text, a colour has to be darkened to be read on the light
    background, which turns orange into red; and a subtitle that is part coloured would be markup.
    """

    def __init__(
        self,
        folder: Folder,
        colour: str | None,
        on_forget: Callable[[Folder], None] | None = None,
    ) -> None:
        # Without use_markup=False, a folder called "<b>" in a VM would be read as markup.
        super().__init__(use_markup=False, activatable=True)
        self.folder = folder
        self.set_title(folder.name)
        about = f"~/{folder.path}"
        if folder.vm.state is not State.RUNNING:
            about += f" · {folder.vm.state.value}"
        self.set_subtitle(about)
        self._pill = tint.pill(folder.vm.label, colour)
        self.add_suffix(self._pill)
        if on_forget is not None:
            forget = Gtk.Button(
                icon_name="window-close-symbolic",
                tooltip_text=f"Forget {folder.name}; nothing changes in the VM",
                valign=Gtk.Align.CENTER,
                # A click leaves the focus where it was, mostly in the search.
                focus_on_click=False,
                css_classes=["flat", "circular"],
            )
            forget.connect("clicked", lambda _: on_forget(folder))
            self.add_suffix(forget)
            delete = Gtk.EventControllerKey()
            delete.connect("key-pressed", lambda _, key, code, held: self._deleted(key, held))
            self.add_controller(delete)
            self._on_forget = on_forget

    def _deleted(self, key: int, held: Gdk.ModifierType) -> bool:
        """Whether that was Delete, with no Ctrl, Alt or Shift; then the folder is forgotten."""
        if key not in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete):
            return False
        if held & Gtk.accelerator_get_default_mod_mask():
            return False
        self._on_forget(self.folder)
        return True

    def paint(self, colour: str | None) -> None:
        """The VM's colour, which the user changed."""
        tint.paint(self._pill, colour)


class FolderList(Gtk.Box):
    """Takes the folders of the VMs, the folders opened last and what was typed, and shows the
    matches in two groups: under Recent those opened last, also in a VM that is off, as
    folders.search orders them; then the others, as Haystack.search orders them.

    Each match has its VM's colour, from `colours`. `on_open` gets the folder the user picked.
    """

    def __init__(self, colours: Colours, on_open: Callable[[Folder], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self._colours = colours
        self._haystack = Haystack({})
        self._recent: list[Folder] = []
        self._looking = False
        self._typed = ""
        self._search = 0
        self._up_to_date = False
        self._open_best = False
        self._on_open = on_open
        self._recent_group = Adw.PreferencesGroup(title="Recent", visible=False)
        self._others_group = Adw.PreferencesGroup(visible=False)
        self._recent_rows: list[FolderRow] = []
        self._other_rows: list[FolderRow] = []
        # In a card, where the matches would be.
        self._empty = Gtk.Label(margin_top=24, margin_bottom=24, wrap=True, hexpand=True)
        self._nothing = Gtk.Box(css_classes=["card"])
        self._nothing.append(self._empty)
        self._others_group.add(self._nothing)
        self.append(self._recent_group)
        self.append(self._others_group)

    def set_listings(self, listings: Mapping[VM, Listing], looking: bool) -> None:
        """Each VM's folders; `looking` if more may come."""
        self._haystack = Haystack(listings)
        self._looking = looking
        self._find()

    def set_recent(self, recent: list[Folder]) -> None:
        """The folders opened last that can be opened, newest first, see recent.shown."""
        if recent != self._recent:
            self._recent = recent
            self._find()

    def set_typed(self, typed: str) -> None:
        if typed != self._typed:
            self._typed = typed
            self._open_best = False
            self._find()

    def paint(self, vm: VM) -> None:
        """Gives the VM's matches its colour, which the user changed."""
        for row in self._recent_rows + self._other_rows:
            if row.folder.vm.id == vm.id:
                row.paint(self._colours.of(vm))

    def open_best(self) -> None:
        """Opens the first match; if what was typed is still being searched for, or folders are
        still to come, then as soon as all are there. Never a match of what was typed before."""
        self._open_best = True
        if self._up_to_date and not self._looking:
            self._open_first()

    def _open_first(self) -> None:
        self._open_best = False
        rows = self._recent_rows + self._other_rows
        if rows:
            self._on_open(rows[0].folder)

    def _find(self) -> None:
        self._search += 1
        self._up_to_date = False
        if not self._typed:
            return
        asked, typed, haystack = self._search, self._typed, self._haystack

        def recent_found(recent: list[Folder], error: str | None) -> None:
            # A slower answer to what was typed before must not replace the present one.
            if asked != self._search:
                return

            def others_found(others: list[Folder], other_error: str | None) -> None:
                if asked == self._search:
                    shown = {folder.key for folder in recent}
                    others = [folder for folder in others if folder.key not in shown]
                    self._show(recent, others, error or other_error)

            haystack.search(typed, others_found)

        folders.search(self._recent, typed, recent_found)

    def _show(self, recent: list[Folder], others: list[Folder], error: str | None) -> None:
        # The match the user went to with the keys stays chosen; if it is gone, the best one. Not
        # in a tab in the background: the row would keep the focus when that tab is shown again.
        focused = (row for row in self._recent_rows + self._other_rows if row.is_focus())
        chosen = next((row.folder.key for row in focused if row.get_mapped()), None)
        self._recent_rows = self._fill(self._recent_group, self._recent_rows, recent)
        self._other_rows = self._fill(self._others_group, self._other_rows, others)
        rows = self._recent_rows + self._other_rows
        if chosen is not None and rows:
            keys = [row.folder.key for row in rows]
            rows[keys.index(chosen) if chosen in keys else 0].grab_focus()

        self._recent_group.set_visible(bool(recent))
        self._others_group.set_title("Other folders" if recent else "")
        # The recent matches may be all there is; or not yet, or not all that could be found.
        nothing = not others and (not recent or self._looking or error is not None)
        looked = "Still looking for folders…" if self._looking else "No such folder in a running VM"
        self._empty.set_label(error or looked)
        self._nothing.set_visible(nothing)
        self._others_group.set_visible(bool(others) or nothing)
        self._up_to_date = True
        if self._open_best and not self._looking:
            self._open_first()

    def _fill(
        self, group: Adw.PreferencesGroup, rows: list[FolderRow], found: list[Folder]
    ) -> list[FolderRow]:
        """Puts a row for each folder in the group, in place of the rows it had."""
        for row in rows:
            group.remove(row)
        rows = [FolderRow(folder, self._colours.of(folder.vm)) for folder in found]
        for row in rows:
            row.connect("activated", lambda row: self._on_open(row.folder))
            group.add(row)
        return rows
