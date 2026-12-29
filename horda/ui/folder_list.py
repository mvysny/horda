"""The folders that match what was typed."""

from collections.abc import Callable, Mapping

import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QFrame, QToolButton, QVBoxLayout, QWidget

from horda import folders
from horda.colours import Colours
from horda.folders import Folder, Haystack, Listing
from horda.hosts import VM, State
from horda.ui.rows import CARD, Group, Row, label, tool_button, tooltip
from horda.ui.tint import Pill


class FolderRow(Row):
    """One folder: its name, where it is and whether its VM is off; at the end, its VM's name on a
    pill of the VM's colour, `#rrggbb` or None, which looks like the group the folder opens in.

    With `on_forget`, also an x after the pill: it, or Delete on the row, hands the folder to
    `on_forget`, at once, as nothing is lost that opening the folder again wouldn't bring back.

    Not the name in the VM's colour: as text, a colour has to be darkened to be read on the light
    background, which turns orange into red.

    `set_folder` has it show another folder: a new row takes Qt some 3 ms to style, lay out and
    paint, so a new list of them at each letter typed held up the typing.
    """

    def __init__(
        self,
        folder: Folder,
        colour: str | None,
        on_forget: Callable[[Folder], None] | None = None,
    ) -> None:
        super().__init__(activatable=True)
        self.pill = Pill(folder.vm.label, colour)
        self.add_suffix(self.pill)
        self._on_forget = on_forget
        self._forget: QToolButton | None = None
        if on_forget is not None:
            # A click leaves the focus where it was, mostly in the search.
            self._forget = tool_button("", text="✕")
            self._forget.clicked.connect(lambda: on_forget(self.folder))
            self.add_suffix(self._forget)
        self._pressed: tuple[str, str] | None = None
        """The key of the folder that the pointer went down on."""
        self.set_folder(folder, colour)

    def set_folder(self, folder: Folder, colour: str | None) -> None:
        """Shows this folder in place of the one it had."""
        self.folder = folder
        self.set_title(folder.name)
        about = f"~/{folder.path}"
        if folder.vm.state is not State.RUNNING:
            about += f" · {folder.vm.state.value}"
        self.set_subtitle(about)
        self.pill.setText(folder.vm.label)
        if self.pill.tint != colour:  # a new style sheet is what takes long
            self.pill.paint(colour)
        if self._forget is not None:
            self._forget.setToolTip(tooltip(f"Forget {folder.name}; nothing changes in the VM"))
            self._forget.setDown(False)  # pressed for the folder before: its release does nothing

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._pressed = self.folder.key
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """A click opens the folder it began on, never one that came into the row meanwhile."""
        pressed, self._pressed = self._pressed, None
        if pressed == self.folder.key:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Delete, with no Ctrl, Alt or Shift, forgets the folder."""
        held = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        delete = event.key() == Qt.Key.Key_Delete and held == Qt.KeyboardModifier.NoModifier
        if delete and self._on_forget is not None:
            self._on_forget(self.folder)
            return
        super().keyPressEvent(event)

    def paint(self, colour: str | None) -> None:
        """The VM's colour, which the user changed."""
        self.pill.paint(colour)


class FolderGroup(Group):
    """Folders under a title, a FolderRow each, in its VM's colour from `colours`. `on_open` gets
    the folder whose row is activated; with `on_forget`, each row has its x, see FolderRow."""

    def __init__(
        self,
        title: str,
        colours: Colours,
        on_open: Callable[[Folder], None],
        on_forget: Callable[[Folder], None] | None = None,
    ) -> None:
        super().__init__(title)
        self._colours = colours
        self._on_open = on_open
        self._on_forget = on_forget
        self._rows: list[FolderRow] = []

    @property
    def folders(self) -> list[Folder]:
        """Those it shows, in their order."""
        return [row.folder for row in self._rows]

    def set_folders(self, folders: list[Folder]) -> int | None:
        """A row for each folder, in their order. The rows it has show other folders then, and only
        those it lacks are made, see FolderRow.

        The focus stays on its folder, also once the folder's VM runs. If that folder is gone,
        returns where its row was, for the caller to say which row has the focus now; None
        otherwise. Not while the rows aren't shown: one would keep the focus when shown again."""
        if folders == self.folders:
            return None
        place = self._focused()
        chosen = self._rows[place].folder.key if place is not None else None
        for row in self._rows[len(folders) :]:
            self.remove(row)
            row.deleteLater()
        del self._rows[len(folders) :]
        for row, folder in zip(self._rows, folders, strict=False):
            row.set_folder(folder, self._colours.of(folder.vm))
        for folder in folders[len(self._rows) :]:
            row = FolderRow(folder, self._colours.of(folder.vm), self._on_forget)
            row.activated.connect(lambda row=row: self._on_open(row.folder))
            self._rows.append(row)
            self.add(row)
        keys = [folder.key for folder in folders]
        if chosen in keys:
            self._rows[keys.index(chosen)].setFocus()
            return None
        return place

    def _focused(self) -> int | None:
        """Where the row is that has the focus; None if none does, or it isn't shown."""
        focus = QApplication.focusWidget()
        for place, row in enumerate(self._rows):
            if focus is not None and row.isVisible() and (focus is row or row.isAncestorOf(focus)):
                return place
        return None

    def focus_row(self, place: int) -> None:
        """Gives the focus to the row at `place`, or to the last one if there are fewer."""
        if self._rows:
            self._rows[min(place, len(self._rows) - 1)].setFocus()

    def paint(self, vm: VM) -> None:
        """Gives the VM's folders its colour, which the user changed."""
        for row in self._rows:
            if row.folder.vm.id == vm.id:
                row.paint(self._colours.of(vm))


class FolderList(QWidget):
    """Takes the folders of the VMs, the folders opened last and what was typed, and shows the
    matches in two groups: under Recent those opened last, also in a VM that is off, as
    folders.search orders them; then the others, as Haystack.search orders them.

    Each match has its VM's colour, from `colours`. `on_open` gets the folder the user picked.
    """

    def __init__(self, colours: Colours, on_open: Callable[[Folder], None]) -> None:
        super().__init__()
        self._haystack = Haystack({})
        self._recent: list[Folder] = []
        self._looking = False
        self._typed = ""
        self._search = 0
        self._up_to_date = False
        self._open_best = False
        self._on_open = on_open
        self._recent_group = FolderGroup("Recent", colours, on_open)
        self._recent_group.setVisible(False)
        self._others_group = FolderGroup("", colours, on_open)
        self._others_group.setVisible(False)
        # In a card, where the matches would be.
        self._empty = label(wrap=True)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._nothing = QFrame()
        self._nothing.setObjectName(CARD)
        inside = QVBoxLayout(self._nothing)
        inside.setContentsMargins(12, 24, 12, 24)
        inside.addWidget(self._empty)
        self._others_group.add(self._nothing)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)
        layout.addWidget(self._recent_group)
        layout.addWidget(self._others_group)
        layout.addStretch(1)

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
        self._recent_group.paint(vm)
        self._others_group.paint(vm)

    def open_best(self) -> None:
        """Opens the first match; if what was typed is still being searched for, or folders are
        still to come, then as soon as all are there. Never a match of what was typed before."""
        self._open_best = True
        if self._up_to_date and not self._looking:
            self._open_first()

    def _open_first(self) -> None:
        self._open_best = False
        folders = self._recent_group.folders + self._others_group.folders
        if folders:
            self._on_open(folders[0])

    def _find(self) -> None:
        self._search += 1
        self._up_to_date = False
        if not self._typed:
            return
        asked, typed, haystack = self._search, self._typed, self._haystack

        def recent_found(recent: list[Folder], error: str | None) -> None:
            # A slower answer to what was typed before must not replace the present one; nor go
            # to a list whose window is gone.
            if asked != self._search or not shiboken6.isValid(self):
                return

            def others_found(others: list[Folder], other_error: str | None) -> None:
                if asked == self._search and shiboken6.isValid(self):
                    shown = {folder.key for folder in recent}
                    others = [folder for folder in others if folder.key not in shown]
                    self._show(recent, others, error or other_error)

            haystack.search(typed, others_found)

        folders.search(self._recent, typed, recent_found)

    def _show(self, recent: list[Folder], others: list[Folder], error: str | None) -> None:
        # The match the user went to with the keys stays chosen; if it is gone, the best one.
        lost = [
            group.set_folders(found)
            for group, found in ((self._recent_group, recent), (self._others_group, others))
        ]
        self._recent_group.setVisible(bool(recent))
        self._others_group.set_title("Other folders" if recent else "")
        # The recent matches may be all there is; or not yet, or not all that could be found.
        nothing = not others and (not recent or self._looking or error is not None)
        looked = "Still looking for folders…" if self._looking else "No such folder in a running VM"
        self._empty.setText(error or looked)
        self._nothing.setVisible(nothing)
        self._others_group.setVisible(bool(others) or nothing)
        if any(place is not None for place in lost):
            (self._recent_group if recent else self._others_group).focus_row(0)
        self._up_to_date = True
        if self._open_best and not self._looking:
            self._open_first()
