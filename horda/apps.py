"""The apps in a VM, such as a web app being written, in the normal browser of the client machine:
each at a port of Horda's that leads to the app's port in the VM. See D_app_ports.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from horda.code_server import app_port, can_listen
from horda.way import Way


@dataclass(frozen=True)
class _App:
    """The forward of an app's port in the VM to one on the client machine."""

    here: int
    """The port on the client machine."""
    stop: Callable[[], None]
    ready: bool = False
    """Whether the port leads there yet."""


class Apps:
    """The VM's apps, opened in the normal browser at ports forwarded to them. Held by the VM's
    tabs, code-server's pages and terminals alike: a forward lasts until the last of them lets go,
    or until the VM is lost; the next link forwards it again. See D_app_ports.
    """

    def __init__(self, way: Way) -> None:
        self.vm = way.vm
        self._way = way
        self._holders = 0
        self._apps: dict[int, _App] = {}
        """The forwards, by the app's port in the VM."""

    def hold(self) -> Callable[[], None]:
        """Keeps the forwards until what this returns is called."""
        self._holders += 1
        let_go = False

        def release() -> None:
            nonlocal let_go
            if let_go:
                return
            let_go = True
            self._holders -= 1
            if self._holders == 0:
                for app in self._apps.values():
                    app.stop()
                self._apps.clear()

        return release

    def open(
        self, port: int, rest: str, on_problem: Callable[[str], None], scheme: str = "http"
    ) -> None:
        """Opens the app at `port` in the VM in the normal browser, at `rest`, the address from its
        path on: at the port of Horda's that leads to it, once it does, at once if it does already.
        Asked again meanwhile, it does nothing more. `on_problem` gets what to tell the user, naming
        the VM, if it doesn't open."""

        def at(here: int) -> None:
            browse(f"{scheme}://127.0.0.1:{here}{rest}", on_problem)

        def failed(problem: str) -> None:
            on_problem(f"The app at port {port} of {self.vm.label} didn't open: {problem}")

        app = self._apps.get(port)
        if app is not None:
            if app.ready:
                at(app.here)
            return

        def ready(here: int) -> None:
            self._apps[port] = replace(self._apps[port], ready=True)
            at(here)

        def ended(reason: str) -> None:
            """Only the first link waits for it; the browser shows a forward that ended later."""
            if not self._apps.pop(port).ready:
                failed(reason)

        try:
            here = app_port(self.vm, port, can_listen)
            stop = self._way.dig(here, "localhost", port, ready, ended)
        except ValueError as e:
            failed(str(e))
            return
        self._apps[port] = _App(here, stop)


def browse(address: str, on_problem: Callable[[str], None]) -> None:
    """Opens a web address in the normal browser, through Qt, which hands it the token that brings
    its window to the front (R_qt_open_url); `on_problem` gets what to tell the user if it can't.
    Qt knows only whether it found a program to start, such as `xdg-open`, not whether that opened
    the address. The address may come from the VM: it is an argument of that program's, never a
    shell's, and starts with `http`, so never an option; any other is refused, as the program would
    hand it to whatever takes its scheme (D_terminal_links)."""
    url = QUrl(address, QUrl.ParsingMode.StrictMode)
    if urlsplit(address).scheme not in ("http", "https") or url.scheme() not in ("http", "https"):
        on_problem("Horda opens only web addresses, http and https, in the browser.")
        return
    if not QDesktopServices.openUrl(url):
        on_problem("The link didn't open: Horda found no program here that opens web addresses.")
