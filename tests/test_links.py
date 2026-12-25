"""The addresses of an app in the VM itself, what is funny about a link, and the paths of files
that a terminal shows."""

from collections.abc import Sequence

import pytest

from horda.links import MOST_ADDRESS, judge, local_app, path_at


@pytest.mark.parametrize(
    ("shown", "app"),
    [
        ("http://localhost:5173/", ("http", 5173, "/")),
        ("http://127.0.0.1:8080/app?x=1#top", ("http", 8080, "/app?x=1#top")),
        ("http://127.0.0.2:8080", ("http", 8080, "/")),
        ("https://[::1]:8443", ("https", 8443, "/")),
        ("http://0.0.0.0:3000/x", ("http", 3000, "/x")),
        ("http://[::]:3000/x", ("http", 3000, "/x")),
        ("http://localhost/", ("http", 80, "/")),
        ("https://LOCALHOST", ("https", 443, "/")),
        ("http://user:secret@localhost:8080/a", ("http", 8080, "/a")),
    ],
)
def test_knows_an_app_in_the_vm_itself(shown, app):
    assert local_app(shown) == app


@pytest.mark.parametrize(
    "shown",
    [
        "http://example.com:8080/",
        "http://192.168.122.5:8080/",
        "http://localhost.example.com:8080/",
        "http://127.0.0.1@example.com:8080/",
        "http://localhost:0/",
        "http://localhost:65536/",
        "http://localhost:x/",
        "ftp://localhost:21/",
    ],
)
def test_any_other_address_is_no_app_in_the_vm(shown):
    assert local_app(shown) is None


@pytest.mark.parametrize(
    ("address", "host"),
    [
        ("https://github.com/owner/repo/pull/11", "github.com"),
        ("http://example.com:8080/a?b=c#d", "example.com:8080"),
        ("https://[::1]:5173/", "[::1]:5173"),
        ("https://xn--80ak6aa92e.com/", "xn--80ak6aa92e.com"),
        ("https://example.com/čaj/日本", "example.com"),
        ("file:///tmp/a%20b.png", "A file in the VM"),
        ("file://web/tmp/a.png", "A file in the VM"),
    ],
)
def test_a_link_with_nothing_funny_shows_its_host(address, host):
    judged = judge(address)
    assert (judged.funny, judged.host, judged.address) == (None, host, address)


@pytest.mark.parametrize(
    ("address", "funny"),
    [
        ("https://example.com/\u202egnp.exe", "control, bidi or invisible"),
        ("https://exa\u200bmple.com/", "control, bidi or invisible"),
        ("https://example.com/\x1b[2J", "control, bidi or invisible"),
        ("https://example.com/\x85", "control, bidi or invisible"),
        ("https://example.com/a b", "control, bidi or invisible"),
        ("https://example.com/\ue000", "control, bidi or invisible"),
        ("https://example.com/" + "a" * MOST_ADDRESS, "too long"),
        ("file:", "no web page's"),
        ("file:///tmp/a%0Ab", "no web page's"),
        ("javascript:alert(1)", "no web page's"),
        ("mailto:someone@example.com", "no web page's"),
        ("https://github.com@evil.example/", "user before its host"),
        ("https://user:secret@example.com/", "user before its host"),
        ("https://\u0435xample.com/", "beyond ASCII"),  # a Cyrillic e
        ("https:///path", "no host"),
        ("https://example.com:http/", "isn't one"),
    ],
)
def test_a_link_with_anything_funny_is_neither_shown_nor_opened(address, funny):
    judged = judge(address)
    assert judged.funny is not None and funny in judged.funny
    assert judged.host == ""


def paths(lines: Sequence[str], column: int, line: int, columns: int = 40) -> tuple[str, ...]:
    """What the path at this cell may read as; nothing if none is there."""
    rows = [list(text) + [" "] * (columns - len(text)) for text in lines]
    found = path_at(lambda at: rows[at], len(rows), column, line)
    return () if found is None else found.paths


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("The picture is at /tmp/claude/a.png.", "/tmp/claude/a.png"),
        ("Read(/tmp/claude/a.png)", "/tmp/claude/a.png"),
        ("[a](/tmp/claude/a.png)", "/tmp/claude/a.png"),
        ("`~/work/shop/a.py`", "~/work/shop/a.py"),
        ("in ~/.bashrc, or", "~/.bashrc"),
        ("/srv/a.py:42:5: error", "/srv/a.py:42:5"),
        ("at:/srv/a.py", "/srv/a.py"),
        ("│/srv/a.py│", "/srv/a.py"),
        ("/srv/a #1.png", "/srv/a"),
        ("file:///srv/a%20b.png", "file:///srv/a%20b.png"),
        ("see horda/links.py:12.", "horda/links.py:12"),
        ("horda/links.py:12:5: error", "horda/links.py:12:5"),
        ("horda/links.py:12:import re", "horda/links.py:12"),
        ("Update(README.md)", "README.md"),
        ("edit README.md:35, then", "README.md:35"),
        ("--file=../shop/a.py", "../shop/a.py"),
        ("in .gitignore.", ".gitignore"),
        ("run bin/check now", "bin/check"),
    ],
)
def test_finds_the_path_of_a_file(text, shown):
    assert paths([text], text.index(shown) + 4, 0, 60) == (shown,)


@pytest.mark.parametrize(
    "text",
    [
        "run /clear now",
        "Done. Python 3.14 is at 12:30...",
        "localhost:8080",
        "a folder/ and a lone / too",
        "//example.com/a",
        "https://a.b/c/d",
    ],
)
def test_what_only_looks_a_bit_like_a_path_is_none(text):
    assert not any(paths([text], column, 0) for column in range(len(text)))


def test_a_path_may_go_on_in_the_next_line_after_a_margin():
    # As Claude Code wraps a path longer than its line, two cells in, and short of the edge. Whether
    # it goes on there only the VM knows: so both, from either line.
    lines = ["  It is at", "  /tmp/claude-1000/47f56d67-a777/s", "  cratchpad/a.png. Look at it."]
    whole = "/tmp/claude-1000/47f56d67-a777/scratchpad/a.png"
    assert paths(lines, 5, 1) == (whole, "/tmp/claude-1000/47f56d67-a777/s")
    assert paths(lines, 5, 2) == (whole, "cratchpad/a.png")
    assert paths(lines, 22, 2) == ()
    # One that ends well before the edge ends there.
    assert paths(["see /tmp/a/b.png", "  or not"], 6, 0) == ("/tmp/a/b.png",)
    # Relative too, but the end of a sentence and the start of the next are no name.
    lines = ["  " + "a" * 30 + "/link", "  s.py:12 has it"]
    assert paths(lines, 5, 0) == ("a" * 30 + "/links.py:12", "a" * 30 + "/link")
    lines = ["  It is a sentence that ends at the end.", "  Another one"]
    assert not paths(lines, 37, 0) and not paths(lines, 4, 1)


def test_a_wide_character_takes_two_cells():
    # As screen_rows has it: the character, and an empty cell for its right half.
    cells = ["漢", "", " ", *"/srv/", "字", "", " ", "x"]
    found = path_at(lambda _: cells, 1, 3, 0)
    assert found is not None
    assert (found.paths, found.spans) == (("/srv/字",), ((0, 3, 10),))
    # Its right half is the character's.
    assert path_at(lambda _: cells, 1, 9, 0) == found
    assert path_at(lambda _: cells, 1, 1, 0) is None
