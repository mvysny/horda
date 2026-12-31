"""The Orca of a VM, in Qt WebEngine."""

import logging
from collections.abc import Callable
from functools import cache, partial

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWebEngineCore import QWebEngineLoadingInfo, QWebEngineProfile
from PySide6.QtWidgets import QVBoxLayout, QWidget

from horda import links, orca, process, ssh
from horda.apps import Apps, browse
from horda.hosts import VM
from horda.orca import Pairing, Where
from horda.sandbox import Problem
from horda.server import Server
from horda.state import StateError
from horda.ui.server_page import ServerPage, VmPage
from horda.ui.tint import symbolic
from horda.way import Way


@cache
def orca_icon() -> QIcon:
    """Adwaita's web browser, a globe, among its legacy icons, as Orca's page is a site of its own
    with all of a VM's projects; in the colour of the window's text, see `close_icon`."""
    return symbolic(QIcon.fromTheme("web-browser-symbolic").pixmap(32, 32))


class OrcaTab(QWidget):
    """Orca's page, paired. Until there is one, and if it goes away, the reason: see ServerPage,
    which has the page. One for each VM, as Orca shows all of a VM's projects.

    The first time at a port, Horda asks Orca for a link that pairs the page; the page takes the
    secret out of its address and is a device of Orca's from then on, so later its plain address
    does. See D_orca.

    A link in it opens in the normal browser; one to an app at the VM's own localhost, at a port
    forwarded to the app, see D_app_ports.
    """

    def __init__(
        self,
        vm: VM,
        server: Server[Where],
        way: Way,
        apps: Apps,
        pairing: Pairing,
        profile: Callable[[], QWebEngineProfile],
        on_unsandboxed: Callable[[Problem], None],
        on_advice: Callable[[str], None],
        zoom: float,
    ) -> None:
        """`on_advice` gets what the user should change in how Orca runs, if anything, each time
        the tab connects, see orca.advice_for. `apps` are the VM's, which the tab holds while it is
        open. For `profile` and `on_unsandboxed`, see ServerPage."""
        super().__init__()
        self._server = server
        self._way = way
        self._apps = apps
        self._let_go = apps.hold()
        self._pairing = pairing
        self._anew = False
        """The user wants the page paired again, and it isn't yet."""
        self._on_advice = on_advice
        self._shown = ServerPage(
            vm,
            server,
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
    def vm(self) -> VM:
        """As it was when the tab opened, but running once the tab started it."""
        return self._shown.vm

    @property
    def tab_title(self) -> str:
        return "Orca"

    @property
    def tab_tooltip(self) -> str:
        return f"{self.vm.label}\nOrca"

    @property
    def tab_icon(self) -> QIcon:
        return orca_icon()

    def zoom(self, level: float) -> None:
        """Zooms the page, 1 for 100 %."""
        self._shown.zoom(level)

    def warn(self, problem: str) -> None:
        """Says something above the page until the user closes it."""
        self._shown.warn(problem)

    def pair_again(self) -> None:
        """With a new link, as for an Orca that lets the page in no more. Nothing while there is
        no connection: the next one says why."""
        if self._server.connected and self._shown.wanted:
            self._anew = True
            self._load()

    def closeEvent(self, event: QCloseEvent) -> None:
        """The tab or the window was closed."""
        self._shown.end()
        self._let_go()
        event.accept()

    def _load(self) -> None:
        """From where Orca listens now: the user may have set it up anew, or stopped it."""
        self._server.read_settings(self._open_page, strict=True)

    def _open_page(self, settings: Where) -> None:
        if not self._shown.wanted:
            return  # failed meanwhile, or the tab was closed
        advice = orca.advice_for(self.vm, settings)
        if advice is not None:
            self._on_advice(advice)
        try:
            paired = self._pairing.at(self._server.port)
        except StateError as e:
            logging.getLogger(__name__).warning("Orca's page is paired anew: %s", e)
            paired = False
        if paired and not self._anew:
            self._shown.new_page().load(QUrl(f"{self._server.origin}/"))
        else:
            self._ask_for_link()

    def _ask_for_link(self) -> None:
        port = self._server.port
        self._shown.say(f"Asking Orca in {self.vm.label} to let Horda in…")

        def answered(answer: process.Answer) -> None:
            # A connection that came meanwhile may have another port, and asks for its own.
            if not self._shown.wanted or not self._server.connected or port != self._server.port:
                return
            try:
                if answer.error is not None:
                    raise ValueError(answer.error)
                link = orca.parse_link(answer.output)
            except ValueError as e:
                self._shown.fail(f"Orca in {self.vm.label} didn't let Horda in: {e}")
                return
            page = self._shown.new_page()
            page.urlChanged.connect(partial(self._went, page, port))
            page.load(QUrl(f"{self._server.origin}/#{link}"))

        command = ssh.in_sh(orca.link_command(port))
        self._way.ask(command, answered, fine=orca.LINK_STATUSES)

    def _went(self, page: VmPage, port: int, address: QUrl) -> None:
        """The page took its link's secret, and out of its address with it: it is paired."""
        ours = address.toString().startswith(f"{self._server.origin}/")
        if page is not self._shown.page or not ours or address.hasFragment():
            return
        self._anew = False
        try:
            self._pairing.keep(port)
        except (StateError, OSError) as e:
            self.warn(f"Horda can't keep that this page is paired, so it pairs it again: {e}")

    def _explain(self, loading: QWebEngineLoadingInfo) -> str | None:
        return f"Orca in {self.vm.label} doesn't answer.\n{loading.errorString()}"

    def _follow(self, uri: str) -> None:
        """The VM's words, as the page is."""
        app = links.local_app(uri)
        if app is None:
            browse(uri, self.warn)
            return
        scheme, port, rest = app
        self._apps.open(port, rest, self.warn, scheme)
