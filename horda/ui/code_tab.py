"""A folder, opened in the code-server of its VM."""

import html
import time
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path

from gi.repository import Adw, GLib, Gtk, WebKit

from horda import boxes, process, ssh
from horda.boxes import State
from horda.code_server import CodeServer, Settings
from horda.folders import Folder

TOUCHPAD = """
for (const axis of ["X", "Y"]) {
  const name = "wheelDelta" + axis;
  const clicks = Object.getOwnPropertyDescriptor(WheelEvent.prototype, name).get;
  Object.defineProperty(WheelEvent.prototype, name, {
    configurable: true,
    enumerable: true,
    get() {
      const given = clicks.call(this), pixels = this["delta" + axis];
      return Math.abs(given) > 20 * Math.abs(pixels) ? -3 * pixels : given;
    },
  });
}
"""
"""Sets right what a page reads of a touchpad. WebKitGTK gives it `wheelDeltaY` as if each pixel
were a click of the wheel, and VS Code reads that first: 20 px scroll its editor 1000 px. See
R_touchpad_scrolling.

Only a touchpad's: its `wheelDeltaY` is 48 times `deltaY`, a wheel's under 6 times in a page more
than 100 px high. It becomes the `-3 * deltaY` that VS Code would read from `deltaY` alone. Without
`wheelDeltaY` at all, a click of the wheel would scroll 117 px, not VS Code's 50.
"""

OPEN_SECONDS = 5
"""How long after a key or a click in the tab its page may open a window, see D_links."""


class CodeTab(Gtk.Box):
    """code-server's page, logged in. Until there is one, and if it goes away, the reason.

    A folder in a VM that is off opens all the same: the tab starts the VM, and says that it boots
    until it answers. At once rather than once the VM answers, as a tab that came by itself later
    would take the keys typed in another one.

    The page comes from the VM, so it gets nothing from Horda but the keys pressed in it, and
    `TOUCHPAD`: no downloads, and a link opens in the normal browser, or, to a folder of the VM's
    own code-server, in another tab, see D_links; an app's page that code-server passes on opens at
    a port forwarded to the app, see D_app_ports. It runs only while ssh holds the port, see
    D_code_server_password.

    Without `gpu`, the processor alone draws the page, see horda.gpu.
    """

    def __init__(
        self,
        folder: Folder,
        server: CodeServer,
        session: WebKit.NetworkSession,
        on_open: Callable[[Folder], None],
        *,
        gpu: bool,
    ) -> None:
        """`on_open` gets a folder of the same VM that the page opened, as a window of its own."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.folder = folder
        self._server = server
        self._on_open = on_open
        self._loaded = False
        self._stop: Callable[[], None] | None = None
        self._starting = folder.vm.state is State.OFF
        """The VM is off, and the tab has yet to start it."""
        self._booting = False
        """The tab started the VM, which hasn't answered since."""

        self._banner = Adw.Banner(use_markup=False)
        self._banner.connect("button-clicked", lambda banner: banner.set_revealed(False))
        scripts = WebKit.UserContentManager()
        scripts.add_script(
            WebKit.UserScript.new(
                TOUCHPAD, WebKit.UserContentInjectedFrames.ALL_FRAMES,
                WebKit.UserScriptInjectionTime.START, None, None,
            )
        )  # fmt: skip
        self._web = WebKit.WebView(
            network_session=session, user_content_manager=scripts, vexpand=True
        )
        settings = self._web.get_settings()
        # Every window.open() comes to _new_window, which decides; see D_links.
        settings.set_javascript_can_open_windows_automatically(True)
        policy = WebKit.HardwareAccelerationPolicy
        settings.set_hardware_acceleration_policy(policy.ALWAYS if gpu else policy.NEVER)
        self._web.connect("load-failed", self._load_failed)
        self._web.connect("web-process-terminated", lambda _, why: self._page_ended(why))
        self._web.connect("create", self._new_window)
        # A label of our own: the description of a StatusPage would read the VM's words as markup.
        self._status = Gtk.Label(wrap=True, selectable=True, justify=Gtk.Justification.CENTER)
        self._again = Gtk.Button(label="Try again", halign=Gtk.Align.CENTER, visible=False)
        self._again.connect("clicked", lambda _: self._try_again())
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
        # Until when the page may open a window, by time.monotonic(); see _new_window. The
        # controllers only watch, and the key or the click goes on to the page: the gesture never
        # claims it.
        self._may_open_until = 0.0
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", lambda *_: self._pressed())
        clicks = Gtk.GestureClick(button=0, propagation_phase=Gtk.PropagationPhase.CAPTURE)
        clicks.connect("pressed", lambda *_: self._pressed())
        for controller in (keys, clicks):
            self.add_controller(controller)
        # Also when coming back from another tab: the page has the cursor where it was.
        self.connect("map", lambda _: self._web.grab_focus())
        self.connect("realize", lambda _: self._listen())
        self.connect("unrealize", lambda _: self._close())

    def shows(self, folder: Folder) -> bool:
        """Whether this is the folder's tab, also if its VM was off when the tab opened."""
        return (self.folder.vm.id, self.folder.path) == (folder.vm.id, folder.path)

    def zoom(self, level: float) -> None:
        """Zooms the page, 1 for 100 %: text, pictures and layout, as Ctrl+= in a browser."""
        self._web.set_zoom_level(level)

    def shown_folder(self) -> str:
        """The folder the page shows, as a TerminalTab's `folder`. code-server goes to the address
        of another folder when the user opens one; until the page is there, the tab's own. From
        the VM, as the page is."""
        shown = self._server.folder_at(self._web.get_uri() or "")
        return self.folder.path if shown is None else shown

    def warn(self, problem: str) -> None:
        """Says something above the page until the user closes it."""
        self._banner.set_title(problem)
        self._banner.set_button_label("Close")
        self._banner.set_revealed(True)

    def _listen(self) -> None:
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
        if not self.get_realized():
            return  # the tab was closed meanwhile
        if answer.error is not None:
            self._failed(f"{self.folder.vm.label} didn't start: {answer.error}")
            return
        self._starting = False
        self._booting = True
        self._listen()

    def _close(self) -> None:
        """The tab or the window was closed."""
        if self._stop is not None:
            self._stop()
            self._stop = None
        self._loaded = False
        # Python may hold the web view for a long time yet, and the page would go on running.
        self._web.terminate_web_process()
        self._say(f"Connecting to {self.folder.vm.label}…")

    def _page_ended(self, why: WebKit.WebProcessTerminationReason) -> None:
        # Horda ends it itself while there is no connection, and when the tab closes.
        if why != WebKit.WebProcessTerminationReason.TERMINATED_BY_API:
            self._failed("The page crashed.")

    def _server_changed(self) -> None:
        if self._server.connected:
            self._booting = False
            if not self._loaded:
                self._load()
            return
        # Whatever listens on the port now would get the page's requests, and with them its
        # cookie. Ended at once: in a moment, another program may have the port.
        self._loaded = False
        self._web.terminate_web_process()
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
        if not self._loaded or self._stop is None:
            return  # failed meanwhile, or the tab was closed
        self._pages.set_visible_child_name("web")
        # Not in a tab in the background: a hidden page would take the keys typed in another one.
        # The tab takes the focus when it is shown.
        if self.get_mapped():
            self._web.grab_focus()
        origin, query = self._server.origin, self._server.query(self.folder)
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
        # Broken off by a lost connection, whose own problem is shown instead, without Try again.
        if not self._server.connected:
            return True
        # Nor when the page went elsewhere first, or an address turned out to be a download: the
        # page stays, and browser_session refused the download and said so. See R_webkit_downloads.
        went_elsewhere = error.matches(WebKit.NetworkError.quark(), WebKit.NetworkError.CANCELLED)
        interrupted = WebKit.PolicyError.FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE
        downloads = error.matches(WebKit.PolicyError.quark(), interrupted)
        if not went_elsewhere and not downloads:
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

    def _pressed(self) -> bool:
        self._may_open_until = time.monotonic() + OPEN_SECONDS
        return False  # the page gets the key all the same

    def _new_window(
        self, web: WebKit.WebView, action: WebKit.NavigationAction
    ) -> WebKit.WebView | None:
        """Follows the page's link, once for each key pressed or click in the tab, and only
        shortly after it; see D_links.

        WebKit asks for every window.open(), see R_webkit_new_windows. VS Code opens an empty window
        first and gives it the address afterwards, so there has to be a window. This one is never
        shown and loads nothing. Its first web address is followed, and then it is gone, as the
        page could go on giving it addresses.
        """
        if time.monotonic() > self._may_open_until:
            return None  # and the page's window.open() gets null
        self._may_open_until = 0.0
        hidden = WebKit.WebView(related_view=web)
        done = False

        def decide(
            hidden: WebKit.WebView, decision: WebKit.PolicyDecision, kind: WebKit.PolicyDecisionType
        ) -> bool:
            nonlocal done
            decision.ignore()
            if kind == WebKit.PolicyDecisionType.NAVIGATION_ACTION and not done:
                uri = decision.get_navigation_action().get_request().get_uri()
                if uri.startswith(("http://", "https://")):
                    done = True
                    self._follow(uri)
                    # Not try_close(): nobody holds this view, so it would stay usable. Later,
                    # as WebKit is still in the middle of deciding.
                    GLib.idle_add(hidden.run_dispose)
            return True

        hidden.connect("decide-policy", decide)
        return hidden

    def _follow(self, uri: str) -> None:
        """A folder of this VM's code-server in a tab of its own, an app's page that it passes on
        in the normal browser at a port forwarded to the app, see D_app_ports; any other address in
        the normal browser as it is, see D_links."""
        app = self._server.app_at(uri)
        if app is not None:
            port, rest = app
            failed = partial(self._app_failed, port)
            self._server.forward_app(port, lambda here: self._browse(here + rest), failed)
            return
        shown = self._server.folder_at(uri)
        if shown is None:
            self._browse(uri)
        elif shown.startswith("/"):
            vm = self.folder.vm.label
            self.warn(f"code-server opens folders in the home of {vm} only, not {shown}")
        else:
            # It runs, as its code-server answers; the tab may have it from before it started it.
            self._on_open(Folder(replace(self.folder.vm, state=State.RUNNING), shown))

    def _browse(self, uri: str) -> None:
        process.ask(["gio", "open", uri], self._opened)

    def _opened(self, answer: process.Answer) -> None:
        if answer.error is not None:
            self.warn(f"The link didn't open: {answer.error}")

    def _app_failed(self, port: int, problem: str) -> None:
        self.warn(f"The app at port {port} of {self.folder.vm.label} didn't open: {problem}")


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
