"""The first tab."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCloseEvent, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLineEdit,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from horda import boxes, shell, state
from horda.boxes import VM, Box
from horda.colours import Colours
from horda.folders import Folder
from horda.gpu import Gpu
from horda.guard import Guard
from horda.tab_keys import TabKeys
from horda.ui.box_group import BoxGroup
from horda.ui.folder_list import FolderList
from horda.ui.preferences import Preferences
from horda.ui.recent_group import RecentGroup
from horda.ui.rows import Button, Clamp, Group, Row, label, rows_in, show

WIDTH = 900
"""The most the tab's content takes, in the middle of a wider window: rows wider than that are hard
to read across."""

NEW_BOX = "Add a box: the hostname of a machine with VMs"


class ProjectsTab(QWidget):
    """The folders opened last, the boxes and their VMs; as soon as something is typed, the
    matching folders instead. At the bottom, the button that opens the preferences.

    Typing anywhere in the tab goes into the search; Escape leaves it, and Tab and Shift+Tab go
    through the tab in the order it reads. `on_open` gets the folder the user picked, `on_sessions`
    a VM's tmux sessions, see VMRow. Keeps the boxes the user adds, and the folders opened last, in
    the file at `state_path`; raises StateError if that file is unusable.
    """

    def __init__(
        self,
        state_path: Path,
        colours: Colours,
        guard: Guard,
        gpu: Gpu,
        tab_keys: TabKeys,
        on_open: Callable[[Folder], None],
        on_sessions: Callable[[VM, list[shell.Session], str | None], None],
    ) -> None:
        super().__init__()
        self._state_path = state_path
        self._colours = colours
        self._guard = guard
        self._added = state.load(state_path)
        self._groups: list[BoxGroup] = []
        self._on_open = on_open
        self._on_sessions = on_sessions

        self._search = QLineEdit(placeholderText="Type to find a folder in a running VM")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._typed)
        self._search.returnPressed.connect(self._open_best)
        self._problems = label(wrap=True, error=True)
        self._problems.setVisible(False)
        self._folders = FolderList(colours, self._open)
        self._recent = RecentGroup(state_path, colours, self._open, self._forget)

        self._boxes = QVBoxLayout()
        self._boxes.setSpacing(24)
        self._new_box = QLineEdit(placeholderText=NEW_BOX)
        self._new_box.returnPressed.connect(self._add_box)
        self._new_box_problem = label(wrap=True, error=True)
        self._new_box_problem.setVisible(False)
        add = Group()
        add.add(self._new_box)
        add.add(self._new_box_problem)
        page = QWidget()
        parts = QVBoxLayout(page)
        parts.setContentsMargins(0, 0, 0, 0)
        parts.setSpacing(24)
        parts.addWidget(self._recent)
        parts.addLayout(self._boxes)
        parts.addWidget(add)
        parts.addStretch(1)

        # Each part on its own, so that the lists scroll from anywhere across the window.
        self._pages = QStackedWidget()
        self._boxes_page = _scrolled(Clamp(page, WIDTH))
        self._folders_page = _scrolled(Clamp(self._folders, WIDTH))
        self._pages.addWidget(self._boxes_page)
        self._pages.addWidget(self._folders_page)
        preferences = Button("Preferences")
        preferences.clicked.connect(lambda: Preferences(guard, gpu, tab_keys, self.window()).open())
        whole = QVBoxLayout(self)
        whole.setContentsMargins(24, 24, 24, 24)
        whole.setSpacing(12)
        whole.addWidget(Clamp(self._search, WIDTH))
        whole.addWidget(Clamp(self._problems, WIDTH))
        whole.addWidget(self._pages, 1)
        whole.addWidget(preferences, 0, Qt.AlignmentFlag.AlignHCenter)
        self.setFocusProxy(self._search)

        for box in [boxes.LOCAL] * boxes.has_virsh() + self._added:
            self._show_box(box)

    @property
    def search(self) -> QLineEdit:
        return self._search

    def focus_search(self) -> None:
        """Wherever the focus was in this tab: typing then finds a folder, and Enter opens it."""
        self._search.setFocus(Qt.FocusReason.OtherFocusReason)

    def paint(self, vm: VM) -> None:
        """Gives the VM's folders its colour, which the user changed."""
        self._recent.paint(vm)
        self._folders.paint(vm)

    def closeEvent(self, event: QCloseEvent) -> None:
        """The window closes: the boxes are no longer watched."""
        for group in self._groups:
            group.stop()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """What a widget in the tab left alone: a letter goes into the search, also while a button
        has the focus, such as the Start that was just clicked; then Enter opens the best match.
        Escape goes back from the matches. Down in the search goes to the first row below it: the
        best match, or the folder opened last."""
        pressed = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        held = pressed & ~Qt.KeyboardModifier.ShiftModifier
        if event.key() == Qt.Key.Key_Escape and self._stop_search():
            return
        down = event.key() == Qt.Key.Key_Down and pressed == Qt.KeyboardModifier.NoModifier
        if down and self._search.hasFocus():
            shown = rows_in(self._pages)  # the page that is shown: the other's rows are hidden
            if shown:
                shown[0].setFocus(Qt.FocusReason.TabFocusReason)
                show(shown[0])
            return
        typed = event.text()
        if held == Qt.KeyboardModifier.NoModifier and typed.isprintable() and typed.strip():
            self._search.setFocus(Qt.FocusReason.OtherFocusReason)
            self._search.insert(typed)
            return
        super().keyPressEvent(event)

    def focusNextPrevChild(self, next: bool) -> bool:
        """Tab and Shift+Tab go in the order the tab reads, not the order Qt made the widgets
        in: rows come and go."""
        window = self.window()

        def place(widget: QWidget) -> tuple[int, int]:
            # A widget in a row goes by its row's place, so it comes right after the row.
            row: QWidget | None = widget
            while row is not None and not isinstance(row, Row):
                row = row.parentWidget()
            at = (row or widget).mapTo(window, QPoint())
            return at.y(), widget.mapTo(window, QPoint()).x()

        takes = Qt.FocusPolicy.TabFocus
        chain = [
            widget
            for widget in self.findChildren(QWidget)
            if widget.isVisible() and widget.isEnabled() and widget.focusPolicy() & takes
            and not isinstance(widget, QScrollArea | QStackedWidget)
        ]  # fmt: skip
        if not chain:
            return False
        chain.sort(key=place)
        focus = QApplication.focusWidget()
        here = chain.index(focus) if focus in chain else (-1 if next else 0)
        target = chain[(here + (1 if next else -1)) % len(chain)]
        target.setFocus(
            Qt.FocusReason.TabFocusReason if next else Qt.FocusReason.BacktabFocusReason
        )
        show(target)
        return True

    def _show_box(self, box: Box) -> None:
        group = BoxGroup(
            box,
            self._colours,
            self._guard,
            self._folders_changed,
            self._on_sessions,
            self._remove_box,
        )
        self._groups.append(group)
        self._boxes.addWidget(group)
        self._folders_changed()  # its folders are to come

    def _add_box(self) -> None:
        problem = ""
        try:
            box = boxes.at(self._new_box.text())
            if box in self._added:
                raise ValueError(f"{box.name} is in the list already")
            state.save(self._state_path, [*self._added, box])
        except (ValueError, OSError) as e:
            problem = str(e)
        else:
            self._added.append(box)
            self._show_box(box)
            self._new_box.clear()
            self._search.setFocus()
        self._new_box_problem.setText(problem)
        self._new_box_problem.setVisible(bool(problem))

    def _remove_box(self, group: BoxGroup) -> None:
        left = [box for box in self._added if box != group.box]
        state.save(self._state_path, left)
        self._added = left
        self._groups.remove(group)
        group.stop()
        group.hide()
        group.deleteLater()
        self._search.setFocus()
        self._folders_changed()

    def _typed(self) -> None:
        typed = self._search.text().strip()
        if typed and self._pages.currentWidget() is self._boxes_page:
            # There may be new folders since the last time.
            for group in self._groups:
                group.refresh()
        self._folders.set_typed(typed)
        self._pages.setCurrentWidget(self._folders_page if typed else self._boxes_page)
        self._show_problems()

    def _stop_search(self) -> bool:
        """Back to the boxes, with the focus in the search. False if there was no search."""
        if not self._search.text():
            return False
        self._search.clear()
        self._search.setFocus()
        return True

    def _open_best(self) -> None:
        self._typed()  # as Enter may come before the matches are up to date
        self._folders.open_best()

    def _open(self, folder: Folder) -> None:
        self._search.clear()
        # Back in the search, also if the folder was a recent one: in a row, Enter would open it
        # again, not search.
        self._search.setFocus()
        self._on_open(folder)
        self._recent.opened(folder)
        self._folders.set_recent(self._recent.shown)

    def _forget(self, folder: Folder) -> None:
        self._recent.forget(folder)
        self._folders.set_recent(self._recent.shown)
        if not self._recent.shown:
            # The focus may have been in the last row.
            self._search.setFocus()

    def _folders_changed(self) -> None:
        listings = {vm: found for group in self._groups for vm, found in group.listings.items()}
        self._recent.set_vms((vm for group in self._groups for vm in group.vms), listings)
        self._folders.set_recent(self._recent.shown)
        self._folders.set_listings(listings, any(group.looking for group in self._groups))
        self._show_problems()

    def _show_problems(self) -> None:
        """Next to the matches, what may be missing from them; the boxes say it themselves."""
        problems = [problem for group in self._groups for problem in group.problems]
        self._problems.setText("\n".join(problems))
        searching = self._pages.currentWidget() is self._folders_page
        self._problems.setVisible(searching and bool(problems))


def _scrolled(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return area
