"""What a terminal shows that a click opens. A web address, which qtermwidget finds: one of an app
in the VM itself, such as `http://localhost:5173/`, is told apart, `local_app`. A link that a
program puts behind its text, OSC 8, whose address the screen needn't show: what is funny about
its address, which no popup spells out, or its host, set apart where it does, `judge`. See
D_terminal_links.

And the path of a file in the VM, `path_at`, found by how it looks, in the text on the screen: see
D_open_paths.
"""

import ipaddress
import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from urllib.parse import unquote, urlsplit

_CHARACTER = r"[^\x00-\x20\x7f-\x9f\s<>\"{|}^`\\─-╿]"
"""What a path may hold, as Alacritty has it for an address: no controls, spaces, quotes or
brackets that enclose it in text. Nor the lines that frame a program's boxes, which would join a
path to its frame, or to the next line's."""
_ONE = re.compile(_CHARACTER)

_BEFORE_PATH = r"(?<![^\s\"'`()\[\]{}<>=:,;|─-╿])"
"""What may stand right before a path: a space, a quote, a bracket or a mark, or nothing. Not a
letter or a slash, or a part of `and/or/not` or of an address would be one."""
_WHOLE = f"(?:~|/(?:(?!/){_CHARACTER})+)/{_CHARACTER}+|file://{_CHARACTER}+"
"""A path from the root, in some folder there, as a lone `/clear` is a command of Claude Code's; one
from the home folder; or a `file:` address."""
_NAME = r"[^\x00-\x20\x7f-\x9f\s<>\"'{|}^`\\─-╿/()\[\]=:,;]"
"""What a name in a relative path may hold: none of the marks that may stand before one, so that
`Update(README.md)` has one, and `a.py:12:import` has its line."""
_LINES = "(?::[0-9]+){0,2}"
_RELATIVE = f"(?:{_NAME}+/)+{_NAME}+{_LINES}"
"""A path with a slash in it, from a folder that only the VM knows. `and/or` looks like one too."""
_BARE = f"{_NAME}*\\.[A-Za-z][A-Za-z0-9_+-]*{_LINES}"
"""The name alone of a file that has an extension, or starts with a dot."""
_PATH = re.compile(f"{_BEFORE_PATH}(?:{_WHOLE}|{_RELATIVE}|{_BARE})")
_WRAPPED_PATH = re.compile(f"{_BEFORE_PATH}(?:{_WHOLE}|{_RELATIVE})")
"""A path in lines read as one: no bare name, as a sentence that ends at the edge and the next one's
first word would look like it."""

WRAP_MARGIN = 8
"""How far from the right edge, in cells, a program that wraps its text itself may end a line that
it cut a long path at: Claude Code leaves a margin."""
MOST_WRAPPED = 8
"""How many lines up and down a wrapped path is looked for in."""

_TRAILING = ".,:;?!'(["
"""What ends a sentence, or opens a bracket, after a path rather than in it, as after an address
(R_alacritty)."""
_CLOSING = {")": "(", "]": "["}

Row = Callable[[int], Sequence[str]]
"""A line of the screen, by its number: each cell's text, `""` for the right half of a wide
character, see horda.ui.qtermwidget.screen_rows."""


@dataclass(frozen=True)
class Link:
    """The path of a file in the VM that the screen shows, and where."""

    address: str
    spans: tuple[tuple[int, int, int], ...]
    """For each of its lines: the line, and the columns from and to, the last one excluded."""
    paths: tuple[str, ...] = ()
    """The texts that it may read as, the likeliest first, for horda.opening.readings."""


def path_at(row: Row, lines: int, column: int, line: int) -> Link | None:
    """The path of a file that the screen shows at this cell, if any, with what it may read as in
    `paths`: a path may go on in the next line, after the margin of a program that wraps its text
    itself, as Claude Code does, and whether it does, only the VM knows, as it has the file or
    hasn't. So first joined with the lines that it may go on in, and then as its own line has it."""
    cells = cache(row)
    top = bottom = line
    while line - top < MOST_WRAPPED and top > 0 and _wrapped(cells(top - 1), cells(top)):
        top -= 1
    while (
        bottom - line < MOST_WRAPPED
        and bottom < lines - 1
        and _wrapped(cells(bottom), cells(bottom + 1))
    ):
        bottom += 1
    read = [
        found
        for pattern, at in (
            (_WRAPPED_PATH, range(top, bottom + 1)),
            (_PATH, range(line, line + 1)),
        )
        if (found := _find(pattern, cells, at, column, line)) is not None
    ]
    if not read:
        return None
    paths = tuple(dict.fromkeys(each.address for each in read))
    return Link(read[0].address, read[0].spans, paths=paths)


def file_path(address: str) -> str | None:
    """The path that a `file:` address names, whatever host it says, as the file is the VM's; None
    if it names none, or one with a control character in it."""
    try:
        url = urlsplit(address)
        path = unquote(url.path, errors="surrogateescape")
    except ValueError:
        return None
    if url.scheme != "file" or not path.startswith("/"):
        return None
    return None if any(unicodedata.category(each) == "Cc" for each in path) else path


MOST_ADDRESS = 2048
"""How long a link's address may be, in characters, for the popup to spell it out."""

_UNSEEN = {"Cc", "Cf", "Zs", "Zl", "Zp", "Co", "Cn", "Cs"}
"""What a link's address may not hold, Unicode's categories: controls, C0, C1 and DEL; the format
characters, such as the bidi controls that turn text around and the zero-width ones; spaces and
the line and paragraph separators; private-use, unassigned and surrogate code points. Each would
make it read as other than it is, or not be seen."""


@dataclass(frozen=True)
class Judged:
    """What `judge` makes of a link's address: `funny`, what is wrong with it as the user reads
    it, which nothing spells out; or, when that is None, `host`, with its port if any, to set
    apart, and the address to spell out."""

    address: str
    funny: str | None
    host: str = ""


def judge(address: str) -> Judged:
    """Whether a link that a program set, behind any text, may be spelled out and opened:
    anything funny in its address, and it is neither (D_terminal_links). Funny is a character
    that is unseen or turns text around, `_UNSEEN`; a scheme other than `http` and `https`; a user
    name before the host, as in `https://github.com@evil.example/`; a host beyond ASCII, which may
    look like another; no host, or a port that is no number; more than MOST_ADDRESS characters. A
    `file:` address is a file's in the VM, where it opens, so its host doesn't count
    (D_open_paths)."""
    if any(unicodedata.category(character) in _UNSEEN for character in address):
        return Judged(address, "This link has control, bidi or invisible characters in it")
    if len(address) > MOST_ADDRESS:
        return Judged(address, "This link is too long to show")
    try:
        url = urlsplit(address)
        port = url.port
    except ValueError:
        return Judged(address, "This link has a host or a port that isn't one")
    if file_path(address) is not None:
        return Judged(address, None, "A file in the VM")
    if url.scheme not in ("http", "https"):
        return Judged(address, "This link is no web page's: Horda opens only http and https")
    if url.username is not None or url.password is not None:
        return Judged(address, "This link names a user before its host, which can hide the host")
    if not url.hostname:
        return Judged(address, "This link names no host")
    if not url.hostname.isascii():
        return Judged(address, "This link's host has letters beyond ASCII, which can look alike")
    host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname  # IPv6's, as written
    return Judged(address, None, host if port is None else f"{host}:{port}")


def local_app(address: str) -> tuple[str, int, str] | None:
    """The scheme, the port and the rest of the address, from its path on, if it is an app's in
    the VM itself, at `localhost` or a loopback or unspecified address, as the VM names itself:
    `http://localhost:5173/` or `http://0.0.0.0:8080`. None for any other address. The port is
    checked to be one: it is all of the address that goes into a command (D_app_ports)."""
    try:
        url = urlsplit(address)
        port = url.port
    except ValueError:
        return None
    if url.scheme not in ("http", "https") or url.hostname is None:
        return None
    if url.hostname != "localhost":
        try:
            ip = ipaddress.ip_address(url.hostname)
        except ValueError:
            return None
        if not (ip.is_loopback or ip.is_unspecified):
            return None
    if port is None:
        port = 443 if url.scheme == "https" else 80
    if not 0 < port < 65536:
        return None
    rest = url.path or "/"
    if url.query:
        rest += f"?{url.query}"
    if url.fragment:
        rest += f"#{url.fragment}"
    return url.scheme, port, rest


def _wrapped(upper: Sequence[str], lower: Sequence[str]) -> bool:
    """Whether a path could go on from the end of one line to the start of the next, as a program
    wraps it that leaves a margin, WRAP_MARGIN at most on the right and any on the left."""
    last = next((x for x in reversed(range(len(upper))) if upper[x].strip()), -1)
    first = next((data for data in lower if data.strip()), "")
    near = last >= len(upper) - WRAP_MARGIN
    return near and bool(_ONE.fullmatch(upper[last]) and _ONE.fullmatch(first))


def _find(
    pattern: re.Pattern[str], cells: Row, lines: range, column: int, line: int
) -> Link | None:
    """What the pattern finds at this cell in these lines, read as one, as if the spaces at their
    ends and starts, where they meet, weren't there."""
    text: list[str] = []
    owners: list[tuple[int, int]] = []
    """For each character of `text`, its cell, as (line, column)."""
    hit = -1
    for at in lines:
        shown = cells(at)
        filled = [x for x, data in enumerate(shown) if data.strip()]
        start = filled[0] if filled and at != lines[0] else 0
        for x, data in enumerate(shown[start:], start):
            if at != lines[-1] and x > filled[-1]:
                break
            if (x, at) == (column, line):
                # The right half of a wide character is the character's.
                hit = len(text) if data else len(text) - 1
            text.extend(data)
            owners.extend([(at, x)] * len(data))
    for found in pattern.finditer("".join(text)):
        address = _trim(found.group())
        begin, end = found.start(), found.start() + len(address)
        if begin <= hit < end:
            return Link(address, _spans(owners[begin:end], cells))
    return None


def _trim(address: str) -> str:
    """Without what text puts around it, as Alacritty's post-processing does: from a closing
    bracket that no bracket before it opened, as in `(see https://…)` or Markdown's `[a](https://…)`,
    and the marks of _TRAILING at its end."""
    opened = dict.fromkeys(_CLOSING.values(), 0)
    for at, character in enumerate(address):
        if character in opened:
            opened[character] += 1
        elif character in _CLOSING:
            if not opened[_CLOSING[character]]:
                address = address[:at]
                break
            opened[_CLOSING[character]] -= 1
    return address.rstrip(_TRAILING)


def _spans(
    owners: Sequence[tuple[int, int]], cells: Callable[[int], Sequence[str]]
) -> tuple[tuple[int, int, int], ...]:
    """The cells of these characters, line by line, with the right half of a wide one at the end."""
    columns: dict[int, list[int]] = {}
    for line, column in owners:
        columns.setdefault(line, []).append(column)
    spans = []
    for line, taken in columns.items():
        end = max(taken) + 1
        row = cells(line)
        if end < len(row) and row[end] == "":
            end += 1
        spans.append((line, min(taken), end))
    return tuple(spans)
