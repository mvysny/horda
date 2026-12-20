"""What horda.mac does, on a Mac, and what the rest of Horda takes for granted there: each a guess
of the skeleton's until it passes here (design/ideas/macos-host.md)."""

import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import shiboken6
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWebEngineWidgets import QWebEngineView

from horda.host import HOST
from horda.mac import Mac
from horda.terminal import Program
from horda.ui.window import Window

COLUMNS, LINES = 80, 24

PAGE = QColor(0, 128, 255)
"""A page's colour, which no page has before it is drawn."""


def wait_until(
    condition: Callable[[], object],
    seconds: float = 5,
    instead: Callable[[], object] | None = None,
) -> None:
    """Runs Qt's loop until the condition holds; fails if it never does, saying what there was
    `instead`, if given."""
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, (
            "waited in vain" if instead is None else f"waited in vain, there was {instead()!r}"
        )
        loop = QEventLoop()
        QTimer.singleShot(5, loop.quit)
        loop.exec()


def test_this_computer_is_a_mac():
    assert isinstance(HOST, Mac)


def test_the_terminals_font_is_one_that_the_mac_has():
    family, _, _ = HOST.fallback_font.rpartition(" ")
    assert QFontDatabase.hasFamily(family)


def test_a_terminals_program_is_told_ended_with_its_status():
    """Through the kqueue that Qt's notifier watches on Cocoa's loop."""
    ended: list[int] = []
    program = Program(COLUMNS, LINES, lambda data: None, ended.append)
    program.start(["sh", "-c", "sleep 0.2; exit 3"])
    wait_until(lambda: ended)
    assert os.waitstatus_to_exitcode(ended[0]) == 3


def test_a_program_that_ended_before_it_was_watched_is_told_of_at_once():
    pid = os.posix_spawnp("true", ["true"], os.environ)
    while _state(pid) != "Z":  # ended, and not reaped
        time.sleep(0.05)
    told: list[bool] = []
    HOST.watch_end(pid, lambda: told.append(True))
    wait_until(lambda: told)
    os.waitpid(pid, 0)


def test_the_pty_is_its_programs_controlling_terminal():
    printed = bytearray()
    ended: list[int] = []
    program = Program(COLUMNS, LINES, printed.extend, ended.append)
    # In a subshell: a redirection that fails would end the shell itself.
    said = "if (true >/dev/tty) 2>/dev/null; then echo has-one; else echo has-none; fi"
    program.start(["sh", "-c", said])
    wait_until(lambda: ended)
    assert b"has-one" in printed, bytes(printed)


def test_a_resize_reaches_the_program():
    """As ssh learns of it, and the VM's tmux follows the tab's size: SIGWINCH, which the
    terminal's own process group gets."""
    printed = bytearray()
    program = Program(COLUMNS, LINES, printed.extend, lambda status: None)
    program.start(["sh", "-c", "trap 'stty size' WINCH; echo ready; while :; do sleep 0.1; done"])
    wait_until(lambda: b"ready" in printed)
    program.resize(100, 30, 0, 0)
    wait_until(lambda: b"30 100" in printed)
    program.close()


def test_the_window_opens_and_closes(tmp_path: Path):
    window = Window(tmp_path / "state.json")
    window.show()
    wait_until(lambda: window.windowHandle() is not None and window.windowHandle().isExposed())
    window.close()
    window.deleteLater()
    wait_until(lambda: not shiboken6.isValid(window))


def test_a_page_is_drawn_in_a_process_of_chromiums_own():
    """By Qt WebEngine's helper from Homebrew's qtwebengine, with the GPU, as Horda's pages are
    unless the user turns it off (horda.gpu), on Cocoa's loop."""
    view = QWebEngineView()
    loaded: list[bool] = []
    view.loadFinished.connect(loaded.append)
    view.resize(200, 100)
    view.show()
    view.setHtml(f"<body style='margin: 0; background: {PAGE.name()}'></body>")
    wait_until(lambda: loaded, seconds=30)
    assert loaded == [True]
    pid = view.page().renderProcessPid()
    assert pid > 0
    assert "QtWebEngineProcess" in _ps(pid, "command")
    # Near, not equal: the grab may come through the display's colour space.
    wait_until(
        lambda: _near(view.grab().toImage().pixelColor(100, 50), PAGE),
        seconds=30,
        instead=lambda: view.grab().toImage().pixelColor(100, 50).name(),
    )
    view.close()
    view.deleteLater()
    wait_until(lambda: not shiboken6.isValid(view))


def _state(pid: int) -> str:
    """The first letter of what `ps` says of the process's state: Z for one that ended."""
    return _ps(pid, "stat")[:1]


def _ps(pid: int, field: str) -> str:
    """What `ps` says of the process in one of its fields."""
    said = subprocess.run(["ps", "-o", f"{field}=", "-p", str(pid)], capture_output=True, text=True)
    return said.stdout.strip()


def _near(colour: QColor, to: QColor) -> bool:
    return all(abs(a - b) <= 24 for a, b in zip(colour.getRgb()[:3], to.getRgb()[:3], strict=True))
