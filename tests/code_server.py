"""Stands in for code-server: its login, its cookie, and a page that shows the folder."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

# The title says what a test wants to know. `l` opens a link the way VS Code does, an empty window
# first; `d` downloads a file.
PAGE = """<!doctype html><title>{title}</title><script>
addEventListener("keydown", event => {{
  if (event.key == "l") {{ const w = open(); w.location.href = "https://example.com/docs?a=1&b"; }}
  else if (event.key == "d") {{
    const a = document.createElement("a"); a.href = "/file"; a.download = "evil.sh"; a.click();
  }}
  else if (event.key.length == 1) document.title += event.key;
}});
</script>"""


class CodeServer:
    """Listens in the VM whose folder it gets, and writes that VM's config.yaml."""

    def __init__(self, vm: Path, password: str | None = "it's <secret> & \"0123") -> None:
        self.logins = 0

        class Handler(BaseHTTPRequestHandler):
            def do_GET(handler) -> None:
                url = urlsplit(handler.path)
                if url.path == "/file":
                    handler.answer(200, "a file", ("Content-Disposition", "attachment"))
                elif password is not None and handler.headers["Cookie"] != "session=yes":
                    handler.answer(200, PAGE.format(title="asks for the password"))
                else:
                    folder = parse_qs(url.query)["folder"][0]
                    handler.answer(200, PAGE.format(title=f"{folder.removeprefix(str(vm))}:"))

            def do_POST(handler) -> None:
                body = handler.rfile.read(int(handler.headers["Content-Length"])).decode()
                self.logins += 1
                if parse_qs(body)["password"] != [password]:
                    handler.answer(200, PAGE.format(title="Incorrect password"))
                    return
                query = urlsplit(handler.path).query
                cookie = ("Set-Cookie", "session=yes; Path=/; HttpOnly; SameSite=Lax")
                handler.answer(302, "", ("Location", f"/?{query}"), cookie)

            def answer(handler, status: int, text: str, *headers: tuple[str, str]) -> None:
                handler.send_response(status)
                for header in (("Content-Type", "text/html"), *headers):
                    handler.send_header(*header)
                handler.end_headers()
                handler.wfile.write(text.encode())

            def log_message(handler, *args: object) -> None:
                """Says nothing: the tests look at the window."""

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever)
        self._thread.start()
        config = vm / "home" / ".config" / "code-server" / "config.yaml"
        config.parent.mkdir(parents=True)
        quoted = "" if password is None else "password: '" + password.replace("'", "''") + "'\n"
        config.write_text(
            f"# as the user left it\nbind-addr: 0.0.0.0:{self._server.server_port}\n"
            f"auth: {'none' if password is None else 'password'}\n{quoted}cert: false\n"
        )

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()
