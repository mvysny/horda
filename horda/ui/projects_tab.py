"""The first tab."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from horda import gateway, hosts, shell, state
from horda.colours import Colours
from horda.folders import Folder, Listing
from horda.gateway import Keys
from horda.hosts import VM, VmHost
from horda.keeper import Kept
from horda.releases import Releases
from horda.ui.add_host import AddHost
from horda.ui.folder_list import FolderList, FolderRow
from horda.ui.host_group import HostGroup
from horda.ui.new_release import NewRelease
from horda.ui.recent_group import RecentGroup
from horda.ui.rows import Button, Clamp, Group, Row, heading, label, rows_in, show
from horda.ui.vm_row import VMRow

WIDTH = 900
"""The most a column of the tab takes, in a wider window: rows wider than that are hard to read
across."""

SIDE_BY_SIDE = 1100
"""From this width of the tab on, the hosts go beside the projects: each column then has some 500
pixels, as much as a host's meters and a VM's buttons need."""

NEW_HOST = "Add a host: the hostname of a machine with VMs, or localhost"


class ProjectsTab(QWidget):
    """Two parts, each under its heading: Projects, the search and the folders opened last; and
    Hosts, the hosts with their VMs. The hosts are beside the projects in a tab at least
    SIDE_BY_SIDE wide, and below them, past a line, in a narrower one. As soon as something is
    typed, the matching folders take the place of the folders opened last, and in a narrow tab of
    the hosts too. At the bottom, the button that opens the preferences, and over it a line once a
    newer Horda is out, see NewRelease.

    The search is under Projects, not over both parts: it finds folders, never a host or a VM. The
    folders opened last are Recent under Projects, rather than Recent projects: some are plain
    folders, such as `~/notes`.

    Typing anywhere in the tab goes into the search; Escape leaves it, and Tab and Shift+Tab go
    through the tab in the order it reads: Projects, then Hosts, then the buttons of the preferences
    and of About.
    `on_open` gets the folder the user picked, `on_sessions` a VM's sessions, those of `kept`, see
    VMRow, and
    `on_terminal` a VM and a folder in it for a terminal, from a VM's Terminal button: its home
    folder, `""`; `on_orca` a VM for its Orca, from its Orca button; `on_preferences`
    and `on_about` are called by their buttons. Keeps the hosts the user
    adds, and the folders opened last, in the file at `state_path`; raises StateError if that file
    is unusable.

    `regrouped` says that the projects that hold the folders may have changed, so the order of the
    groups of tabs, see D_tab_groups.
    """

    regrouped = Signal()

    def __init__(
        self,
        state_path: Path,
        colours: Colours,
        keys: Keys,
        kept: Kept,
        releases: Releases,
        on_open: Callable[[Folder], None],
        on_sessions: Callable[[VM, list[shell.Session], str | None], None],
        on_terminal: Callable[[VM, str], None],
        on_orca: Callable[[VM], None],
        on_preferences: Callable[[], None],
        on_about: Callable[[], None],
    ) -> None:
        super().__init__()
        self._state_path = state_path
        self._colours = colours
        self._keys = keys
        self._kept = kept
        self._added = state.read(state_path).hosts
        self._groups: list[HostGroup] = []
        self._on_open = on_open
        self._on_sessions = on_sessions
        self._on_terminal = on_terminal
        self._on_orca = on_orca
        self._listings: dict[str, Listing] = {}
        """Each VM's folders, by the VM's id, once it listed them."""

        self._search = QLineEdit(placeholderText="Type to find a folder in a running VM")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._typed)
        self._search.returnPressed.connect(self._open_best)
        self._problems = label(wrap=True, error=True)
        self._problems.setVisible(False)
        self._folders = FolderList(colours, self._open)
        self._recent = RecentGroup(state_path, colours, self._open, self._forget)

        self._hosts = QVBoxLayout()
        self._hosts.setSpacing(24)
        self._new_host = QLineEdit(placeholderText=NEW_HOST)
        self._new_host.returnPressed.connect(self._add_host)
        self._new_host_problem = label(wrap=True, error=True)
        self._new_host_problem.setVisible(False)
        add = Group()
        add.add(self._new_host)
        add.add(self._new_host_problem)
        # Moves between the columns, see _arrange.
        self._hosts_part = QWidget()
        hosts_part = QVBoxLayout(self._hosts_part)
        hosts_part.setContentsMargins(0, 0, 0, 0)
        hosts_part.setSpacing(24)
        hosts_part.addWidget(heading("Hosts", big=True))
        hosts_part.addLayout(self._hosts)
        hosts_part.addWidget(add)

        projects_part = QWidget()
        top = QVBoxLayout(projects_part)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(12)
        top.addWidget(heading("Projects", big=True))
        top.addWidget(self._search)
        top.addWidget(self._problems)
        self._below_line = _line(Qt.Orientation.Horizontal)
        recent_page = QWidget()
        self._recent_column = QVBoxLayout(recent_page)
        self._recent_column.setContentsMargins(0, 0, 0, 0)
        self._recent_column.setSpacing(24)
        self._recent_column.addWidget(self._recent)
        self._recent_column.addWidget(self._below_line)
        self._recent_column.addStretch(1)
        hosts_page = QWidget()
        self._hosts_column = QVBoxLayout(hosts_page)
        self._hosts_column.setContentsMargins(0, 0, 0, 0)
        self._hosts_column.addStretch(1)

        # Each list scrolls on its own, and from anywhere beside it, out to the window's edge: its
        # content leans towards the middle of the tab.
        self._top = Clamp(projects_part, WIDTH)
        self._recent_clamp = Clamp(recent_page, WIDTH)
        self._folders_clamp = Clamp(self._folders, WIDTH)
        self._recent_page = _scrolled(self._recent_clamp)
        self._folders_page = _scrolled(self._folders_clamp)
        self._pages = QStackedWidget()
        self._pages.addWidget(self._recent_page)
        self._pages.addWidget(self._folders_page)
        self._projects_column = QWidget()
        projects_column = QVBoxLayout(self._projects_column)
        projects_column.setContentsMargins(0, 0, 0, 0)
        projects_column.setSpacing(12)
        projects_column.addWidget(self._top)
        projects_column.addWidget(self._pages, 1)
        self._between_line = _line(Qt.Orientation.Vertical)
        hosts_clamp = Clamp(hosts_page, WIDTH)
        hosts_clamp.lean(Qt.AlignmentFlag.AlignLeft)
        self._hosts_page = _scrolled(hosts_clamp)
        columns = QHBoxLayout()
        columns.setSpacing(24)
        columns.addWidget(self._projects_column, 1)
        columns.addWidget(self._between_line)
        columns.addWidget(self._hosts_page, 1)

        preferences, about = Button("Preferences"), Button("About")
        preferences.clicked.connect(on_preferences)
        about.clicked.connect(on_about)
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        buttons.addStretch(1)
        buttons.addWidget(preferences)
        buttons.addWidget(about)
        buttons.addStretch(1)
        self._bottom = QWidget()
        bottom = QVBoxLayout(self._bottom)
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(12)
        bottom.addWidget(NewRelease(releases))
        bottom.addLayout(buttons)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(24, 24, 24, 24)
        whole.setSpacing(12)
        whole.addLayout(columns, 1)
        whole.addWidget(self._bottom)
        self.setFocusProxy(self._search)
        self._wide = False
        self._arrange()  # until the tab has its width

        for host in self._added:
            self._show_host(host)

    @property
    def search(self) -> QLineEdit:
        return self._search

    def focus_search(self) -> None:
        """Wherever the focus was in this tab: typing then finds a folder, and Enter opens it."""
        self._search.setFocus(Qt.FocusReason.OtherFocusReason)

    def chosen(self) -> tuple[VM, str] | None:
        """Where Alt+T and then T open a terminal from this tab: the VM and the folder of the row
        that has the focus, or a button in it, as `on_terminal` takes them; a VM's row gives its
        home folder. None if the focus is in no row, as in the search."""
        widget = QApplication.focusWidget()
        if widget is None or not self.isAncestorOf(widget):
            return None
        while widget is not None and not isinstance(widget, Row):
            widget = widget.parentWidget()
        if isinstance(widget, FolderRow):
            return widget.folder.vm, widget.folder.path
        if isinstance(widget, VMRow):
            return widget.vm, ""
        return None

    def list_sessions(self) -> None:
        """Asks every running VM for its sessions anew, as another program keeps them now."""
        for group in self._groups:
            group.list_sessions()

    def look_for_sessions(self) -> None:
        """Asks every running VM whether it has more sessions by now, such as a phone's."""
        for group in self._groups:
            group.look_for_sessions()

    def look_for_orca(self, vm: str) -> None:
        """Asks the VM of this id whether it has Orca by now, so that its row gets the button."""
        for group in self._groups:
            group.look_for_orca(vm)

    def paint(self, vm: VM) -> None:
        """Gives the VM's folders its colour, which the user changed."""
        self._recent.paint(vm)
        self._folders.paint(vm)

    def holder(self, vm: str, path: str) -> str | None:
        """The project that the VM of this id listed and that the folder is inside, see
        Listing.holder; None if none does, or the VM hasn't listed its folders."""
        listing = self._listings.get(vm)
        return None if listing is None else listing.holder(path)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        wide = event.size().width() >= SIDE_BY_SIDE
        if wide != self._wide:
            self._wide = wide
            self._arrange()

    def _arrange(self) -> None:
        """The hosts beside the projects, or below them, past a line. The focus stays where it
        was, also in a host."""
        focus = QApplication.focusWidget()
        if self._wide:
            self._hosts_column.insertWidget(0, self._hosts_part)
        else:
            self._recent_column.insertWidget(2, self._hosts_part)  # after the line
        self._hosts_part.show()  # as a widget that moves is hidden
        self._below_line.setVisible(not self._wide)
        self._between_line.setVisible(self._wide)
        self._hosts_page.setVisible(self._wide)
        towards_the_hosts = Qt.AlignmentFlag.AlignRight if self._wide else None
        for clamp in (self._top, self._recent_clamp, self._folders_clamp):
            clamp.lean(towards_the_hosts)
        if focus is not None and self._hosts_part.isAncestorOf(focus):
            focus.setFocus()

    def stop(self) -> None:
        """The window closed: the hosts are no longer watched. Needs no widget, as those may be gone
        by then."""
        for group in self._groups:
            group.stop()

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
        in: rows come and go. Projects first, then Hosts, also beside it, then the buttons
        below both."""
        window = self.window()
        parts = (self._projects_column, self._hosts_page, self._bottom)

        def place(widget: QWidget) -> tuple[int, int, int]:
            mine = (n for n, it in enumerate(parts) if it is widget or it.isAncestorOf(widget))
            part = min(mine, default=len(parts))
            # A widget in a row goes by its row's place, so it comes right after the row.
            row: QWidget | None = widget
            while row is not None and not isinstance(row, Row):
                row = row.parentWidget()
            at = (row or widget).mapTo(window, QPoint())
            return part, at.y(), widget.mapTo(window, QPoint()).x()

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

    def _show_host(self, host: VmHost) -> None:
        group = HostGroup(
            host,
            self._colours,
            self._keys,
            self._kept,
            self._folders_changed,
            self._on_sessions,
            lambda vm: self._on_terminal(vm, ""),
            self._on_orca,
            self._remove_host,
        )
        self._groups.append(group)
        self._hosts.addWidget(group)
        self._folders_changed()  # its folders are to come

    def _add_host(self) -> None:
        """Asks about the host in a dialog, and adds it once its Gateway answered."""
        problem = ""
        try:
            host = hosts.at(self._new_host.text())
            if "@" in self._new_host.text():
                raise ValueError(
                    f"A host is a hostname alone: Horda always logs in as {gateway.USER}"
                )
            if host in self._added:
                raise ValueError(f"{host.name} is in the list already")
        except ValueError as e:
            problem = str(e)
        else:
            dialog = AddHost(host, self._keys, self)
            dialog.added.connect(lambda: self._keep_host(host))
            dialog.open()
        self._complain_of_new_host(problem)

    def _keep_host(self, host: VmHost) -> None:
        added = [*self._added, host]
        try:
            state.update(self._state_path, lambda saved: replace(saved, hosts=added))
        except OSError as e:
            self._complain_of_new_host(str(e))
            return
        self._added.append(host)
        self._show_host(host)
        self._new_host.clear()
        self._search.setFocus()

    def _complain_of_new_host(self, problem: str) -> None:
        self._new_host_problem.setText(problem)
        self._new_host_problem.setVisible(bool(problem))

    def _remove_host(self, group: HostGroup) -> None:
        left = [host for host in self._added if host != group.host]
        state.update(self._state_path, lambda saved: replace(saved, hosts=left))
        self._added = left
        self._keys.forget(group.host)
        self._groups.remove(group)
        group.stop()
        group.hide()
        group.deleteLater()
        self._search.setFocus()
        self._folders_changed()

    def _typed(self) -> None:
        typed = self._search.text().strip()
        if typed and self._pages.currentWidget() is self._recent_page:
            # There may be new folders since the last time.
            for group in self._groups:
                group.refresh()
        self._folders.set_typed(typed)
        self._pages.setCurrentWidget(self._folders_page if typed else self._recent_page)
        self._show_problems()

    def _stop_search(self) -> bool:
        """Back to the folders opened last, with the focus in the search. False if there was no
        search."""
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
        self.remember(folder)

    def remember(self, folder: Folder) -> None:
        """Puts a folder first in Recent, which was opened from here or elsewhere."""
        self._recent.opened(folder)
        self._folders.set_recent(self._recent.folders)

    def forget(self, folder: Folder) -> None:
        """Takes a folder off Recent."""
        self._recent.forget(folder)
        self._folders.set_recent(self._recent.folders)

    def _forget(self, folder: Folder) -> None:
        self.forget(folder)
        if not self._recent.folders:
            # The focus may have been in the last row.
            self._search.setFocus()

    def _folders_changed(self) -> None:
        listings = {vm: found for group in self._groups for vm, found in group.listings.items()}
        self._listings = {vm.id: listing for vm, listing in listings.items()}
        self._recent.set_vms((vm for group in self._groups for vm in group.vms), listings)
        self._folders.set_recent(self._recent.folders)
        self._folders.set_listings(listings, any(group.looking for group in self._groups))
        self._show_problems()
        self.regrouped.emit()

    def _show_problems(self) -> None:
        """Next to the matches, what may be missing from them; the hosts say it themselves."""
        problems = [problem for group in self._groups for problem in group.problems]
        self._problems.setText("\n".join(problems))
        searching = self._pages.currentWidget() is self._folders_page
        self._problems.setVisible(searching and bool(problems))


def _line(orientation: Qt.Orientation) -> QFrame:
    """A thin line between the two parts of the tab, as pale as a card's edge."""
    line = QFrame()
    line.setStyleSheet("background: rgba(127, 127, 127, 0.35); border: none;")
    if orientation == Qt.Orientation.Vertical:
        line.setFixedWidth(1)
    else:
        line.setFixedHeight(1)
    return line


def _scrolled(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return area
