"""Stands in for code-server: its login, its cookie, a page that shows the folder, and the sockets
through which it is told to open a file in a page."""

import json
import shutil
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import ThreadingUnixStreamServer
from urllib.parse import parse_qs, unquote, urlsplit

# The title says what a test wants to know. The page keeps asking its server, as code-server's does.
# `l` or a click opens a link the way VS Code does, an empty window first. Then it tries for more,
# with a second window and a second address for the first one, and adds to the title whether that
# one is still there. `e` opens a link `later`, as VS Code does for Claude Code's chat once its
# extension in the VM asked for it, when the engine may no longer count the key as the reason;
# `s` six seconds after, and adds whether it opened. `w` opens the folder's worktree `later`, as
# VS Code opens a folder in a new window: at its address; `t` one inside it, as Claude Code puts
# them, `.claude/worktrees/fix`; `r` opens the root folder so. The page
# of a folder named `pushy` opens a window by itself as it loads, and adds whether it opened. `p`
# opens the page of an app, as VS Code opens a link to localhost: under `/proxy/<port>/`, where the
# app is this server itself, at `/app/`. `d` downloads a file, `f` follows a plain link that turns
# out to be one. `u` opens the folder above, as VS Code opens another folder: at its address. A key
# with Ctrl is taken, as VS Code takes Ctrl+Tab, and written as ^Tab. One with Alt is written as
# M-ArrowLeft and left to the engine, as VS Code leaves the Alt keys it has no use for. `wheeled`
# adds up the clicks of the wheel as VS Code reads them, from `wheelDeltaY`, down being negative.
# A file that the page's window was told to open it adds to the title, `<path>`. The title comes
# only with the first contentful paint, `drawn`, before whatever was added: Chromium drops the keys
# typed until then, so a test that waits for the title may type. And so the page has a text: an
# empty one never has such a paint, and nothing tells when it takes keys.
PAGE = """<!doctype html><script>
setInterval(() => fetch("/alive?window={window}").then(answer => answer.text())
  .then(opened => document.title += opened).catch(() => {{}}), 100);
var wheeled = 0, drawn = false;
new PerformanceObserver(painted => {{
  if (!painted.getEntriesByName("first-contentful-paint").length) return;
  drawn = true;
  document.title = {title} + document.title;
}}).observe({{type: "paint", buffered: true}});
addEventListener("wheel", event => wheeled += event.wheelDeltaY / 120);
const folder = new URLSearchParams(location.search).get("folder") || "";
const later = 1500;  // ms; WebKit counted a timer of 300 ms as the key, R_webkit_new_windows
const opened = () => document.title += open() ? "opened" : "refused";
if (folder.endsWith("/pushy")) opened();
function link() {{
  const w = open(); w.location.href = "https://example.com/docs?a=1&b";
  try {{ open().location.href = "https://example.com/second-window"; }} catch {{}}
  setTimeout(() => {{ try {{ w.location.href = "https://example.com/again"; }} catch {{}} }}, 200);
  setTimeout(() => document.title += w.closed ? "closed" : "open", 500);
}}
function folderWindow(path) {{
  setTimeout(() => open(location.origin + "/?folder=" + encodeURIComponent(path)), later);
}}
addEventListener("mousedown", link);
addEventListener("keydown", event => {{
  if (event.altKey) {{
    if (!["Alt", "Shift"].includes(event.key)) document.title += "M-" + event.key;
  }}
  else if (event.ctrlKey) {{
    if (event.key != "Control") document.title += "^" + event.key;
    event.preventDefault();
  }}
  else if (event.key == "l") link();
  else if (event.key == "e") {{
    setTimeout(() => {{ const w = open(); w.location.href = "https://example.com/issue"; }}, later);
  }}
  else if (event.key == "s") setTimeout(opened, 6000);
  else if (event.key == "w") folderWindow(folder + "-wt");
  else if (event.key == "t") folderWindow(folder + "/.claude/worktrees/fix");
  else if (event.key == "r") folderWindow("/");
  else if (event.key == "p") open(location.origin + "/proxy/{port}/app/?x=1#top");
  else if (event.key == "d") {{
    const a = document.createElement("a"); a.href = "/file"; a.download = "evil.sh"; a.click();
  }}
  else if (event.key == "f") location.href = "/file";
  else if (event.key == "u") {{
    location.search = "?folder=" + encodeURIComponent(folder.slice(0, folder.lastIndexOf("/")));
  }}
  else if (event.key.length == 1) document.title += event.key;
}});
</script><p>A page</p>"""


class _Sockets:
    """code-server's own socket in the VM, which lists its windows and says which one shows a file's
    folder, and the socket of each window. As code-server 4.151.0 has them, see
    R_code_server_windows: a window is in the list from some time after its page came until
    code-server ends, also without its page, and it takes a file then as well."""

    def __init__(self, vm: Path) -> None:
        self.listed: dict[str, str | None] = {}
        """Each window's socket with the folder it shows, in the order that they came."""
        self._to_open: dict[str, list[str]] = {}
        self._folders: list[str] = []
        self._servers: list[ThreadingUnixStreamServer] = []
        # Short, as a socket's path can't be long, and the VM's home has a link to it.
        self._folder = Path(tempfile.mkdtemp(prefix="horda-code-"))
        own = self._listen("own", self._asked)
        place = vm / "home/.local/share/code-server"
        place.mkdir(parents=True, exist_ok=True)
        link = place / "code-server-ipc.sock"
        link.unlink(missing_ok=True)  # an earlier one's, which was stopped
        link.symlink_to(own)

    def page(self, folder: str) -> int:
        """The number of the window of a new page."""
        self._folders.append(folder)
        return len(self._folders) - 1

    def alive(self, window: int) -> str:
        """The page is there: its window is listed from now on. What it has to open."""
        socket = str(self._folder / f"{window}")
        if socket not in self._to_open:
            self._to_open[socket] = []
            self._listen(f"{window}", lambda _, body: self._told(socket, body))
            self.listed[socket] = self._folders[window]
        files, self._to_open[socket] = self._to_open[socket], []
        return "".join(f"<{file}>" for file in files)

    def stop(self) -> None:
        for server in self._servers:
            server.shutdown()
            server.server_close()
        shutil.rmtree(self._folder, ignore_errors=True)  # gone already, if it was stopped before

    def _asked(self, path: str, body: dict) -> str:
        url = urlsplit(path)
        if url.path == "/add-session":
            entry = body["entry"]
            folders = entry.get("workspace", {}).get("folders", [])
            self.listed[entry["socketPath"]] = folders[0]["uri"]["path"] if folders else None
        elif url.path == "/delete-session":
            del self.listed[body["socketPath"]]
        else:
            assert url.path == "/session"
            file = parse_qs(url.query)["filePath"][0]
            newest = list(reversed(self.listed))
            shows = (w for w in newest if file.startswith(f"{self.listed[w]}/"))
            named = next(shows, newest[0] if newest else None)
            return json.dumps({} if named is None else {"socketPath": named})
        return "session changed"

    def _told(self, socket: str, body: dict) -> str:
        assert body["type"] == "open" and body["forceReuseWindow"]
        self._to_open[socket] += [
            unquote(address.removeprefix("file://")) for address in body["fileURIs"]
        ]
        return "null"

    def _listen(self, name: str, answer) -> str:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(handler) -> None:
                said = answer(handler.path, {}).encode()
                handler.send_response(200)
                handler.send_header("Content-Length", str(len(said)))
                handler.end_headers()
                handler.wfile.write(said)

            def do_POST(handler) -> None:
                body = json.loads(handler.rfile.read(int(handler.headers["Content-Length"])))
                said = answer(handler.path, body).encode()
                handler.send_response(200)
                handler.send_header("Content-Length", str(len(said)))
                handler.end_headers()
                handler.wfile.write(said)

            def log_message(handler, *args: object) -> None:
                """Says nothing: the tests look at the window."""

        path = str(self._folder / name)
        server = ThreadingUnixStreamServer(path, Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self._servers.append(server)
        return path


class CodeServer:
    """Listens in the VM whose folder it gets, and writes that VM's config.yaml, which says that it
    listens on `address`, and at `port` if it is given: one of the VM's own, such as 8080, which
    tests/support/bin/pass_on.py takes to where this really listens. `sockets` are how it is told to
    open a file."""

    def __init__(
        self,
        vm: Path,
        password: str | None = "it's <secret> & \"0123",
        address: str = "127.0.0.1",
        port: int | None = None,
    ) -> None:
        self.logins = 0
        self._password = password
        self._address = address
        self.sockets = _Sockets(vm)

        def page(title: str, window: int | str = "") -> str:
            return PAGE.format(
                title=json.dumps(title), port=self._server.server_port, window=window
            )

        class Handler(BaseHTTPRequestHandler):
            # Keeps its connections, as code-server does: through a Gateway each is an ssh.
            protocol_version = "HTTP/1.1"

            def do_GET(handler) -> None:
                url = urlsplit(handler.path)
                if url.path == "/file":
                    handler.answer(200, "a file", ("Content-Disposition", "attachment"))
                elif url.path == "/alive":
                    window = parse_qs(url.query).get("window")
                    handler.answer(200, self.sockets.alive(int(window[0])) if window else "")
                elif url.path == "/app/":
                    handler.answer(200, "the app")
                elif url.path == "/favicon.ico":  # Chromium asks for it
                    handler.answer(404, "")
                elif password is not None and handler.headers["Cookie"] != "session=yes":
                    handler.answer(200, page("asks for the password"))
                else:
                    folder = parse_qs(url.query)["folder"][0]
                    window = self.sockets.page(folder)
                    handler.answer(200, page(f"{folder.removeprefix(str(vm))}:", window))

            def do_POST(handler) -> None:
                body = handler.rfile.read(int(handler.headers["Content-Length"])).decode()
                self.logins += 1
                if parse_qs(body)["password"] != [self._password]:
                    handler.answer(200, page("Incorrect password"))
                    return
                query = urlsplit(handler.path).query
                cookie = ("Set-Cookie", "session=yes; Path=/; HttpOnly; SameSite=Lax")
                handler.answer(302, "", ("Location", f"/?{query}"), cookie)

            def answer(handler, status: int, text: str, *headers: tuple[str, str]) -> None:
                body = text.encode()
                length = ("Content-Length", str(len(body)))
                handler.send_response(status)
                for header in (("Content-Type", "text/html"), length, *headers):
                    handler.send_header(*header)
                handler.end_headers()
                handler.wfile.write(body)

            def log_message(handler, *args: object) -> None:
                """Says nothing: the tests look at the window."""

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever)
        self._thread.start()
        self._says_port = self.port if port is None else port
        if port is not None:
            (vm / "ports").mkdir()
            (vm / "ports" / str(port)).write_text(str(self.port))
        self._config = vm / "home" / ".config" / "code-server" / "config.yaml"
        self._config.parent.mkdir(parents=True)
        self._write_config()

    @property
    def port(self) -> int:
        """Where it listens in the VM, and so the port of the app at `/app/`."""
        return int(self._server.server_port)

    def change_password(self, password: str) -> None:
        """As the user may, in config.yaml, and then restart code-server."""
        self._password = password
        self._write_config()

    def _write_config(self) -> None:
        password = self._password
        quoted = "" if password is None else "password: '" + password.replace("'", "''") + "'\n"
        self._config.write_text(
            f"# as the user left it\nbind-addr: {self._address}:{self._says_port}\n"
            f"auth: {'none' if password is None else 'password'}\n{quoted}cert: false\n"
        )

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()
        self.sockets.stop()
