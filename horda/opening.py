"""A file that a terminal shows the path of, opened in the IDE tab: which file of the VM is meant,
which of code-server's windows shows a folder, and telling that window to open the file. See
D_open_paths.

What code-server is asked goes through curl in the VM, on the sockets there: code-server's own,
which knows its windows, and the one that each window has (R_code_server_windows). Names go as
base64, or in curl's config, on its stdin.
"""

import base64
import json
import os
import posixpath
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import quote

from horda import links, process
from horda.master import Master

NO_FILE = 3
"""`find_command`'s exit status when none of the files is there."""

_PLACE = ".local/share/code-server"
"""Where code-server has its own socket, below the home folder: its user data folder, unless its
config.yaml names another."""
_SOCKET = "code-server-ipc.sock"
_CURL = f'cd "$HOME/{_PLACE}" && exec curl -K -'
"""Beside the socket, as a socket's path can't be long, and a home folder's may be."""

MOST_HIDING = 20
"""How many windows may hide a folder's, see `find_window`: a VM could go on naming others."""

_LINE = re.compile(r"(.+?):([0-9]{1,9})(?:[:-].*)?")
"""A path with a line after it, and what may follow that: a column, a last line or grep's text."""


@dataclass(frozen=True)
class File:
    """A file in a VM: its path, from the root, from `~/`, or relative until the VM said from which
    folder, see `find_command`; and the line to go to, if any."""

    path: str
    line: int | None = None

    def __str__(self) -> str:
        return self.path if self.line is None else f"{self.path}:{self.line}"


def readings(texts: Iterable[str]) -> list[File]:
    """The files that these texts may name, the likeliest first: each a path, as links.path_at
    gives them, or a `file:` address. `/srv/a.py:42` may be a file of that name, and else is line
    42 of `/srv/a.py`."""
    files = []
    for text in texts:
        path = links.file_path(text) if text.startswith("file:") else text
        if path is None:
            continue
        files.append(File(path))
        if found := _LINE.fullmatch(path):
            files.append(File(found[1], int(found[2])))
    return list(dict.fromkeys(files))


def find_command(files: Sequence[File], folders: Sequence[str] = (), first: str = "true") -> str:
    """A `sh` command that says which of the files is there, the first one, and below which folder,
    for `parse_found`; ends with NO_FILE if none is.

    A relative path is looked for in the folder that `first` prints, a `sh` command, if any, and
    then in each of `folders`, which are below the home folder, or from the root if they start with
    `/`."""
    names = " ".join(_encoded(file.path) for file in files)
    places = "".join(
        f' "{"" if folder.startswith("/") else "$HOME/"}$(echo {_encoded(folder)} | base64 -d)"'
        for folder in folders
    )
    return (
        f'at="$({first})"; i=0; for p in {names}; do f="$(echo $p | base64 -d)";'
        ' case "$f" in /*) set -- /;; "~/"*) set -- "$HOME"; f="${f#??}";;'
        f' *) set -- "$at"{places};; esac;'
        ' for d; do if [ -n "$d" ] && [ -f "$d/$f" ]; then'
        ' printf "%s %s" "$i" "$d"; exit 0; fi; done; i=$((i+1)); done;'
        f" exit {NO_FILE}"
    )


def _encoded(name: str) -> str:
    return base64.b64encode(os.fsencode(name)).decode()


def parse_found(files: Sequence[File], output: bytes) -> File:
    """The file that `find_command` found, its path from the root. Raises ValueError if the VM said
    something else."""
    number, _, folder = os.fsdecode(output).partition(" ")
    if not number.isdecimal() or int(number) >= len(files) or not folder.startswith("/"):
        raise ValueError("the VM's answer makes no sense")
    file = files[int(number)]
    if file.path.startswith("/"):
        return file
    path = f"{folder.rstrip('/')}/{file.path.removeprefix('~/')}"
    return File(posixpath.normpath(path), file.line)


def find_window(
    master: Master,
    home: str,
    folder: str,
    found: Callable[[str | None], None],
    failed: Callable[[str], None],
) -> None:
    """Calls `found` with the socket of the window of code-server that shows this folder, the
    newest one if several do, or None if none does: a page's window comes a few seconds after the
    page. A window whose page is gone stays for hours, and is found too. `folder` is from the root.

    Asked for a folder, code-server names the newest of the windows that show it or one above it,
    and any window if none does (R_code_server_windows). So Horda adds an entry of its own first,
    the newest, which shows nothing, and takes it out again after: what code-server names is then
    that, or a window that does match. A window that it names for the folder above as well shows
    one above, and may hide the folder's own: Horda asks again with that one's entry showing
    nothing, and puts it back, all in one run of curl, so that code-server's list is as it was also
    if the connection ends."""
    marker = f"{home.rstrip('/')}/{_PLACE}/{_SOCKET}"
    above = [str(each) for each in PurePosixPath(folder).parents if each.name]
    hiding: dict[str, str] = {}
    """The windows that hid the folder's, and the folder that each shows."""

    def look() -> None:
        requests = [
            _entry(marker, None),
            *(_entry(window, None) for window in hiding),
            *(_window_of(each) for each in (folder, *above)),
            *(_entry(window, shown) for window, shown in hiding.items()),
            _request(_SOCKET, "/delete-session", {"socketPath": marker}),
        ]
        _curl(master, requests, answered, failed)

    def answered(output: str) -> None:
        try:
            named = _sockets(output, 1 + len(above))
        except ValueError:
            failed("code-server's answer makes no sense")
            return
        window, others = named[0], named[1:]
        if window == marker:
            found(None)
        elif window not in others:
            found(window)
        elif len(hiding) == MOST_HIDING:
            failed("too many windows of code-server show folders above it")
        else:
            # The topmost folder that it is named for is its own: no newer one shows any of them.
            hiding[window] = [each for each, at in zip(above, others, strict=True) if at == window][
                -1
            ]
            look()

    look()


def open_files(
    master: Master, window: str, files: Sequence[File], failed: Callable[[str], None]
) -> None:
    """Tells the window with this socket to open the files, each at its line, if it has one. It
    says nothing of whether it did: a window whose page is gone answers as any other."""
    addresses = [
        f"file://{quote(os.fsencode(file.path))}" + ("" if file.line is None else f":{file.line}")
        for file in files
    ]
    to_open = {
        "type": "open",
        "fileURIs": addresses,
        "forceReuseWindow": True,
        "gotoLineMode": any(file.line is not None for file in files),
    }
    _curl(master, [_request(window, "/", to_open)], lambda _: None, failed)


def _entry(window: str, folder: str | None) -> str:
    """Puts a window in code-server's list, as showing this folder, or none. One that is there
    already keeps its place."""
    entry: dict[str, object] = {"socketPath": window}
    if folder is not None:
        entry["workspace"] = {"folders": [{"uri": {"path": folder}}]}
    return _request(_SOCKET, "/add-session", {"entry": entry})


def _window_of(folder: str) -> str:
    """Asks for the window of a file in the folder."""
    return _request(_SOCKET, f"/session?filePath={quote(os.fsencode(f'{folder}/x'), safe='')}")


def _sockets(output: str, count: int) -> list[str]:
    """The windows that code-server named, in the order asked. The rest of its answers are words."""
    named = [json.loads(line).get("socketPath") for line in output.splitlines() if line[:1] == "{"]
    sockets = [socket for socket in named if isinstance(socket, str)]
    if len(sockets) != count:
        raise ValueError(f"{len(sockets)} windows rather than {count}")
    return sockets


def _request(socket: str, path: str, body: object = None) -> str:
    """One request in curl's config, `body` as JSON."""
    lines = [
        f"url = {_quoted(f'http://code-server{path}')}",
        f"unix-socket = {_quoted(socket)}",
        'write-out = "\\n"',
        "silent",
        "show-error",
        "fail",
        "max-time = 10",
    ]
    if body is not None:
        lines += [
            f"data-raw = {_quoted(json.dumps(body))}",
            'header = "content-type: application/json"',
        ]
    return "\n".join(lines)


def _quoted(text: str) -> str:
    """As curl's config has a text, which would end at a quote or a line's end."""
    for character, written in (("\\", "\\\\"), ('"', '\\"'), ("\n", "\\n"), ("\r", "\\r")):
        text = text.replace(character, written)
    return f'"{text}"'


def _curl(
    master: Master,
    requests: Iterable[str],
    on_output: Callable[[str], None],
    failed: Callable[[str], None],
) -> None:
    """Sends the requests from the VM, one after the other, by one curl."""

    def answered(answer: process.Answer) -> None:
        if answer.error is not None:
            failed(answer.error)
        else:
            on_output(answer.output.decode(errors="replace"))

    config = "\nnext\n".join(requests)
    master.ask(_CURL, answered, stdin=config.encode(errors="surrogateescape"))
