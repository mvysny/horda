"""Stands in for a VM's Orca: its server with the page that a link pairs, and what it writes of
itself. tests/support/bin/orca-ide is its command."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

# The title says what a test wants to know: `paired by a link` or `paired before`; or that the page
# `can't connect`, as its link names another address than its own, or `asks to pair`. As Orca's page
# does, it takes the secret out of its address and keeps a key of its own in the browser; in one
# without Ed25519 the pairing ends with the page, see R_orca_serve. `drawn` as in
# tests.code_server.PAGE. What is typed is added to the title; but `l` opens a link as Orca does,
# and `a` one to an app at the VM's localhost, which is this server itself, at `/app/`.
PAGE = """<!doctype html><script>
var drawn = false, state = "asks to pair", kept = Promise.resolve();
const code = decodeURIComponent(location.hash).match(/^#pairing=orca:..pair.code=(.+)$/);
if (code) {
  history.replaceState(null, "", location.pathname);
  state = code[1] == location.host.replace(":", "_") ? "paired by a link" : "can't connect";
  if (state == "paired by a link")
    kept = crypto.subtle.generateKey("Ed25519", false, ["sign", "verify"])
      .then(() => localStorage.setItem("key", "a key"), () => {});
} else if (localStorage.getItem("key")) state = "paired before";
new PerformanceObserver(painted => {
  if (!painted.getEntriesByName("first-contentful-paint").length) return;
  kept.then(() => {
    drawn = true;
    document.title = state + document.title;
  });
}).observe({type: "paint", buffered: true});
addEventListener("keydown", event => {
  if (event.ctrlKey || event.altKey) return;
  const go = address => open(address, "_blank", "noopener,noreferrer");
  if (event.key == "l") go("https://example.com/issue");
  else if (event.key == "a") go("http://localhost:PORT/app/?x=1");
  else if (event.key.length == 1) document.title += event.key;
});
</script><p>Orca</p>"""


class Orca:
    """Runs in the VM whose folder it gets, once `start` was called, and says that it listens on
    `address`. Its command is there from the start. Without a `page`, it is the server alone."""

    def __init__(self, vm: Path, address: str = "127.0.0.1", page: bool = True) -> None:
        self._vm = vm
        self._address = address
        tools = vm / "home/.local/bin"
        tools.mkdir(parents=True, exist_ok=True)
        (tools / "orca-ide").symlink_to(Path(__file__).parent / "bin" / "orca-ide")

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(handler) -> None:
                path = urlsplit(handler.path).path
                shows = {"/": PAGE.replace("PORT", str(self.port)), "/app/": "the app"}
                body = shows.get(path, "").encode() if page else b""
                handler.send_response(200 if body else 404)
                handler.send_header("Content-Type", "text/html")
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                handler.wfile.write(body)

            def log_message(handler, *args: object) -> None:
                """Says nothing: the tests look at the window."""

        self._handler = Handler
        self._serve()
        self._runtime = vm / "home/.config/orca/orca-runtime.json"

    def _serve(self) -> None:
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler)
        self._thread = threading.Thread(target=self._server.serve_forever)
        self._thread.start()

    @property
    def port(self) -> int:
        return int(self._server.server_port)

    @property
    def links(self) -> list[str]:
        """The addresses that Horda asked for a link for."""
        asked = self._vm / "orca-links"
        return asked.read_text().split() if asked.exists() else []

    def start(self) -> "Orca":
        """From now on it says where it listens, as Orca does once it is ready."""
        self._runtime.parent.mkdir(parents=True, exist_ok=True)
        endpoint = f"ws://{self._address}:{self.port}"
        transports = [{"kind": "websocket", "endpoint": endpoint}]
        said = {"pid": 1, "transports": transports, "authToken": "secret"}
        self._runtime.write_text(json.dumps(said, indent=2))
        return self

    def end(self) -> None:
        """It runs no more, as after `systemctl --user stop`; `start` starts it at another port."""
        self._runtime.unlink()
        self.stop()
        self._serve()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()
