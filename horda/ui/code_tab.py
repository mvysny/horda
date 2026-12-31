"""A folder, opened in the code-server of its VM, in Qt WebEngine."""

import html
import posixpath
from collections.abc import Callable
from dataclasses import replace
from functools import cache, partial

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEngineProfile
from PySide6.QtWidgets import QVBoxLayout, QWidget

from horda import opening
from horda.apps import Apps, browse
from horda.code_server import CodeServer, Settings, advice_for
from horda.folders import Folder
from horda.hosts import VM, State
from horda.opening import File
from horda.sandbox import Problem
from horda.ui.server_page import ServerPage, VmPage
from horda.ui.tint import symbolic
from horda.way import Way

LOOK_SECONDS = 1
"""How long until Horda asks code-server again for a page's window, which it has only some seconds
after the page came."""
MOST_LOOKS = 60
"""How often it asks for it before it gives up."""


@cache
def code_icon() -> QIcon:
    """Adwaita's text editor, a pencil on a sheet, among its legacy icons, in the colour of the
    window's text, see `close_icon`."""
    return symbolic(QIcon.fromTheme("text-editor-symbolic").pixmap(32, 32))


class CodeTab(QWidget):
    """code-server's page, logged in. Until there is one, and if it goes away, the reason: see
    ServerPage, which has the page.

    A link in it opens in the normal browser, or, to a folder of the VM's own code-server, in
    another tab, see D_links; an app's page that code-server passes on opens at a port forwarded to
    the app, see D_app_ports.
    """

    def __init__(
        self,
        folder: Folder,
        server: CodeServer,
        way: Way,
        apps: Apps,
        profile: Callable[[], QWebEngineProfile],
        on_open: Callable[[Folder], None],
        on_unsandboxed: Callable[[Problem], None],
        on_advice: Callable[[str], None],
        zoom: float,
    ) -> None:
        """`on_open` gets a folder of the same VM that the page opened, as a window of its own.
        `on_advice` gets what the user should change in code-server's settings, if anything, each
        time the tab logs in, see code_server.advice_for. `apps` are the VM's, which the tab holds
        while it is open. By `way` the tab tells code-server to open a file, see `open_file`. For
        `profile` and `on_unsandboxed`, see ServerPage."""
        super().__init__()
        self._folder = folder
        self._server = server
        self._way = way
        self._apps = apps
        self._let_go = apps.hold()
        self._on_open = on_open
        self._on_advice = on_advice
        self._files: list[File] = []
        """The files that the page has yet to open, see `open_file`."""
        self._before: str | None = None
        """The window that code-server had for the folder before the page came, if Horda looked:
        one whose page is gone, or another browser's."""
        self._shown = ServerPage(
            folder.vm,
            server.server,
            way,
            profile,
            self._load,
            self._follow,
            self._explain,
            on_unsandboxed,
            zoom,
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocusProxy(self._shown)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.addWidget(self._shown)

    @property
    def folder(self) -> Folder:
        """Its VM is as `vm` says."""
        return replace(self._folder, vm=self.vm)

    @property
    def vm(self) -> VM:
        """The folder's VM, as it was when the tab opened, but running once the tab started it."""
        return self._shown.vm

    @property
    def tab_title(self) -> str:
        """What the tab's tab says: the group's label names the folder."""
        return "IDE"

    @property
    def tab_tooltip(self) -> str:
        """The VM and the folder, a line each, as the tab's tooltip says them."""
        return f"{self.vm.label}\n~/{self._folder.path}"

    @property
    def tab_icon(self) -> QIcon:
        return code_icon()

    def shows(self, folder: Folder) -> bool:
        """Whether this is the folder's tab, also if its VM was off when the tab opened."""
        return self._folder.key == folder.key

    def shown_folder(self) -> str:
        """The folder the page shows, as a TerminalTab's `folder`. code-server goes to the address
        of another folder when the user opens one; until the page is there, the tab's own. From
        the VM, as the page is."""
        page = self._shown.page
        shown = self._server.folder_at("" if page is None else page.url().toString())
        return self._folder.path if shown is None else shown

    def open_file(self, file: File) -> None:
        """Opens a file of the VM, its path from the root, in the page as it is, by telling its
        window of code-server, see horda.opening; once the page is there, if it isn't yet, such as
        in a tab that was never shown. What goes wrong is said above the page."""
        self._files.append(file)
        if self._shown.page is not None:
            self._hand_over(self._shown.page)

    def _hand_over(self, page: VmPage, looks: int = MOST_LOOKS) -> None:
        """Tells the page's window to open `_files`, once code-server has that window: it comes
        some seconds after the page, and `_before` isn't it."""

        def found(window: str | None) -> None:
            if page is not self._shown.page or not self._files:
                return  # with the next page, or done already
            if window is not None and window != self._before:
                files, self._files = self._files, []
                names = ", ".join(map(str, files))
                opening.open_files(self._way, window, files, partial(self._not_opened, names))
            elif looks > 1:
                again = partial(self._hand_over, page, looks - 1)
                QTimer.singleShot(LOOK_SECONDS * 1000, self, again)
            else:
                failed("it has no window for this page")

        def failed(problem: str) -> None:
            if page is self._shown.page and self._files:
                names = ", ".join(map(str, self._files))
                self._files = []
                self._not_opened(names, problem)

        if page is self._shown.page and self._files:
            self._find_window(found, failed)

    def _not_opened(self, names: str, problem: str) -> None:
        self.warn(f"code-server in {self.vm.label} didn't open {names}: {problem}")

    def _find_window(
        self, found: Callable[[str | None], None], failed: Callable[[str], None]
    ) -> None:
        """The window that code-server has for the folder that the page shows."""
        settings = self._server.settings
        assert settings is not None  # there since the first connection, and a page needs one
        folder = posixpath.join(settings.home, self.shown_folder()).rstrip("/") or "/"
        opening.find_window(self._way, settings.home, folder, found, failed)

    def zoom(self, level: float) -> None:
        """Zooms the page, 1 for 100 %."""
        self._shown.zoom(level)

    def warn(self, problem: str) -> None:
        """Says something above the page until the user closes it."""
        self._shown.warn(problem)

    def closeEvent(self, event: QCloseEvent) -> None:
        """The tab or the window was closed."""
        self._shown.end()
        self._let_go()
        event.accept()

    def _load(self) -> None:
        """Logs in with what config.yaml says now: the user may have changed the password."""
        self._server.server.read_settings(self._log_in)

    def _log_in(self, settings: Settings) -> None:
        if not self._shown.wanted:
            return  # failed meanwhile, or the tab was closed
        advice = advice_for(self.vm, settings)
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
        if not self._shown.wanted:
            return  # failed meanwhile, or the tab was closed
        page = self._shown.new_page()
        self._hand_over(page)
        origin, query = self._server.origin, self._server.query(self._folder)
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

    def _explain(self, loading: QWebEngineLoadingInfo) -> str | None:
        """None for an answer of code-server's own that says what is wrong, such as 404: the page
        shows it."""
        if loading.errorDomain() == QWebEngineLoadingInfo.ErrorDomain.HttpStatusCodeDomain:
            return None
        settings = self._server.settings
        assert settings is not None
        return (
            f"code-server doesn't answer at {settings.host}:{settings.port} in"
            f" {self.vm.label}. Is its service running?\n{loading.errorString()}"
        )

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
            vm = self.vm.label
            self.warn(f"code-server opens folders in the home of {vm} only, not {shown}")
        else:
            # It runs, as its code-server answers; the tab may have it from before it started it.
            self._on_open(Folder(replace(self.vm, state=State.RUNNING), shown))
