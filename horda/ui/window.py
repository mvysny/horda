"""Horda's only window."""

import logging
import os
import sys
import time
from collections.abc import Hashable
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import TracebackType
from typing import Protocol

import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QStandardPaths, Qt
from PySide6.QtGui import (
    QCloseEvent,
    QGuiApplication,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QShowEvent,
    QWheelEvent,
    QWindow,
)
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QRhiWidget,
    QVBoxLayout,
    QWidget,
)

from horda import desktop_entry, flatpak, orca, process, skills, state, tab_keys, worktrees
from horda.about import Version
from horda.apps import Apps
from horda.code_server import CodeServer, local_port
from horda.colours import Colours
from horda.first_tab import FirstTab, Kind
from horda.folders import Folder
from horda.gateway import Keys
from horda.gpu import Gpu
from horda.hosts import VM, State
from horda.keeper import Kept
from horda.notices import Notices
from horda.opening import File
from horda.orca import Pairing, Where
from horda.releases import Releases
from horda.sandbox import Problem
from horda.server import Server
from horda.shell import MOST_SESSIONS, Program, Session
from horda.state import StateError
from horda.tab_groups import Group, arranged
from horda.tab_keys import CTRL, HELD, SHIFT, Do, Press, TabKeys
from horda.terminal import Status
from horda.terminal_style import TerminalStyle
from horda.ui.about import About
from horda.ui.action_menu import Action, ActionMenu, Run, WhenKeysBack
from horda.ui.code_tab import CodeTab
from horda.ui.files_tab import FilesTab
from horda.ui.orca_tab import OrcaTab
from horda.ui.preferences import Preferences
from horda.ui.projects_tab import ProjectsTab
from horda.ui.rows import STYLE, heading, label
from horda.ui.server_page import browser_profile
from horda.ui.tab_tree import BesideTree, Label, TabTree
from horda.ui.tab_view import Page, TabView
from horda.ui.terminal_tab import TerminalTab
from horda.ui.tint import symbolic
from horda.ui.toasts import Toast, Toasts
from horda.ui.watch import follow_window
from horda.ui.worktree_dialogs import DeleteWorktree, PickWorktree
from horda.unique import TOKEN
from horda.way import Way
from horda.worktrees import Worktree

ICON = Path(__file__).parent / "icon.svg"

IDE_RANK, TERMINAL_RANK = range(2)
"""The ranks of a group's pages: code-server first, then the terminals, lazygit's, Claude Code's,
the files and Orca too, each where it was opened, see D_tab_groups."""

ZOOM_IN = (Qt.Key.Key_Equal, Qt.Key.Key_Plus)
ZOOM_OUT = (Qt.Key.Key_Minus,)

ZOOMS = (0.5, 0.67, 0.8, 0.9, 1.0, 1.1, 1.2, 1.33, 1.5, 1.7, 2.0, 2.4, 3.0)
"""How far Ctrl+= and Ctrl+- zoom the pages, step by step, as browsers do."""

EDGE = 5
"""How far in from its edge the window can be resized with the pointer: it draws its own frame."""

OUTDATED_SECONDS = 15
"""How long the toast stays that says a VM's tmux is too old to tell whether an agent works."""

AWAY_SECONDS = 1
"""How long the window was without the focus for the user to have been elsewhere, where they may
have started terminals: a menu or a dialog that closes takes a moment of it too."""


class VmTab(Protocol):
    """What the window needs of a tab of a VM, a CodeTab, a TerminalTab, a FilesTab or an OrcaTab:
    its VM, what its tab says, as plain text, and its zoom."""

    @property
    def vm(self) -> VM: ...
    @property
    def tab_title(self) -> str: ...
    @property
    def tab_tooltip(self) -> str: ...
    @property
    def tab_icon(self) -> QIcon: ...
    def zoom(self, level: float) -> None: ...


class Window(QWidget):
    """Tabs in a tree at the left, the projects first, and beside it the page of the one that is
    shown; or what is wrong if the saved state is unusable.

    The other tabs come in groups, each a folder's, or a VM's own, its label first: code-server's
    tab says `IDE`, lazygit's `lazygit`, and a terminal's the title its program set, or else its
    folder's name, each after its icon. Each group is on a band of its VM's colour. See
    D_tab_groups. Every page and every terminal is zoomed as far as the others, and every terminal
    has the theme and the font of the preferences. The window draws its own frame, with no title
    bar, whose part the tree plays, see D_tab_tree: dragging it moves the window, whose edge
    resizes it.
    """

    def __init__(self, state_path: Path) -> None:
        super().__init__()
        self.setWindowTitle("Horda")
        self.setWindowIcon(QIcon(str(ICON)))
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setMouseTracking(True)
        self.setStyleSheet(STYLE)
        # Once it isn't maximized, see D_maximized: beside the tree, room for Projects' two columns,
        # see projects_tab.SIDE_BY_SIDE.
        self.resize(1360, 800)
        self._state_path = state_path
        self._servers: dict[str, CodeServer] = {}
        self._orcas: dict[str, Server[Where]] = {}
        """The way to each VM's Orca, by the VM's id."""
        self._terminal_left: str | None = None
        """The VM, by id, of the terminal that is shown, see `_left_terminal`."""
        self._version = Version()
        self._profiles: dict[str, QWebEngineProfile] = {}
        self._apps: dict[str, Apps] = {}
        """The connection that each VM's terminals share, by the VM's id."""
        self._when_keys_back = WhenKeysBack(self)
        self._menu: ActionMenu | None = None
        self._preferences: Preferences | None = None
        """Those opened last, open or not."""
        self._chosen: tuple[VM, str] | None = None
        """Projects' row that had the focus as the menu opened, which its actions are about: Qt may
        not have given the focus back to the row yet as one runs."""
        """Alt+T's, while it is open."""
        self._watched: QWindow | None = None
        self._watching = False
        """Whether the window takes its keys, and has the bells' notifications: not if the state
        is unusable, nor once the window closed."""
        self._rescaling = False
        self._said_outdated = False
        """Whether a toast said that a VM's tmux passes on nothing of what a program says it does:
        once a run."""
        self._said_fleeting: set[str] = set()
        """The VMs, by id, for which a toast said that their terminals end soon after Horda does."""
        self._had_tabs: set[tuple[str, str]] = set()
        """The sessions that have a tab or had one since the same program keeps the terminals, each
        by its VM's id and its key: a VM may list one, asked a moment before, whose tab the user has
        closed since."""
        self._too_many: set[str] = set()
        """The VMs, by id, for which a toast said that not all of their sessions get a tab."""
        self._unfocused_at: float | None = None
        """When the window lost the focus; None while it has it."""
        self._said_unnoticed = False
        """Whether a toast said why a bell showed no notification: once a run."""
        self._advised: set[tuple[str, str]] = set()
        """The VMs, by id, each with the program, code-server or Orca, for which a toast said what
        to change in its settings."""
        # Ready for the pages from the start: Qt would make the window anew, hidden and shown
        # again, as the first web view comes into it, whose drawing needs another kind of surface.
        QRhiWidget(self).hide()
        self._toast: Toast | None = None
        self._bug: Toast | None = None
        """The toast that says Horda hit a bug, while it shows."""
        self._unsandboxed_toast: Toast | None = None
        """The toast that says a page runs without Chromium's whole sandbox, while it shows."""
        self._tabs = TabView(self._arrange)
        self._tree = TabTree(
            self._tabs, self._show_menu, self._describe, self._go_to, self._toggle_tabs
        )
        self._tree.widened.connect(self._keep_width)
        self._toasts = Toasts()
        content = QGridLayout()
        content.addWidget(self._tabs, 0, 0)
        content.addWidget(
            self._toasts, 0, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter
        )
        self._frame = BesideTree(self, self._tree, content)
        self._fit_frame()
        try:
            saved = state.read(state_path)
            self._zoom = saved.zoom
            self._tree.widen(saved.tabs_width)
            self._tree.fold(saved.tabs_collapsed)
            self._style = TerminalStyle(state_path, self._restyle)
            self._colours = Colours(state_path, self._paint)
            self._ssh_keys = Keys(state_path.parent)
            self._gpu = Gpu(state_path)
            self._tab_keys = TabKeys(state_path)
            self._first_tab = FirstTab(state_path)
            app_id = QGuiApplication.desktopFileName()
            self._notices = Notices(state_path, app_id, self._say_unnoticed)
            self._kept = Kept(state_path, self._keeper_changed)
            self._releases = Releases(state_path, self._version.installed)
            self._projects = ProjectsTab(
                state_path,
                self._colours,
                self._ssh_keys,
                self._kept,
                self._releases,
                self._open_project,
                self._found,
                self._open_terminal_in,
                self._open_orca,
                self._show_preferences,
                self._show_about,
            )
            self._projects.regrouped.connect(self._tabs.regroup)
            self._tabs.emptied.connect(self._offer_to_delete)
            self._tabs.shown.connect(self._left_terminal)
        except StateError as e:
            # Never start without the hosts: adding one would then overwrite the file.
            self._tabs.addWidget(
                _status_page("Which hosts were there?", f"{e}\nRepair the file or delete it.")
            )
            return
        # Pinned: always the first tab, and it can't be closed. In the text's colour, see
        # close_icon.
        icon = symbolic(QIcon.fromTheme("view-list-symbolic").pixmap(32, 32))
        self._tabs.add(Page(self._projects, "Projects", pinned=True, icon=icon))
        self._tabs.select(self._tabs.pages()[0])
        # Before the window is shown, which is when GNOME looks for its entry.
        try:
            if flatpak.ID is None:  # else the package brings it, and nobody would see this one
                desktop_entry.write(QGuiApplication.desktopFileName())
        except OSError as e:
            said = f"GNOME shows no icon for Horda, as its desktop entry can't be written: {e}"
            self._toasts.say(said, 0)
        app = QGuiApplication.instance()
        assert isinstance(app, QGuiApplication)
        app.focusWindowChanged.connect(self._focus_came)
        # Before the page in a tab gets the key, or code-server would keep it.
        self._watching = True

    @property
    def tabs(self) -> TabView:
        return self._tabs

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Takes the keys that are Horda's, and lets the others go on to the tab. While Alt+T's
        menu is open, every key is the menu's: it comes here until the menu has the keyboard,
        which may take a moment. A dialog's keys are its own: it is a window of its own.

        A touchpad's scroll goes on as `_touchpad` makes it."""
        if isinstance(event, QWheelEvent):
            return self._touchpad(watched, event)
        if event.type() != QEvent.Type.KeyPress:
            return False
        assert isinstance(event, QKeyEvent)
        if self._menu is not None and shiboken6.isValid(self._menu):
            self._menu.press(event)
            return True
        run = self._keys(event)
        # Held down, one goes on from tab to tab, but the tabs collapse or expand once.
        if run is not None and not (event.isAutoRepeat() and run == self._toggle_tabs):
            run()
        return run is not None

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._watching:
            self._watched = follow_window(self, self, self._watched)

    def _touchpad(self, window: QObject, event: QWheelEvent) -> bool:
        """Sends a touchpad's scroll on as Chromium should take it: a pixel of the finger, a
        pixel of the page. Qt WebEngine scrolls by the angle of a wheel alone, 60 px for each
        click of 120, and Qt's Wayland makes 12 of that angle of each pixel of a touchpad: 20 px
        of the finger scrolled a page 120 px, and VS Code, which goes by `wheelDeltaY`, two
        clicks. A wheel's click, which has no scroll phase, goes on as it is. See
        R_touchpad_scrolling.

        Only a page's: Qt hands a wheel event sent here to the widget under the pointer alone,
        never to the scroll area around it, so Projects wouldn't scroll."""
        touchpad = event.phase() != Qt.ScrollPhase.NoScrollPhase
        if self._rescaling or not touchpad or event.pixelDelta().isNull():
            return False
        if not self._over_page(event.position().toPoint()):
            return False
        # Qt WebEngine's pixels for an angle: wheelScrollLines lines of 20 px for each 120.
        per_pixel = 120 / (20 * (QApplication.wheelScrollLines() or 3))
        pixels = event.pixelDelta()
        angle = QPoint(round(pixels.x() * per_pixel), round(pixels.y() * per_pixel))
        rescaled = QWheelEvent(
            event.position(), event.globalPosition(), pixels, angle, event.buttons(),
            event.modifiers(), event.phase(), event.inverted(), event.source(),
            event.pointingDevice(),
        )  # fmt: skip
        self._rescaling = True
        try:
            QCoreApplication.sendEvent(window, rescaled)
        finally:
            self._rescaling = False
        return True

    def _over_page(self, at: QPoint) -> bool:
        """Whether this point of the window is in a web page, code-server's or Orca's."""
        widget = self.childAt(at)
        while widget is not None and not isinstance(widget, QWebEngineView):
            widget = widget.parentWidget()
        return widget is not None

    def bug(
        self, kind: type[BaseException], error: BaseException, traceback: TracebackType | None
    ) -> None:
        """For sys.excepthook, which PySide calls with what a slot, an event's method or a
        callback raised and nothing caught, and then goes on: logged whole, and said in a toast,
        one at a time, as a bug in drawing would come again with every frame. What isn't an
        Exception, such as Ctrl+C in the terminal that started Horda, goes on to Python's."""
        if not issubclass(kind, Exception):
            sys.__excepthook__(kind, error, traceback)
            return
        logging.getLogger(__name__).error("Horda's bug", exc_info=(kind, error, traceback))
        if not shiboken6.isValid(self) or (self._bug is not None and shiboken6.isValid(self._bug)):
            return
        said = f"{kind.__name__}: {error}"[:300]
        self._bug = self._toasts.say(f"Horda hit a bug, which its log tells in full: {said}", 0)

    def come_forward(self, token: str) -> None:
        """Shows the window, and asks for the focus with the token of whatever asked, a later start
        of Horda or a click on a notification, if it gave one: Qt's Wayland takes it from the
        environment, once (R_qt_webengine)."""
        if token:
            os.environ[TOKEN] = token
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()  # as large as it was, also maximized
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Ends every page, then the profiles they used, and stops watching the hosts, but only once
        what was being copied has cleaned up after itself: the connections to the VMs go through
        those to their hosts. A terminal only detaches from its session. The notifications of the
        bells go too."""
        if self._watching:
            self._notices.end()
        self._watching = False
        if self._watched is not None and shiboken6.isValid(self._watched):
            self._watched.removeEventFilter(self)
        self._watched = None
        pages = self._tabs.pages()
        files = [page.widget for page in pages if isinstance(page.widget, FilesTab)]
        for page in pages:
            if not page.pinned:
                page.widget.close()

        def close_projects() -> None:
            if files:
                files.pop().when_over(close_projects)
            elif pages:
                self._projects.stop()

        close_projects()
        for profile in self._profiles.values():
            shiboken6.delete(profile)
        self._profiles.clear()
        self._servers.clear()
        self._orcas.clear()
        event.accept()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            self._fit_frame()
        super().changeEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """On the edge, which the window draws itself: resizes it."""
        edges = self._edges(event.position().toPoint())
        handle = self.windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and edges and handle is not None:
            handle.startSystemResize(edges)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        edges = self._edges(event.position().toPoint())
        corner = edges in (
            Qt.Edge.TopEdge | Qt.Edge.LeftEdge,
            Qt.Edge.BottomEdge | Qt.Edge.RightEdge,
        )
        other_corner = edges in (
            Qt.Edge.TopEdge | Qt.Edge.RightEdge,
            Qt.Edge.BottomEdge | Qt.Edge.LeftEdge,
        )
        if corner:
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif other_corner:
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        """A line round the window, as it has no frame of the desktop's."""
        super().paintEvent(event)
        if not self.isMaximized() and not self.isFullScreen():
            painter = QPainter(self)
            painter.setPen(self.palette().mid().color())
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
            painter.end()

    def _fit_frame(self) -> None:
        """Room for the edge, unless the window takes the whole screen."""
        whole = self.isMaximized() or self.isFullScreen()
        margin = 0 if whole else EDGE
        self._frame.setContentsMargins(margin, margin, margin, margin)

    def _edges(self, at: QPoint) -> Qt.Edge:
        if self.isMaximized() or self.isFullScreen():
            return Qt.Edge(0)
        edges = Qt.Edge(0)
        if at.x() < EDGE:
            edges |= Qt.Edge.LeftEdge
        if at.x() >= self.width() - EDGE:
            edges |= Qt.Edge.RightEdge
        if at.y() < EDGE:
            edges |= Qt.Edge.TopEdge
        if at.y() >= self.height() - EDGE:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _open_project(self, folder: Folder) -> None:
        """Shows the first tab of the folder's group; if it has none, opens what the preferences
        say, see D_first_tab."""
        vm, kind = folder.vm, self._first_tab.kind
        pages = self._tabs.pages_of(Group.of(vm.id, folder.path))
        if pages:
            self._tabs.select(pages[0])
        elif kind is Kind.IDE:
            self._open(folder)
        else:
            program = Program.CLAUDE if kind is Kind.CLAUDE else None
            self._open_terminal_in(vm, folder.path, program)

    def _open(self, folder: Folder) -> None:
        """Shows the folder's code-server, and opens it first, in the folder's group, if it has
        no tab."""
        self._tabs.select(self._code_of(folder))

    def _code_of(self, folder: Folder) -> Page:
        """The tab of the folder's code-server, added if there is none."""
        for page in self._tabs.pages():
            if isinstance(page.widget, CodeTab) and page.widget.shows(folder):
                return page
        return self._add_code(folder)

    def _add_code(self, folder: Folder) -> Page:
        """A tab for the folder's code-server, first in the folder's group. In the background: it
        connects once it is shown, see CodeTab."""
        vm = folder.vm
        problem = None
        if vm.id not in self._servers:
            port, problem = self._port(vm)
            self._servers[vm.id] = CodeServer(self._way(vm), port)
        tab = CodeTab(
            folder,
            self._servers[vm.id],
            self._way(vm),
            self._apps_of(vm),
            partial(self._profile_of, vm),
            lambda opened: self._open_after(tab, opened),
            lambda missing: self._unsandboxed(vm, missing),
            lambda advice: self._advise(vm, "code-server", advice),
            self._zoom,
        )
        if problem is not None:
            tab.warn(problem)
        page = Page(
            tab,
            tab.tab_title,
            tooltip=tab.tab_tooltip,
            icon=tab.tab_icon,
            group=Group.of(vm.id, folder.path),
            rank=IDE_RANK,
        )
        self._tabs.add(page)
        self._paint(vm)
        return page

    def _profile_of(self, vm: VM) -> QWebEngineProfile:
        """What the pages of the VM's code-server and Orca share, made once a tab asks for it."""
        if vm.id not in self._profiles:
            data = self._state_path.parent / "web-qt"
            caches = QStandardPaths.StandardLocation.GenericCacheLocation
            cache = Path(QStandardPaths.writableLocation(caches)) / "horda" / "web-qt"
            if not self._profiles:  # none is in use yet
                state.rename_older(data)
                state.rename_older(cache)
            self._profiles[vm.id] = browser_profile(data / vm.id, cache / vm.id, self)
        return self._profiles[vm.id]

    def _open_after(self, tab: CodeTab, folder: Folder) -> None:
        """A folder that the page in `tab` opened, as code-server's new window, such as a
        worktree's: in its own group, which comes right after the project's if the folder is
        inside it, see D_tab_groups."""
        self._open(folder)

    def _unsandboxed(self, vm: VM, missing: Problem) -> None:
        """Says that the page of a tab that opened runs without Chromium's whole sandbox, as
        its process lacks what horda.sandbox says: for every such tab, but in one toast at a
        time, as a few may open at once."""
        shows = self._unsandboxed_toast
        # Closed, it is hidden at once and deleted only later.
        if shows is not None and shiboken6.isValid(shows) and not shows.isHidden():
            return
        self._unsandboxed_toast = self._toasts.say(
            f"The page of {vm.label} runs without Chromium's whole sandbox: its process"
            f" {missing.lacks}. {missing.means}",
            0,
        )

    def _advise(self, vm: VM, program: str, advice: str) -> None:
        """Says what to change in the settings of the VM's code-server or Orca: once a run for each
        VM, as each has its own to put right."""
        if (vm.id, program) not in self._advised:
            self._advised.add((vm.id, program))
            self._toasts.say(advice, 0)

    def _open_orca(self, vm: VM) -> None:
        """Shows the page of the VM's Orca, and opens it first, last in the VM's own group, if it
        has no tab: one for each VM, as it shows all of its projects. See D_orca."""
        for page in self._tabs.pages():
            if isinstance(page.widget, OrcaTab) and page.widget.vm.id == vm.id:
                self._tabs.select(page)
                return
        if vm.id not in self._orcas:
            self._orcas[vm.id] = orca.server(self._way(vm))
        tab = OrcaTab(
            vm,
            self._orcas[vm.id],
            self._way(vm),
            self._apps_of(vm),
            Pairing(vm, self._state_path),
            partial(self._profile_of, vm),
            lambda missing: self._unsandboxed(vm, missing),
            lambda advice: self._advise(vm, "Orca", advice),
            self._zoom,
        )
        page = Page(
            tab,
            tab.tab_title,
            tooltip=tab.tab_tooltip,
            icon=tab.tab_icon,
            group=Group.of(vm.id, ""),
            rank=TERMINAL_RANK,
        )
        self._tabs.add(page)
        self._paint(vm)
        self._tabs.select(page)

    def _left_terminal(self) -> None:
        """Another tab is shown. On Projects, asks the VMs for the sessions made elsewhere, see
        `_found`; and from a terminal to Projects, asks the terminal's VM whether it has Orca by
        now, as the user installs it in a terminal: its row then has the button."""
        left, self._terminal_left = self._terminal_left, None
        shown = self._tabs.selected()
        if shown is None:
            return
        if isinstance(shown.widget, TerminalTab):
            self._terminal_left = shown.widget.vm.id
        elif shown.widget is self._projects:
            self._projects.look_for_sessions()
            if left is not None:
                self._projects.look_for_orca(left)

    def _paint(self, vm: VM) -> None:
        """Gives the VM's groups of tabs its colour, and its folders' pills in Projects."""
        self._projects.paint(vm)
        for page in self._tabs.pages():
            if isinstance(page.group, Group) and page.group.vm == vm.id:
                page.colour = self._colours.of(vm)
                if isinstance(page.widget, FilesTab):
                    page.widget.paint(page.colour)
                self._tabs.retab(page)

    def _port(self, vm: VM) -> tuple[int, str | None]:
        """The VM's port, as it got it the first time, see local_port; and if it can't be kept,
        why."""
        given: dict[str, int] = {}
        try:
            given = state.read(self._state_path).ports
            if vm.id not in given:
                given[vm.id] = local_port(vm, given.values())
                state.update(self._state_path, lambda saved: replace(saved, ports=given))
            return given[vm.id], None
        except (StateError, OSError) as e:
            problem = (
                f"Horda can't keep the port of {vm.label}, so its page may lose its layout: {e}"
            )
            return given.get(vm.id) or local_port(vm, given.values()), problem

    def _open_terminal(self, program: Program | None = None) -> None:
        """In the VM and the folder of the tab that is shown, in its group right after that tab,
        whatever folder the terminal starts in; from a terminal, where its shell is now. From
        Projects, at the row that has the focus, see ProjectsTab.chosen, but a program only at a
        folder's: at a VM's it would be in the home folder. With a `program`, lazygit or Claude
        Code runs there rather than a shell.
        """
        shown = self._tabs.selected()
        tab = None if shown is None else shown.widget
        if tab is self._projects:
            chosen = self._chosen
            if chosen is not None and (program is None or chosen[1]):
                self._open_terminal_in(*chosen, program)
                self._remember(*chosen)
            return
        if shown is None or not isinstance(shown.group, Group):
            return
        place = _place(shown.widget)
        if place is None:
            return
        vm, folder, follow = place
        made = self._make_terminal(
            vm, folder, follow=follow, program=program, group=shown.group.folder
        )
        if made is not None:
            self._tabs.select(self._add_terminal(made, shown.group, after=shown))

    def _make_terminal(
        self,
        vm: VM,
        folder: str,
        *,
        follow: str | None = None,
        listed: Session | None = None,
        program: Program | None = None,
        group: str = "",
    ) -> TerminalTab | None:
        """A terminal's tab, see TerminalTab, for `_add_terminal`. None if qtermwidget can't draw it
        here, and a toast says why."""
        way, apps = self._way(vm), self._apps_of(vm)
        try:
            terminal = TerminalTab(
                vm, folder, way, apps, follow, listed, program, group=group, keeper=self._kept.by
            )
        except RuntimeError as e:
            self._toasts.say(f"No terminal in {vm.label}: {e}", 0)
            return None
        self._had_tabs.add((vm.id, terminal.key))
        return terminal

    def _remember(self, vm: VM, folder: str) -> None:
        """A folder opened from its row in Projects is a recent one, however it was opened; a VM's
        home folder is none."""
        if folder:
            self._projects.remember(Folder(vm, folder))

    def _open_terminal_in(self, vm: VM, folder: str, program: Program | None = None) -> None:
        """From Projects: last in the folder's group, or the VM's own for its home folder. The tab
        starts a VM that is off; not in one that is paused or shuts down."""
        if vm.state is State.OTHER:
            self._toasts.say(f"No terminal in {vm.label}: it is {vm.state.value}")
            return
        group = Group.of(vm.id, folder)
        made = self._make_terminal(vm, folder, program=program, group=group.folder)
        if made is not None:
            self._tabs.select(self._add_terminal(made, group))

    def _open_lazygit(self) -> None:
        """Alt+T's G alone: no key of its own, see D_lazygit."""
        self._open_terminal(Program.LAZYGIT)

    def _open_claude(self) -> None:
        """Alt+T's C alone, another each time: no key of its own, see D_claude."""
        self._open_terminal(Program.CLAUDE)

    def _open_files(self) -> None:
        """Alt+T's F alone: the client machine's files beside the VM's, in the folder where a
        terminal would open, right after the tab that is shown; or from Projects, where a VM's row
        gives its home folder. A question in the middle of a copy marks its tab as a terminal's bell
        does, see `_rang`. See D_files_tab."""
        shown = self._tabs.selected()
        if shown is None:
            return
        follow, after = None, None
        if shown.widget is self._projects:
            chosen = self._chosen
            if chosen is None:
                return
            vm, folder = chosen
            if vm.state is not State.RUNNING:
                self._toasts.say(f"No files of {vm.label}: it is {vm.state.value}")
                return
            group = Group.of(vm.id, folder)
        else:
            place = _place(shown.widget)
            if place is None or not isinstance(shown.group, Group):
                return
            (vm, folder, follow), group, after = place, shown.group, shown
        tab = FilesTab(vm, folder, self._way(vm), self._state_path, follow)
        tab.zoom(self._zoom)
        page = Page(
            tab,
            tab.tab_title,
            tooltip=tab.tab_tooltip,
            icon=tab.tab_icon,
            closing=tab.end,
            group=group,
            rank=TERMINAL_RANK,
        )
        tab.asks.connect(lambda title: self._rang(page, title))
        self._tabs.add(page, after)
        self._paint(vm)
        self._tabs.select(page)

    def _open_worktree(self) -> None:
        """Alt+T's W alone: asks which worktree of the project, there or new, and opens it in a
        group of its own, as a project, see `_open_project`. The project is the one of the group
        that is shown, wherever a terminal's shell went; or from Projects, the one of the row that
        has the focus. See D_worktrees."""
        place = self._worktrees_of()
        if place is None:
            return
        vm, folder = place
        if vm.state is not State.RUNNING:
            self._toasts.say(f"No worktrees of {vm.label}: it is {vm.state.value}")
            return

        def picked(worktree: Worktree) -> None:
            opened = Folder(vm, worktree.folder)
            self._open_project(opened)
            self._projects.remember(opened)

        dialog = PickWorktree(self._way(vm), folder, self)
        dialog.picked.connect(picked)
        dialog.open()

    def _worktrees_of(self) -> tuple[VM, str] | None:
        """The folder whose worktrees W lists, below the VM's home folder; None for the home folder
        itself, as a VM's own group has, and where Projects has no row with the focus."""
        shown = self._tabs.selected()
        if shown is None:
            return None
        if shown.widget is self._projects:
            chosen = self._chosen
            return chosen if chosen is not None and chosen[1] else None
        tab = _vm_tab(shown.widget)
        if tab is None or not isinstance(shown.group, Group) or shown.group.own:
            return None
        # The tab may have its VM from when it was off; it answers, or the dialog says why not.
        return replace(tab.vm, state=State.RUNNING), shown.group.folder

    def _delete_worktree(self) -> None:
        """Alt+T's D alone: once the user confirmed, closes every tab of the worktree's group,
        whatever runs there, and then deletes the worktree. See D_worktrees."""
        shown = self._tabs.selected()
        tab = None if shown is None else _vm_tab(shown.widget)
        if shown is None or tab is None or not isinstance(shown.group, Group):
            return
        group, vm = shown.group, tab.vm
        worktree = worktrees.at(group.folder)
        if worktree is None:
            return
        pages = self._tabs.pages_of(group)
        terminals = [page.widget for page in pages if isinstance(page.widget, TerminalTab)]
        dialog = DeleteWorktree(self._way(vm), worktree, len(pages), terminals, self)
        dialog.confirmed.connect(partial(self._delete_now, vm, worktree))
        dialog.open()

    def _offer_to_delete(self, page: Page) -> None:
        """The user closed the last tab of a group, this page: if the group is a worktree's, asks
        whether to delete that too, once the VM said that it is there and not locked. Else, or if
        the VM doesn't answer, says nothing, as the user asked for nothing; nor if they went on
        meanwhile, to a menu, a dialog or a new tab of the worktree. See D_worktrees."""
        tab, group = _vm_tab(page.widget), page.group
        if not self._watching or tab is None or not isinstance(group, Group):
            return
        worktree = worktrees.at(group.folder)
        if worktree is None:
            return
        vm = tab.vm
        dialog = DeleteWorktree(self._way(vm), worktree, 0, [], self)

        def looked(there: bool) -> None:
            busy = self._menu is not None or QApplication.activeModalWidget() is not None
            if there and self._watching and not busy and not self._tabs.pages_of(group):
                dialog.open()
            else:
                dialog.deleteLater()

        dialog.looked.connect(looked)
        dialog.confirmed.connect(partial(self._delete_now, vm, worktree))

    def _delete_now(self, vm: VM, worktree: Worktree, force: bool) -> None:
        """The tabs first: git would delete the folder under what runs in them."""
        group = Group(vm.id, worktree.folder)
        pages = self._tabs.pages_of(group)
        sessions = [page.widget.session for page in pages if isinstance(page.widget, TerminalTab)]
        self._tabs.close_group(group)
        self._projects.forget(Folder(vm, worktree.folder))
        name = f"the worktree {worktree.name} of {worktree.project_name}"

        def deleted(answer: process.Answer) -> None:
            if not shiboken6.isValid(self):
                return
            if answer.error is not None:
                self._toasts.say(f"Horda couldn't delete {name} in {vm.label}: {answer.error}", 0)
            elif answer.output.startswith(b"kept"):
                branch = worktree.branch
                said = f"Deleted {name}. Its branch {branch} stays, as git finds it isn't merged"
                self._toasts.say(said)

        removing = worktrees.remove_command(worktree, sessions, force, self._kept.by)
        self._way(vm).ask_sh(removing, deleted)

    def _open_code(self) -> None:
        """From a terminal or the files, shows its group's code-server, as after its tab was closed,
        and opens it if the group has none, see `_code_beside`. From Projects, the code-server of
        the folder whose row has the focus."""
        shown = self._tabs.selected()
        if shown is None:
            return
        if shown.widget is self._projects:
            chosen = self._chosen
            if chosen is not None and chosen[1]:
                self._open(Folder(*chosen))
                self._remember(*chosen)
            return
        if not isinstance(shown.widget, TerminalTab | FilesTab):
            return
        ide = self._code_beside(shown, shown.widget)
        if ide is not None:
            self._tabs.select(ide)

    def _code_beside(self, page: Page, tab: TerminalTab | FilesTab) -> Page | None:
        """The code-server of the group of this tab, the page's, added if the group has none. In a
        VM's own group, the code-server of the folder the terminal started in, or the files show.
        None if that is outside the home, and a toast says so."""
        group = page.group
        assert isinstance(group, Group)
        ide = next((each for each in self._tabs.pages_of(group) if each.rank == IDE_RANK), None)
        if ide is not None:
            return ide
        folder = tab.folder if group.own else group.folder
        if folder.startswith("/"):
            said = f"code-server opens folders in the home of {tab.vm.label} only, not {tab.where}"
            self._toasts.say(said)
            return None
        return self._code_of(Folder(tab.vm, folder))

    def _open_skills(self) -> None:
        """Alt+T's S alone: the folder of skills in the VM of the tab that is shown, or of the row
        that has the focus in Projects, as Projects opens a project; unless the user left the tab
        while the VM was asked which it has, as in `_open_file`. See D_skills."""
        shown = self._tabs.selected()
        if shown is None:
            return
        tab = _vm_tab(shown.widget)
        if tab is not None:
            vm = tab.vm
        elif shown.widget is self._projects and self._chosen is not None:
            vm = self._chosen[0]
            if vm.state is not State.RUNNING:
                self._toasts.say(f"No skills of {vm.label}: it is {vm.state.value}")
                return
        else:
            return

        def answered(answer: process.Answer) -> None:
            if not shiboken6.isValid(self):
                return
            if answer.error is not None:
                said = f"Horda couldn't look for the skills in {vm.label}: {answer.error}"
                self._toasts.say(said, 0)
                return
            folder = skills.found(answer.output)
            if folder is None:
                looked = " or ".join(f"~/{each}" for each in skills.FOLDERS)
                self._toasts.say(f"No skills in {vm.label}: it has no {looked}")
            elif self._tabs.selected() is shown:
                self._open_project(Folder(vm, folder))

        self._way(vm).ask_sh(skills.FIND_COMMAND, answered)

    def _open_file(self, page: Page, terminal: TerminalTab, file: File) -> None:
        """A file whose path was clicked in the terminal, this page's: in the code-server of its
        group, which is then shown, unless the user left the terminal while the VM was asked for
        the file: a tab that came by itself would take the keys typed in another. See
        D_open_paths."""
        ide = self._code_beside(page, terminal)
        if ide is None:
            return
        assert isinstance(ide.widget, CodeTab)
        ide.widget.open_file(file)
        if self._tabs.selected() is page:
            self._tabs.select(ide)

    def _close_shown(self) -> None:
        """As its close button does: a terminal asks first if something other than its shell runs.
        Never Projects."""
        shown = self._tabs.selected()
        if shown is not None:
            self._tabs.close_page(shown)

    def _close_group(self) -> None:
        """Every tab of the group that is shown, as each one's close button does."""
        shown = self._tabs.selected()
        if shown is not None and not shown.pinned:
            for page in self._tabs.pages_of(shown.group):
                self._tabs.close_page(page)

    def _show_menu(self) -> None:
        """Beside the tab that is shown, what can be done there, each with its keys, so that the
        menu reminds of them; which keys and why: D_keys. What the tab has nothing to do it to is
        greyed out, so that each action keeps its place."""
        shown = self._tabs.selected()
        if shown is None:
            return
        in_vm = _vm_tab(shown.widget) is not None
        no_ide = isinstance(shown.widget, TerminalTab | FilesTab)
        chosen = self._chosen = self._projects.chosen() if shown.widget is self._projects else None
        at_row, at_folder = chosen is not None, chosen is not None and bool(chosen[1])
        in_project = self._worktrees_of() is not None
        in_worktree = in_vm and isinstance(shown.group, Group) and worktrees.at(shown.group.folder)
        actions = [
            Action("New Terminal", self._open_terminal if in_vm or at_row else None, "T"),
            Action("Open in code-server", self._open_code if no_ide or at_folder else None, "I"),
            Action("Open in lazygit", self._open_lazygit if in_vm else None, "G"),
            Action("Open in Claude Code", self._open_claude if in_vm or at_folder else None, "C"),
            Action("Open in Files", self._open_files if in_vm or at_row else None, "F"),
            Action("Open Worktree…", self._open_worktree if in_project else None, "W"),
            Action("Open Skills", self._open_skills if in_vm or at_row else None, "S"),
            Action("Close Tab", self._close_shown if in_vm else None, tab_keys.CLOSE),
            Action("Close Project", self._close_group if in_vm else None, "P"),
            Action("Delete Worktree…", self._delete_worktree if in_worktree else None, "D"),
            Action("Go to Projects", self._show_projects if in_vm else None, tab_keys.PROJECTS),
            Action("Preferences", self._show_preferences, ","),
            Action(self._tree.toggles, self._toggle_tabs, tab_keys.COLLAPSE),
        ]
        if isinstance(shown.widget, OrcaTab):
            # Rare, and Orca's alone, so it takes no line, and no other's place, elsewhere.
            actions.append(Action("Pair Orca Again", shown.widget.pair_again, "R"))
        self._menu = ActionMenu(actions, self._from_menu, self._when_keys_back, self)
        self._menu.aboutToHide.connect(self._menu_closed)
        self._tree.pop_up(self._menu, shown)

    def _menu_closed(self) -> None:
        self._menu = None

    def _show_preferences(self) -> None:
        self._preferences = Preferences(
            self._style,
            self._gpu,
            self._tab_keys,
            self._notices,
            self._first_tab,
            self._kept,
            self._releases,
            any(isinstance(page.widget, TerminalTab) for page in self._tabs.pages()),
            self,
        )
        self._preferences.open()

    def _show_about(self) -> None:
        About(self._version, self._releases, self.windowIcon(), self).open()

    def _keeper_changed(self) -> None:
        """Another program keeps the terminals from now on: those that it has in each VM get their
        tabs, also those that had one before: a session goes on whose VM couldn't be reached as its
        tab was closed. None is open, see Preferences."""
        self._had_tabs.clear()
        self._projects.list_sessions()

    def _found(self, vm: VM, sessions: list[Session], problem: str | None) -> None:
        """A tab for each session that had none yet, in the background, the oldest first: in the
        group it was opened in, or else in the group of the folder it started in. Horda asks as it
        starts, and again as the user comes back to it or to Projects, for those that they made
        elsewhere meanwhile, as on a phone (D_terminal_tmux). A folder's group
        that comes back so gets its code-server's tab too, if projects open with it, see
        D_tab_groups, also where no terminal can be made. And if the VM didn't say which sessions
        it has, why."""
        there = {page.group for page in self._tabs.pages()}
        back: list[Group] = []
        drawn = True
        for session in sessions[:MOST_SESSIONS]:
            if (vm.id, session.key) not in self._had_tabs:
                if session.group is None:
                    group = Group.of(vm.id, session.folder)
                else:
                    group = Group.of(vm.id, session.group)
                    if not group.own and group not in there and group not in back:
                        back.append(group)
                if drawn:  # or else the next one wouldn't be either, and one toast is enough
                    terminal = self._make_terminal(vm, session.folder, listed=session)
                    drawn = terminal is not None
                    if terminal is not None:
                        self._add_terminal(terminal, group)
        if self._first_tab.kind is Kind.IDE:
            for group in back:
                self._add_code(Folder(vm, group.folder))
        if len(sessions) > MOST_SESSIONS and vm.id not in self._too_many:
            self._too_many.add(vm.id)
            problem = f"{len(sessions)} sessions, and only the first {MOST_SESSIONS} get a tab"
        if problem is not None:
            self._toasts.say(f"Horda can't show every terminal in {vm.label}: {problem}", 0)

    def _way(self, vm: VM) -> Way:
        return Way(vm, self._ssh_keys)

    def _apps_of(self, vm: VM) -> Apps:
        """The VM's apps, which its tabs open in the normal browser, see D_app_ports."""
        if vm.id not in self._apps:
            self._apps[vm.id] = Apps(self._way(vm))
        return self._apps[vm.id]

    def _restyle(self) -> None:
        for page in self._tabs.pages():
            if isinstance(page.widget, TerminalTab):
                page.widget.set_theme(self._style.theme)
                page.widget.set_font(self._style.font)

    def _add_terminal(self, terminal: TerminalTab, group: Group, after: Page | None = None) -> Page:
        """In `group`, right after `after` if it is of the group, or else last, see TabView.add.
        Its title names the folder it started in, which it keeps, and its icon says it is a
        terminal, lazygit or Claude Code, as its tooltip does too for a session made for a
        program; its subtitle, which its tab shows in place of the title, is the terminal's title,
        see D_terminal_escapes; lazygit's says `lazygit`. A bell rung in it marks its tab
        until it is seen, see `_rang`, and what the program in it says it does shows on its tab,
        see TabView.report; the first terminal whose VM's tmux passes on nothing of it says so in
        a toast, once a run (D_program_status).
        It closes once its session ended, and before that, ends the session, see
        TerminalTab.end."""
        terminal.zoom(self._zoom)
        terminal.set_theme(self._style.theme)
        terminal.set_font(self._style.font)
        vm = terminal.vm
        page = Page(
            terminal,
            terminal.tab_title,
            tooltip=terminal.tab_tooltip,
            icon=terminal.tab_icon,
            closing=terminal.end,
            group=group,
            rank=TERMINAL_RANK,
        )
        terminal.ended.connect(lambda: self._session_ended(page))
        terminal.told.connect(lambda said: self._toasts.say(said, 0))
        terminal.opens.connect(lambda file: self._open_file(page, terminal, file))
        terminal.rang.connect(lambda: self._rang(page, page.subtitle or terminal.name))
        terminal.reported.connect(lambda status: self._reported(page, terminal, status))
        terminal.outdated.connect(lambda: self._say_outdated(vm))
        terminal.fleeting.connect(lambda: self._say_fleeting(vm))

        def titled(title: str) -> None:
            page.subtitle = title
            self._tabs.retab(page)

        if terminal.titles_change:
            terminal.titled.connect(titled)
        self._tabs.add(page, after)
        self._paint(vm)
        if self._preferences is not None and shiboken6.isValid(self._preferences):
            self._preferences.terminal_opened()
        return page

    def _session_ended(self, page: Page) -> None:
        """Its tab closes, as if the user closed it if it is shown, where they ended the session
        most likely. In the background no question may follow: it would take the keys typed in
        another tab."""
        if page is self._tabs.selected():
            self._tabs.close_page(page)
        else:
            self._tabs.drop_page(page)

    def _rang(self, page: Page, title: str) -> None:
        """A bell in a terminal, or a question in the middle of a copy in Files: on its tab until it
        is seen, see TabView.ring; and while the window doesn't have the focus, in a desktop
        notification too, of this title, with the tab's tooltip under it on one line, until it has
        the focus again. See D_bell_notices."""
        self._tabs.ring(page)
        if not self._focused():
            where = page.tooltip.replace("\n", " · ")
            self._notices.send(page, title, where, partial(self._show_rung, page))

    def _show_rung(self, page: Page, token: str) -> None:
        """A click on the notification of a tab's bell: the tab, if it is still there, in front."""
        self._tabs.select(page)
        self.come_forward(token)

    def _focus_came(self, window: QWindow | None) -> None:
        """Another window has the focus, or none: the tabs fade unless this one has it, and
        the bells' notifications are taken back once it has, as its tabs show the bells. After a
        while elsewhere, asks the VMs for the sessions made meanwhile, see `_found`."""
        if not self._watching:
            return
        focused = self._focused()
        self._tree.mark_focused(focused)
        if focused:
            self._notices.withdraw()
            since, self._unfocused_at = self._unfocused_at, None
            if since is not None and time.monotonic() - since > AWAY_SECONDS:
                self._projects.look_for_sessions()
        elif self._unfocused_at is None:
            self._unfocused_at = time.monotonic()

    def _focused(self) -> bool:
        """Whether the window, or a dialog or menu of it, has the focus, as for TabView a page is
        seen only then."""
        handle = self.windowHandle()
        return handle is not None and handle.isActive()

    def _say_unnoticed(self, problem: str) -> None:
        """Why a bell showed no notification: once a run, as every bell would say it again."""
        if not self._said_unnoticed:
            self._said_unnoticed = True
            said = f"Horda can't show a desktop notification of a bell: {problem}"
            self._toasts.say(said, 0)

    def _reported(self, page: Page, terminal: TerminalTab, status: Status | None) -> None:
        """What the program in a terminal says it does: on its tab, and Claude Code's icon while it
        says it is Claude Code (D_claude)."""
        icon = terminal.tab_icon
        if icon is not page.icon:
            page.icon = icon
            self._tabs.retab(page)
        self._tabs.report(page, status)

    def _say_outdated(self, vm: VM) -> None:
        """That the VM's tmux passes on nothing of what a program says it does: once a run, as a
        VM's tmux stays as it is for months (D_program_status)."""
        if not self._said_outdated:
            self._said_outdated = True
            said = (
                f"tmux in {vm.label} is older than 3.9, so the tabs can't show whether an agent"
                " works or waits: upgrade tmux to get live updates"
            )
            self._toasts.say(said, OUTDATED_SECONDS)

    def _say_fleeting(self, vm: VM) -> None:
        """That the VM's terminals won't outlive Horda, which is what they are kept for: once a run
        for each VM, until the user closes it, as what runs there would be lost."""
        if vm.id not in self._said_fleeting:
            self._said_fleeting.add(vm.id)
            said = (
                f"The terminals in {vm.label} end soon after Horda does, with all that runs in"
                " them. To let them go on, run this there once: sudo loginctl enable-linger $USER"
            )
            self._toasts.say(said, 0)

    def _from_menu(self, event: QKeyEvent) -> Run | None:
        """What a key of Horda's does once the menu closed: what it does elsewhere, but the menu's
        own key only closes the menu, where T opens no terminal."""
        run = self._keys(event)
        return (lambda: None) if run == self._show_menu else run

    def _keys(self, event: QKeyEvent) -> Run | None:
        """What a key of Horda's does; None for any other key. Which keys and why: D_keys.

        Alt+1 to Alt+9 show the tab of that digit, the first to the ninth after Projects,
        Alt+0 and Alt+Home show Projects, Alt+Left and Alt+Right the tab before or after, or
        Ctrl+Shift+Tab and Ctrl+Tab if the preferences say so; Alt+T opens the menu, where T opens
        a terminal and I the group's code-server, Ctrl+Alt+W closes the tab, and Alt+Q collapses the
        tabs or expands them.
        """
        press = Press(event.key(), event.modifiers(), event.nativeScanCode())
        taken = tab_keys.taken(press, self._tab_keys.ctrl_tab)
        if isinstance(taken, int):
            return self._show_projects if taken == 0 else lambda: self._show_tab(taken)
        if taken is not None:
            return {
                Do.BEFORE: self._tabs.select_previous,
                Do.AFTER: self._tabs.select_next,
                Do.MENU: self._show_menu,
                Do.CLOSE: self._close_shown,
                Do.COLLAPSE: self._toggle_tabs,
            }[taken]
        if event.modifiers() & HELD & ~SHIFT == CTRL:
            keypad = bool(event.modifiers() & Qt.KeyboardModifier.KeypadModifier)
            return self._zoom_keys(Qt.Key(event.key()), press.scan_code, keypad)
        return None

    def _show_tab(self, place: int) -> None:
        """The tab at this place, Projects at 0, as its digit says; nothing if there is none."""
        pages = self._tabs.pages()
        if place < len(pages):
            self._tabs.select(pages[place])

    def _show_projects(self) -> None:
        """With the focus in the search, as Projects is gone to for finding a folder."""
        self._tabs.select(self._tabs.pages()[0])
        self._projects.focus_search()

    def _go_to(self, group: Hashable) -> None:
        """Shows the group's first tab; from one of its tabs, the next, and from its last the
        first again. What a click on its label does."""
        pages = self._tabs.pages_of(group)
        if not pages:
            return
        shown = self._tabs.selected()
        place = pages.index(shown) + 1 if shown in pages else 0
        self._tabs.select(pages[place % len(pages)])

    def _arrange(self, groups: list[Hashable]) -> list[Hashable]:
        """The groups' order, see tab_groups.arranged."""
        found = [group for group in groups if isinstance(group, Group)]
        holders = {}
        for group in found:
            holder = self._holder(group)
            if holder is not None:
                holders[group] = holder
        return list(arranged(found, holders))

    def _holder(self, group: Group) -> Group | None:
        """The project that the group's folder is inside, as the VM listed it; a worktree's by its
        path alone, also before the VM listed anything. None if there is none."""
        if group.own:
            return None
        listed = self._projects.holder(group.vm, group.folder)
        if listed is not None:
            return Group(group.vm, listed)
        worktree = worktrees.at(group.folder)
        return None if worktree is None else Group(group.vm, worktree.project)

    def _describe(self, group: Hashable) -> Label:
        """What the group's label says: the folder's name; for a folder inside a project, the
        project's name and the folder's under it; for a VM's own group, the VM's."""
        assert isinstance(group, Group)
        if group.own:
            pages = self._tabs.pages_of(group)
            tab = _vm_tab(pages[0].widget) if pages else None
            return Label(tab.vm.label if tab is not None else "", vm=True)
        holder = self._holder(group)
        return Label(group.name) if holder is None else Label(holder.name, under=group.name)

    def _zoom_keys(self, key: Qt.Key, place: int, keypad: bool) -> Run | None:
        """Ctrl+= or Ctrl++ zooms every page and terminal in, Ctrl+- out, and Ctrl+0 back to 100 %.

        Shift or not, by what the key types, as browsers do: `+` needs Shift on a US keyboard and
        `=` on a German one. But 0 by the key's place, as on a French keyboard it types `à`.
        """
        if key in ZOOM_IN:
            level = next((step for step in ZOOMS if step > self._zoom), self._zoom)
        elif key in ZOOM_OUT:
            level = next((step for step in reversed(ZOOMS) if step < self._zoom), self._zoom)
        elif place == tab_keys.DIGITS[-1] or (keypad and key == Qt.Key.Key_0):
            level = 1.0
        else:
            return None
        return lambda: self._zoom_pages(level)

    def _zoom_pages(self, level: float) -> None:
        """One zoom for all pages and terminals, as for tired eyes all are too small; one per VM
        could come later. Says how far, as browsers do, and if it can't be kept, why."""
        self._zoom = level
        for page in self._tabs.pages():
            tab = _vm_tab(page.widget)
            if tab is not None:
                tab.zoom(level)
        said, seconds = f"Zoom {round(level * 100)} %", 2
        try:
            state.update(self._state_path, lambda saved: replace(saved, zoom=level))
        except (StateError, OSError) as e:
            said, seconds = f"{said}, gone once Horda ends: {e}", 0
        self._say_instead(said, seconds)

    def _toggle_tabs(self) -> None:
        """Collapses the tabs to the strip, or expands them, and the next start has them so. The
        focus stays where it is. If it can't be kept, says why. See D_tab_tree."""
        collapsed = not self._tree.collapsed
        self._tree.fold(collapsed)
        try:
            state.update(self._state_path, lambda saved: replace(saved, tabs_collapsed=collapsed))
        except (StateError, OSError) as e:
            now = "collapsed" if collapsed else "expanded"
            self._say_instead(f"The tabs are {now} only until Horda ends: {e}", 0)

    def _keep_width(self, width: int) -> None:
        """The user dragged the tabs' edge: the next start has them so wide."""
        try:
            state.update(self._state_path, lambda saved: replace(saved, tabs_width=width))
        except (StateError, OSError) as e:
            self._say_instead(f"The tabs are this wide only until Horda ends: {e}", 0)

    def _say_instead(self, said: str, seconds: int) -> None:
        """At once, instead of the toast that this said before, which would otherwise stay: for
        what a key does again and again."""
        if self._toast is not None and shiboken6.isValid(self._toast):
            self._toast.dismiss()
        self._toast = self._toasts.say(said, seconds)


def _vm_tab(widget: QWidget) -> VmTab | None:
    """The page as a tab of a VM; None for the projects."""
    return widget if isinstance(widget, CodeTab | TerminalTab | FilesTab | OrcaTab) else None


def _place(widget: QWidget) -> tuple[VM, str, str | None] | None:
    """Where a tab opened from this one starts: the VM, the folder there, as a TerminalTab has it,
    and the mark of the shell whose folder it is rather, if any, see D_terminal_folder. None for
    the projects."""
    if isinstance(widget, CodeTab):
        return widget.vm, widget.shown_folder(), None
    if isinstance(widget, TerminalTab):
        return widget.vm, widget.folder, widget.mark
    if isinstance(widget, FilesTab):
        return widget.vm, widget.folder, None
    if isinstance(widget, OrcaTab):
        return widget.vm, "", None
    return None


def _status_page(title: str, description: str) -> QWidget:
    """What is wrong, in the middle, plain text."""
    page = QWidget()
    lines = QVBoxLayout(page)
    lines.addStretch(1)
    for shown in (heading(title), label(description, wrap=True)):
        shown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lines.addWidget(shown)
    lines.addStretch(1)
    return page
