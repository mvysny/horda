"""A folder, opened in the code-server of its VM."""

import html
from collections.abc import Callable
from pathlib import Path

from gi.repository import Adw, GLib, Gtk, WebKit

from horda import process
from horda.code_server import CodeServer
from horda.folders import Folder


class CodeTab(Gtk.Box):
    """code-server's page, logged in. Until there is one, and if it goes away, the reason.

    The page comes from the VM, so it gets nothing from Horda but the keys pressed in it: no
    downloads, and a link opens in the normal browser.
    """

    def __init__(self, folder: Folder, server: CodeServer, session: WebKit.NetworkSession) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.folder = folder
        self._server = server
        self._loaded = False
        self._stop: Callable[[], None] | None = None

        self._banner = Adw.Banner(use_markup=False)
        self._banner.connect("button-clicked", lambda banner: banner.set_revealed(False))
        self._web = WebKit.WebView(network_session=session, vexpand=True)
        self._web.connect("load-failed", self._load_failed)
        self._web.connect("web-process-terminated", lambda *_: self._page_ended())
        self._web.connect("create", self._new_window)
        # A label of our own: the description of a StatusPage would read the VM's words as markup.
        self._status = Gtk.Label(wrap=True, selectable=True, justify=Gtk.Justification.CENTER)
        self._again = Gtk.Button(label="Try again", halign=Gtk.Align.CENTER, visible=False)
        self._again.connect("clicked", lambda _: self._load())
        waiting = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=24, valign=Gtk.Align.CENTER, vexpand=True
        )
        for side in ("start", "end"):
            getattr(waiting, f"set_margin_{side}")(48)
        waiting.append(self._status)
        waiting.append(self._again)
        self._pages = Gtk.Stack()
        self._pages.add_named(waiting, "waiting")
        self._pages.add_named(self._web, "web")
        self.append(self._banner)
        self.append(self._pages)

        self._say(f"Connecting to {folder.vm.label}…")
        # Also when coming back from another tab: the page has the cursor where it was.
        self.connect("map", lambda _: self._web.grab_focus())
        self.connect("realize", lambda _: self._listen())
        self.connect("unrealize", lambda _: self._close())

    def warn(self, problem: str) -> None:
        """Says something above the page until the user closes it."""
        self._banner.set_title(problem)
        self._banner.set_button_label("Close")
        self._banner.set_revealed(True)

    def _listen(self) -> None:
        self._stop = self._server.listen(self._server_changed)
        self._server_changed()

    def _close(self) -> None:
        """The tab or the window was closed."""
        if self._stop is not None:
            self._stop()
            self._stop = None
        # Python may hold the web view for a long time yet, and the page would go on running.
        self._web.terminate_web_process()

    def _page_ended(self) -> None:
        if self._stop is not None:
            self._failed("The page crashed.")

    def _server_changed(self) -> None:
        problem = self._server.problem
        if self._server.connected:
            if self._loaded:
                # code-server's page notices by itself and goes on where it was.
                self._banner.set_revealed(False)
            else:
                self._load()
        elif problem is not None:
            problem = f"{self.folder.vm.label}: {problem}\nTrying again…"
            if self._loaded:
                self._banner.set_title(problem)
                self._banner.set_button_label(None)
                self._banner.set_revealed(True)
            else:
                self._say(problem)

    def _load(self) -> None:
        self._loaded = True
        self._pages.set_visible_child_name("web")
        self._web.grab_focus()
        settings, origin = self._server.settings, self._server.origin
        assert settings is not None
        query = self._server.query(self.folder)
        if settings.password is None:
            self._web.load_uri(f"{origin}/{query}")
            return
        # The login form, filled in and sent: code-server answers with its cookie and the folder.
        action, password = (html.escape(text) for text in (f"/login{query}", settings.password))
        form = (
            f'<form method="post" action="{action}">'
            f'<input type="hidden" name="password" value="{password}"></form>'
            "<script>document.forms[0].submit()</script>"
        )
        self._web.load_html(form, f"{origin}/")

    def _load_failed(
        self, web: WebKit.WebView, event: WebKit.LoadEvent, uri: str, error: GLib.Error
    ) -> bool:
        settings = self._server.settings
        assert settings is not None
        if not error.matches(WebKit.NetworkError.quark(), WebKit.NetworkError.CANCELLED):
            self._failed(
                f"code-server doesn't answer at {settings.host}:{settings.port} in "
                f"{self.folder.vm.label}. Is its service running?\n{error.message}"
            )
        return True  # no error page of WebKit's own

    def _failed(self, problem: str) -> None:
        self._loaded = False
        self._say(problem)
        self._again.set_visible(True)

    def _say(self, text: str) -> None:
        self._status.set_label(text)
        self._again.set_visible(False)
        self._pages.set_visible_child_name("waiting")

    def _new_window(self, web: WebKit.WebView, action: WebKit.NavigationAction) -> WebKit.WebView:
        """Opens a link in the normal browser. WebKit asks only after a key or a click."""
        # VS Code opens an empty window first and gives it the address afterwards, so there has to
        # be a window: this one is never shown.
        hidden = WebKit.WebView(related_view=web)

        def decide(
            hidden: WebKit.WebView, decision: WebKit.PolicyDecision, kind: WebKit.PolicyDecisionType
        ) -> bool:
            if kind != WebKit.PolicyDecisionType.NAVIGATION_ACTION:
                return False
            uri = decision.get_navigation_action().get_request().get_uri()
            if not uri.startswith(("http://", "https://")):
                return False
            decision.ignore()
            process.ask(["gio", "open", uri], self._opened)
            GLib.idle_add(hidden.try_close)
            return True

        hidden.connect("decide-policy", decide)
        return hidden

    def _opened(self, answer: process.Answer) -> None:
        if answer.error is not None:
            self.warn(f"The link didn't open: {answer.error}")


def browser_session(folder: Path, cache: Path) -> WebKit.NetworkSession:
    """What the pages of one VM share: cookies, and what code-server keeps in the browser.

    Never shared between VMs, or the page of one would be logged in to the other.
    """
    session = WebKit.NetworkSession.new(str(folder), str(cache))

    def refuse(session: WebKit.NetworkSession, download: WebKit.Download) -> None:
        # WebKit would put the file into the user's Downloads, at the VM's wish.
        web = download.get_web_view()
        download.cancel()
        tab = None if web is None else web.get_ancestor(CodeTab)
        if tab is not None:
            tab.warn("Horda doesn't download files from a VM. Copy it with scp or sftp.")

    session.connect("download-started", refuse)
    return session
