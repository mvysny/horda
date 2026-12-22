"""A folder, opened in the code-server of its VM, in Qt WebEngine."""

import hashlib
import html
import posixpath
import time
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path

import shiboken6
from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QIcon, QMouseEvent, QShowEvent, QWindow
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

from horda import boxes, opening, process, ssh
from horda.apps import Apps, browse
from horda.boxes import VM, State
from horda.code_server import CodeServer, Settings, advice_for
from horda.folders import Folder
from horda.host import HOST
from horda.master import Master
from horda.opening import File
from horda.sandbox import Problem
from horda.ui.action_menu import written
from horda.ui.banner import Banner
from horda.ui.rows import Button, label
from horda.ui.watch import follow_window

OPEN_SECONDS = 5
"""How long after a key or a click in the tab its page may open a window, see D_links."""

LOOK_SECONDS = 1
"""How long until Horda asks code-server again for a page's window, which it has only some seconds
after the page came."""
MOST_LOOKS = 60
"""How often it asks for it before it gives up."""

ABORTED = -3
"""Chromium's net::ERR_ABORTED: the page went elsewhere first, or the address was a download."""


class CodeTab(QWidget):
    """code-server's page, logged in. Until there is one, and if it goes away, the reason.

    A folder in a VM that is off opens all the same: the tab starts the VM, and says that it boots
    until it answers. At once rather than once the VM answers, as a tab that came by itself later
    would take the keys typed in another one.

    It connects once it is first shown: a tab that comes back with its project's terminals, in the
    background, costs neither a page nor a connection until then, see D_tab_groups.

    The page comes from the VM, so it gets nothing from Horda but the keys pressed in it: no
    downloads, and a link opens in the normal browser, or, to a folder of the VM's own
    code-server, in another tab, see D_links; an app's page that code-server passes on opens at a
    port forwarded to the app, see D_app_ports. It runs only while ssh holds the port, see
    D_code_server_password: each connection gets a page of its own, and the page goes with it.
    """

    def __init__(
        self,
        folder: Folder,
        server: CodeServer,
        master: Master,
        apps: Apps,
        profile: Callable[[], QWebEngineProfile],
        on_open: Callable[[Folder], None],
        on_unsandboxed: Callable[[Problem], None],
        on_advice: Callable[[str], None],
        zoom: float,
    ) -> None:
        """`profile` gives the VM's browser_profile, the same each time; it isn't asked until the
        tab is shown, as the first of a run starts Chromium, which takes a quarter of a second.
        `on_open` gets a folder of the same VM that the page opened, as a window of its own.
        `on_unsandboxed` gets what the process of the tab's first page lacks of Chromium's
        sandbox, if anything, see horda.sandbox. `on_advice` gets what the user should change in
        code-server's settings, if anything, each time the tab logs in, see
        code_server.advice_for. `apps` are the VM's, which the tab holds while it is open. `master`
        is the connection that the VM's terminals share, over which the tab tells code-server to
        open a file, see `open_file`."""
        super().__init__()
        self.folder = folder
        self._server = server
        self._master = master
        self._apps = apps
        self._let_go = apps.hold()
        self._profile = profile
        self._on_open = on_open
        self._on_unsandboxed = on_unsandboxed
        self._on_advice = on_advice
        self._looked_into = False
        """Whether the tab looked into the process of a page of its, see horda.sandbox."""
        self._zoom = zoom
        self._loaded = False
        self._ended = False
        self._seen = False
        """Whether the tab was shown yet, and so connects."""
        self._stop: Callable[[], None] | None = None
        self._starting = folder.vm.state is State.OFF
        """The VM is off, and the tab has yet to start it."""
        self._booting = False
        """The tab started the VM, which hasn't answered since."""
        self._web: QWebEngineView | None = None
        self._page: _Page | None = None
        """The page of this connection; None while there is none."""
        self._files: list[File] = []
        """The files that the page has yet to open, see `open_file`."""
        self._before: str | None = None
        """The window that code-server had for the folder before the page came, if Horda looked:
        one whose page is gone, or another browser's."""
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

        self._say(f"Connecting to {folder.vm.label}…")
        self._may_open_until = 0.0
        """Until when the page may open a window, by time.monotonic(); see _new_window."""
        self._watched: QWindow | None = None
        """The window whose keys and clicks the tab watches, once it is in one."""

    @property
    def vm(self) -> VM:
        """The folder's VM, as it was when the tab opened, but running once the tab started it: a
        terminal opened from here then doesn't start it again."""
        return self.folder.vm

    @property
    def tab_title(self) -> str:
        """What the tab's tab says: the group's label names the folder."""
        return "IDE"

    @property
    def tab_tooltip(self) -> str:
        """The VM and the folder, as the tab's tooltip says them."""
        return f"{self.folder.vm.label} · ~/{self.folder.path}"

    @property
    def tab_icon(self) -> QIcon | None:
        """None: its tab says IDE."""
        return None

    def shows(self, folder: Folder) -> bool:
        """Whether this is the folder's tab, also if its VM was off when the tab opened."""
        return (self.folder.vm.id, self.folder.path) == (folder.vm.id, folder.path)

    def shown_folder(self) -> str:
        """The folder the page shows, as a TerminalTab's `folder`. code-server goes to the address
        of another folder when the user opens one; until the page is there, the tab's own. From
        the VM, as the page is."""
        address = "" if self._page is None else self._page.url().toString()
        shown = self._server.folder_at(address)
        return self.folder.path if shown is None else shown

    def open_file(self, file: File) -> None:
        """Opens a file of the VM, its path from the root, in the page as it is, by telling its
        window of code-server, see horda.opening; once the page is there, if it isn't yet, such as
        in a tab that was never shown. What goes wrong is said above the page."""
        self._files.append(file)
        if self._page is not None:
            self._hand_over(self._page)

    def _hand_over(self, page: "_Page", looks: int = MOST_LOOKS) -> None:
        """Tells the page's window to open `_files`, once code-server has that window: it comes
        some seconds after the page, and `_before` isn't it."""

        def found(window: str | None) -> None:
            if page is not self._page or not self._files:
                return  # with the next page, or done already
            if window is not None and window != self._before:
                files, self._files = self._files, []
                names = ", ".join(map(str, files))
                opening.open_files(self._master, window, files, partial(self._not_opened, names))
            elif looks > 1:
                again = partial(self._hand_over, page, looks - 1)
                QTimer.singleShot(LOOK_SECONDS * 1000, self, again)
            else:
                failed("it has no window for this page")

        def failed(problem: str) -> None:
            if page is self._page and self._files:
                names = ", ".join(map(str, self._files))
                self._files = []
                self._not_opened(names, problem)

        if page is self._page and self._files:
            self._find_window(found, failed)

    def _not_opened(self, names: str, problem: str) -> None:
        self.warn(f"code-server in {self.folder.vm.label} didn't open {names}: {problem}")

    def _find_window(
        self, found: Callable[[str | None], None], failed: Callable[[str], None]
    ) -> None:
        """The window that code-server has for the folder that the page shows."""
        settings = self._server.settings
        assert settings is not None  # there since the first connection, and a page needs one
        folder = posixpath.join(settings.home, self.shown_folder()).rstrip("/") or "/"
        opening.find_window(self._master, settings.home, folder, found, failed)

    def zoom(self, level: float) -> None:
        """Zooms the page, 1 for 100 %: text, pictures and layout, as Ctrl+= in a browser."""
        self._zoom = level
        if self._page is not None:
            self._page.setZoomFactor(level)

    def warn(self, problem: str) -> None:
        """Says something above the page until the user closes it; nothing once the tab is
        closed, as an answer may come later."""
        if not self._ended:
            self._banner.say(problem)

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

    def closeEvent(self, event: QCloseEvent) -> None:
        """The tab or the window was closed: the page ends, and with it, unless another tab of the
        VM is open, its ssh."""
        self._ended = True
        if self._watched is not None and shiboken6.isValid(self._watched):
            self._watched.removeEventFilter(self)
        self._watched = None
        if self._stop is not None:
            self._stop()
            self._stop = None
        self._let_go()
        self._loaded = False
        self._end_page()
        event.accept()

    def _listen(self) -> None:
        if self._ended:
            return
        if self._starting:
            self._start_vm()
            return
        self._stop = self._server.listen(self._server_changed)
        self._server_changed()

    def _start_vm(self) -> None:
        vm = self.folder.vm
        self._say(f"Starting {vm.label}…")
        process.ask(ssh.on_box(vm.box, boxes.start_command(vm)), self._started)

    def _started(self, answer: process.Answer) -> None:
        if self._ended:
            return  # the tab was closed meanwhile
        if answer.error is not None:
            self._failed(f"{self.folder.vm.label} didn't start: {answer.error}")
            return
        self._starting = False
        self._booting = True
        self.folder = replace(self.folder, vm=replace(self.folder.vm, state=State.RUNNING))
        self._listen()

    def _end_page(self) -> None:
        """At once: Chromium's network service runs on threads of its own, and a page that is
        only deleted later could still ask a port that another program has now."""
        web, self._web, self._page = self._web, None, None
        if web is not None:
            self._pages.removeWidget(web)
            shiboken6.delete(web)  # and its page with it

    def _page_ended(self, page: "_Page", *_: object) -> None:
        # Horda never ends a page that way: it deletes it.
        if page is self._page:
            self._failed("The page crashed.")

    def _server_changed(self) -> None:
        if self._ended:
            return
        if self._server.connected:
            self._booting = False
            if not self._loaded:
                self._load()
            return
        # Whatever listens on the port now would get the page's requests, and with them its
        # cookie. Ended at once: in a moment, another program may have the port.
        self._loaded = False
        self._end_page()
        if self._booting:
            booting = f"{self.folder.vm.label} is booting up…"
            # Why it doesn't answer yet, as it might never: such as an unknown key.
            if self._server.problem is not None:
                booting += f"\n{self._server.problem}"
            self._say(booting)
        elif self._server.problem is None:  # connecting anew, as code-server listens elsewhere now
            self._say(f"Connecting to {self.folder.vm.label}…")
        else:
            self._say(f"{self.folder.vm.label}: {self._server.problem}\nTrying again…")

    def _try_again(self) -> None:
        """Loads only while ssh holds the port: anything else that listens there would get the
        password. Otherwise the next connection loads."""
        if self._starting:
            self._start_vm()
            return
        self._say(f"Connecting to {self.folder.vm.label}…")
        self._server_changed()

    def _load(self) -> None:
        """Logs in with what config.yaml says now: the user may have changed the password."""
        self._loaded = True
        self._server.read_settings(self._log_in)

    def _log_in(self, settings: Settings) -> None:
        if not self._loaded or self._stop is None or self._ended:
            return  # failed meanwhile, or the tab was closed
        advice = advice_for(self.folder.vm, settings)
        if advice is not None:
            self._on_advice(advice)
        self._before = None
        if not self._files:
            self._open_page(settings)
            return

        def looked(window: str | None) -> None:
            self._before = window
            self._open_page(settings)

        # If it can't be asked, it can't be told either, and then says why.
        self._find_window(looked, lambda _: looked(None))

    def _open_page(self, settings: Settings) -> None:
        if not self._loaded or self._stop is None or self._ended:
            return  # failed meanwhile, or the tab was closed
        page = self._new_page()
        self._hand_over(page)
        origin, query = self._server.origin, self._server.query(self.folder)
        if settings.password is None:
            page.load(QUrl(f"{origin}/{query}"))
            return
        # The login form, filled in and sent: code-server answers with its cookie and the folder.
        action, password = (html.escape(text) for text in (f"/login{query}", settings.password))
        form = (
            f'<form method="post" action="{action}">'
            f'<input type="hidden" name="password" value="{password}"></form>'
            "<script>document.forms[0].submit()</script>"
        )
        page.setHtml(form, QUrl(f"{origin}/"))

    def _new_page(self) -> "_Page":
        """In place of the page of the last connection, if any."""
        self._end_page()
        web = QWebEngineView()
        page = _Page(self._profile(), web, self._new_window, self.warn)
        web.setPage(page)
        settings = page.settings()
        # Every window the page opens comes to _new_window, which decides; see D_links.
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        # Horda says what went wrong itself, and offers to try again.
        settings.setAttribute(QWebEngineSettings.WebAttribute.ErrorPageEnabled, False)
        page.setZoomFactor(self._zoom)
        page.loadingChanged.connect(partial(self._loading, page))
        page.renderProcessTerminated.connect(partial(self._page_ended, page))
        self._web, self._page = web, page
        self._pages.addWidget(web)
        self._pages.setCurrentWidget(web)
        self.setFocusProxy(web)
        # Not in a tab in the background: a hidden page would take the keys typed in another one.
        # The tab takes the focus when it is shown.
        if self.isVisible():
            web.setFocus()
        return page

    def _loading(self, page: "_Page", loading: QWebEngineLoadingInfo) -> None:
        if page is not self._page:
            return
        # Its process is looked into once the first load ended. As it starts, there may be none
        # yet, or one that Chromium had ready and that hasn't turned seccomp's filters on yet; and
        # Qt's signal for it doesn't come. See R_qt_webengine_sandbox.
        pid = page.renderProcessPid()
        started = loading.status() == QWebEngineLoadingInfo.LoadStatus.LoadStartedStatus
        if not self._looked_into and not started and pid > 0:
            self._looked_into = True
            missing = HOST.sandbox_problem(pid)
            if missing is not None:
                self._on_unsandboxed(missing)
        if loading.status() == QWebEngineLoadingInfo.LoadStatus.LoadSucceededStatus:
            page.setZoomFactor(self._zoom)  # Chromium may forget it, going to another address
        if loading.status() != QWebEngineLoadingInfo.LoadStatus.LoadFailedStatus:
            return
        # Broken off by a lost connection, whose own problem is shown instead, without Try again.
        if not self._server.connected:
            return
        # Nor when the page went elsewhere first, or an address turned out to be a download: the
        # page stays, and the profile refused the download and said so. Nor for an answer of
        # code-server's own that says what is wrong, such as 404: the page shows it.
        domain = loading.errorDomain()
        aborted = loading.errorCode() == ABORTED
        if aborted or domain == QWebEngineLoadingInfo.ErrorDomain.HttpStatusCodeDomain:
            return
        settings = self._server.settings
        assert settings is not None
        self._failed(
            f"code-server doesn't answer at {settings.host}:{settings.port} in "
            f"{self.folder.vm.label}. Is its service running?\n{loading.errorString()}"
        )

    def _failed(self, problem: str) -> None:
        self._loaded = False
        self._say(problem)
        self._again.setVisible(True)

    def _say(self, text: str) -> None:
        self._status.setText(text)
        self._again.setVisible(False)
        self._pages.setCurrentWidget(self._waiting)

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
        return _Window(self._profile(), opener, self._follow)

    def _follow(self, uri: str) -> None:
        """A folder of this VM's code-server in a tab of its own, an app's page that it passes on
        in the normal browser at a port forwarded to the app, see D_app_ports; any other address in
        the normal browser as it is, see D_links."""
        app = self._server.app_at(uri)
        if app is not None:
            port, rest = app
            self._apps.open(port, rest, self.warn)
            return
        shown = self._server.folder_at(uri)
        if shown is None:
            browse(uri, self.warn)
        elif shown.startswith("/"):
            vm = self.folder.vm.label
            self.warn(f"code-server opens folders in the home of {vm} only, not {shown}")
        else:
            # It runs, as its code-server answers; the tab may have it from before it started it.
            self._on_open(Folder(replace(self.folder.vm, state=State.RUNNING), shown))


class _Page(QWebEnginePage):
    """code-server's page. A window it opens is what `new_window` gives, if anything; a download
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
    """What the pages of one VM share: cookies, and what code-server keeps in the browser. Kept in
    `folder`, and its cache in `cache`.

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
    if isinstance(page, _Page):
        menu = written(HOST.keys.menu)
        page.warn(f"Horda doesn't download files from a VM. Copy it with Files: {menu}, then F.")
