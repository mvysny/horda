"""A page of a server in a VM, code-server's or Orca's, in Qt WebEngine: what their tabs share."""

import hashlib
import time
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import shiboken6
from PySide6.QtCore import QEvent, QObject, Qt, QUrl
from PySide6.QtGui import QMouseEvent, QShowEvent, QWindow
from PySide6.QtWebEngineCore import (
    QWebEngineDownloadRequest,
    QWebEngineLoadingInfo,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineProfileBuilder,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QStackedWidget, QVBoxLayout, QWidget

from horda import sandbox
from horda.boxes import VM, State
from horda.sandbox import Problem
from horda.server import Server
from horda.tab_keys import MENU
from horda.ui.banner import Banner
from horda.ui.rows import Button, label
from horda.ui.watch import follow_window
from horda.way import Way

OPEN_SECONDS = 5
"""How long after a key or a click in the tab its page may open a window, see D_links."""

ABORTED = -3
"""Chromium's net::ERR_ABORTED: the page went elsewhere first, or the address was a download."""


class ServerPage(QWidget):
    """The page, once the VM runs and its server can be reached. Until then, and if it goes away,
    the reason.

    In a VM that is off, it starts the VM, and says that it boots until the server answers. At once
    rather than once the VM answers, as a tab that came by itself later would take the keys typed in
    another one.

    It connects once it is first shown: a tab that comes back with its project's terminals, in the
    background, costs neither a page nor a connection until then, see D_tab_groups.

    The page comes from the VM, so it gets nothing from Horda but the keys pressed in it: no
    downloads, and what it opens as a window goes to its owner, see D_links. It runs only while ssh
    holds the port, see D_code_server_password: each connection gets a page of its own, and the page
    goes with it.
    """

    def __init__(
        self,
        vm: VM,
        server: Server[Any],
        way: Way,
        profile: Callable[[], QWebEngineProfile],
        on_connected: Callable[[], None],
        on_window: Callable[[str], None],
        explain: Callable[[QWebEngineLoadingInfo], str | None],
        on_unsandboxed: Callable[[Problem], None],
        zoom: float,
    ) -> None:
        """`profile` gives the VM's browser_profile, the same each time; it isn't asked until the
        page is shown, as the first of a run starts Chromium, which takes a quarter of a second.
        `on_connected` is called for each connection, to load its page, see `new_page`: now, or
        later while `wanted`. `on_window` gets the web address of a window that the page opened,
        the VM's words. `explain` says what is wrong if the page didn't load, or None if the page
        shows it. `on_unsandboxed` gets what the process of the first page lacks of Chromium's
        sandbox, if anything, see horda.sandbox."""
        super().__init__()
        self.vm = vm
        """As it was when the tab opened, but running once this started it: a terminal opened from
        here then doesn't start it again."""
        self._server = server
        self._way = way
        self._profile = profile
        self._on_connected = on_connected
        self._on_window = on_window
        self._explain = explain
        self._on_unsandboxed = on_unsandboxed
        self._looked_into = False
        """Whether the process of a page was looked into, see horda.sandbox."""
        self._zoom = zoom
        self._loaded = False
        self._ended = False
        self._seen = False
        """Whether it was shown yet, and so connects."""
        self._stop: Callable[[], None] | None = None
        self._starting = vm.state is State.OFF
        """The VM is off, and has yet to be started from here."""
        self._booting = False
        """The VM was started from here, and hasn't answered since."""
        self._web: QWebEngineView | None = None
        self.page: VmPage | None = None
        """The page of this connection; None while there is none."""
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._banner = Banner()
        # A label of our own, plain text: the VM's words are never markup.
        self._status = label(wrap=True)
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._again = Button("Try again")
        self._again.setVisible(False)
        self._again.clicked.connect(self._try_again)
        waiting = QWidget()
        centre = QVBoxLayout(waiting)
        centre.setContentsMargins(48, 0, 48, 0)
        centre.setSpacing(24)
        centre.addStretch(1)
        centre.addWidget(self._status)
        centre.addWidget(self._again, 0, Qt.AlignmentFlag.AlignHCenter)
        centre.addStretch(1)
        self._waiting = waiting
        self._pages = QStackedWidget()
        self._pages.addWidget(waiting)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        whole.addWidget(self._banner)
        whole.addWidget(self._pages, 1)

        self.say(f"Connecting to {vm.label}…")
        self._may_open_until = 0.0
        """Until when the page may open a window, by time.monotonic(); see _new_window."""
        self._watched: QWindow | None = None
        """The window whose keys and clicks are watched, once this is in one."""

    @property
    def wanted(self) -> bool:
        """Whether a page for this connection is still to be loaded, or was: nothing failed
        meanwhile, and the tab is open."""
        return self._loaded and self._stop is not None and not self._ended

    def zoom(self, level: float) -> None:
        """Zooms the page, 1 for 100 %: text, pictures and layout, as Ctrl+= in a browser."""
        self._zoom = level
        if self.page is not None:
            self.page.setZoomFactor(level)

    def warn(self, problem: str) -> None:
        """Says something above the page until the user closes it; nothing once the tab is
        closed, as an answer may come later."""
        if not self._ended:
            self._banner.say(problem)

    def say(self, text: str) -> None:
        """In place of the page, while there is none."""
        self._status.setText(text)
        self._again.setVisible(False)
        self._pages.setCurrentWidget(self._waiting)

    def fail(self, problem: str) -> None:
        """In place of the page, with a button to try again."""
        self._loaded = False
        self.say(problem)
        self._again.setVisible(True)

    def showEvent(self, event: QShowEvent) -> None:
        """Watches the keys and the clicks of its window, which come there before they come to
        a widget, and go on to the page all the same. The first time, connects."""
        super().showEvent(event)
        if self._ended:
            return
        self._watched = follow_window(self, self, self._watched)
        if not self._seen:
            self._seen = True
            self._listen()
            self._profile()  # Chromium starts while ssh connects

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.KeyPress:
            target = QApplication.focusWidget()
        elif isinstance(event, QMouseEvent) and event.type() == QEvent.Type.MouseButtonPress:
            target = self.window().childAt(event.position().toPoint())
        else:
            return False
        if target is not None and (target is self or self.isAncestorOf(target)):
            self._may_open_until = time.monotonic() + OPEN_SECONDS
        return False  # the page gets the key or the click all the same

    def end(self) -> None:
        """The tab or the window was closed: the page ends, and with it, unless another tab wants
        the server, its ssh."""
        self._ended = True
        if self._watched is not None and shiboken6.isValid(self._watched):
            self._watched.removeEventFilter(self)
        self._watched = None
        if self._stop is not None:
            self._stop()
            self._stop = None
        self._loaded = False
        self._end_page()

    def _listen(self) -> None:
        if self._ended:
            return
        if self._starting:
            self._start_vm()
            return
        self._stop = self._server.listen(self._server_changed)
        self._server_changed()

    def _start_vm(self) -> None:
        self.say(f"Starting {self.vm.label}…")
        self._way.start(self._started)

    def _started(self, problem: str | None) -> None:
        if self._ended:
            return  # the tab was closed meanwhile
        if problem is not None:
            self.fail(f"{self.vm.label} didn't start: {problem}")
            return
        self._starting = False
        self._booting = True
        self.vm = replace(self.vm, state=State.RUNNING)
        self._listen()

    def _end_page(self) -> None:
        """At once: Chromium's network service runs on threads of its own, and a page that is
        only deleted later could still ask a port that another program has now."""
        web, self._web, self.page = self._web, None, None
        if web is not None:
            self._pages.removeWidget(web)
            shiboken6.delete(web)  # and its page with it

    def _page_ended(self, page: "VmPage", *_: object) -> None:
        # Horda never ends a page that way: it deletes it.
        if page is self.page:
            self.fail("The page crashed.")

    def _server_changed(self) -> None:
        if self._ended:
            return
        if self._server.connected:
            self._booting = False
            if not self._loaded:
                self._loaded = True
                self._on_connected()
            return
        # Whatever listens on the port now would get the page's requests, and with them its
        # cookie. Ended at once: in a moment, another program may have the port.
        self._loaded = False
        self._end_page()
        if self._booting:
            booting = f"{self.vm.label} is booting up…"
            # Why it doesn't answer yet, as it might never: such as an unknown key.
            if self._server.problem is not None:
                booting += f"\n{self._server.problem}"
            self.say(booting)
        elif self._server.problem is None:  # connecting anew, as the server listens elsewhere now
            self.say(f"Connecting to {self.vm.label}…")
        else:
            self.say(f"{self.vm.label}: {self._server.problem}\nTrying again…")

    def _try_again(self) -> None:
        """Loads only while ssh holds the port: anything else that listens there would get the
        password. Otherwise the next connection loads."""
        if self._starting:
            self._start_vm()
            return
        self.say(f"Connecting to {self.vm.label}…")
        self._server_changed()

    def new_page(self) -> "VmPage":
        """An empty one, for its owner to load, in place of the last, if any."""
        self._end_page()
        web = QWebEngineView()
        page = VmPage(self._profile(), web, self._new_window, self.warn)
        web.setPage(page)
        settings = page.settings()
        # Every window the page opens comes to _new_window, which decides; see D_links.
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        # Horda says what went wrong itself, and offers to try again.
        settings.setAttribute(QWebEngineSettings.WebAttribute.ErrorPageEnabled, False)
        page.setZoomFactor(self._zoom)
        page.loadingChanged.connect(partial(self._loading, page))
        page.renderProcessTerminated.connect(partial(self._page_ended, page))
        self._web, self.page = web, page
        self._pages.addWidget(web)
        self._pages.setCurrentWidget(web)
        self.setFocusProxy(web)
        # Not in a tab in the background: a hidden page would take the keys typed in another one.
        # The tab takes the focus when it is shown.
        if self.isVisible():
            web.setFocus()
        return page

    def _loading(self, page: "VmPage", loading: QWebEngineLoadingInfo) -> None:
        if page is not self.page:
            return
        # Its process is looked into once the first load ended. As it starts, there may be none
        # yet, or one that Chromium had ready and that hasn't turned seccomp's filters on yet; and
        # Qt's signal for it doesn't come. See R_qt_webengine_sandbox.
        pid = page.renderProcessPid()
        started = loading.status() == QWebEngineLoadingInfo.LoadStatus.LoadStartedStatus
        if not self._looked_into and not started and pid > 0:
            self._looked_into = True
            missing = sandbox.problem(pid)
            if missing is not None:
                self._on_unsandboxed(missing)
        if loading.status() == QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus:
            page.setZoomFactor(self._zoom)  # Chromium may forget it, going to another address
        if loading.status() != QWebEngineLoadingInfo.LoadStatus.LoadFailedStatus:
            return
        # Broken off by a lost connection, whose own problem is shown instead, without Try again.
        # Nor when the page went elsewhere first, or an address turned out to be a download: the
        # page stays, and the profile refused the download and said so.
        if not self._server.connected or loading.errorCode() == ABORTED:
            return
        problem = self._explain(loading)
        if problem is not None:
            self.fail(problem)

    def _new_window(self, opener: QWebEnginePage) -> QWebEnginePage | None:
        """Follows the page's link, once for each key pressed or click in the tab, and only
        shortly after it; see D_links. Chromium itself lets a page open a window only for a key or
        a click in it, see R_qt_webengine.

        VS Code opens an empty window first and gives it the address afterwards, so there has to
        be a window. This one is never shown and loads nothing. Its first web address is followed,
        and then it is gone, as the page could go on giving it addresses.
        """
        if time.monotonic() > self._may_open_until:
            return None  # and the page's window.open() gets null
        self._may_open_until = 0.0
        return _Window(self._profile(), opener, self._on_window)


class VmPage(QWebEnginePage):
    """A server's page. A window it opens is what `new_window` gives, if anything; a download
    is refused, and `warn` says so. The warnings and errors of its console are left to Qt, which
    logs them as they are, see R_qt_webengine; the README says which one is harmless."""

    def __init__(
        self,
        profile: QWebEngineProfile,
        parent: QObject,
        new_window: Callable[[QWebEnginePage], QWebEnginePage | None],
        warn: Callable[[str], None],
    ) -> None:
        super().__init__(profile, parent)
        self._new_window = new_window
        self.warn = warn

    def createWindow(self, type: QWebEnginePage.WebWindowType) -> QWebEnginePage | None:  # type: ignore[override]
        return self._new_window(self)


class _Window(QWebEnginePage):
    """A window that the page opened, never shown: its first web address goes to `follow`, and
    then it is gone. Deleted with the page that opened it, at the latest."""

    def __init__(
        self, profile: QWebEngineProfile, opener: QWebEnginePage, follow: Callable[[str], None]
    ) -> None:
        super().__init__(profile, opener)
        self._follow = follow
        self._done = False

    def acceptNavigationRequest(
        self, url: QUrl | str, type: QWebEnginePage.NavigationType, isMainFrame: bool
    ) -> bool:
        address = QUrl(url)
        if not self._done and address.scheme() in ("http", "https"):
            self._done = True
            self._follow(address.toString())
            # Later, as Chromium is still in the middle of deciding.
            self.deleteLater()
        return False


def browser_profile(folder: Path, cache: Path, parent: QObject) -> QWebEngineProfile:
    """What the pages of one VM share: cookies, and what code-server and Orca keep in the browser.
    Kept in `folder`, and its cache in `cache`.

    Never shared between VMs, or the page of one would be logged in to the other. Delete it only
    once its pages are gone.
    """
    builder = QWebEngineProfileBuilder()
    builder.setPersistentStoragePath(str(folder))
    builder.setCachePath(str(cache))
    # Its name only has to differ from those of the other profiles: the folder is set already.
    name = hashlib.sha256(str(folder).encode()).hexdigest()[:16]
    profile = builder.createProfile(name, parent)
    profile.downloadRequested.connect(_refuse)
    return profile


def _refuse(download: QWebEngineDownloadRequest) -> None:
    """Chromium would put the file into the user's Downloads, at the VM's wish."""
    download.cancel()
    page = download.page()
    if isinstance(page, VmPage):
        page.warn(f"Horda doesn't download files from a VM. Copy it with Files: {MENU}, then F.")
