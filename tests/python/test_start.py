"""Horda's start, `horda/__main__.py`, in a process of its own as `bin/horda` is, on the tests'
compositor; and how its window comes back."""

import json
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt

from tests.support.desktop import wait_until

CHECKOUT = Path(__file__).parents[2]

# In place of Qt's loop: runs it until the window has the focus, then again once it isn't maximized.
LOOK = """
import json, time
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
from horda.ui.window import Window
from horda import __main__

painted = []
paint = Window.paintEvent


def paint_event(window, event):
    painted.append(window.size().toTuple())
    paint(window, event)


def run(app):
    def until(condition):
        end = time.monotonic() + 20
        while not condition() and time.monotonic() < end:
            loop = QEventLoop()
            QTimer.singleShot(10, loop.quit)
            loop.exec()

    window = next(each for each in app.topLevelWidgets() if isinstance(each, Window))
    until(lambda: window.isActiveWindow() and painted)
    whole = [each.toTuple() for each in (window.screen().size(), window.pos())]
    first, margins = painted[0], window.layout().contentsMargins().left()
    window.showNormal()
    until(lambda: not window.isMaximized() and window.size() != window.screen().size())
    print(json.dumps([whole[0], first, margins, window.size().toTuple()]))
    window.close()
    return 0


Window.paintEvent = paint_event
QApplication.exec = run
__main__.main()
"""


def test_horda_starts_maximized_from_its_first_frame(hosts, tmp_path, monkeypatch):
    kept = tmp_path / "kept"
    (kept / "horda").mkdir(parents=True)
    # Of no host, and it asks GitHub for no release.
    said = {"hosts": [], "look_for_releases": False, "pages_use_gpu": False}
    (kept / "horda/state.json").write_text(json.dumps(said))
    monkeypatch.setenv("XDG_STATE_HOME", str(kept))
    monkeypatch.setenv("PYTHONPATH", str(CHECKOUT))
    started = subprocess.Popen(
        [sys.executable, "-c", LOOK], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    wait_until(lambda: started.poll() is not None, 60)
    out, err = started.communicate()
    assert started.returncode == 0, err
    screen, first, margin, then = json.loads(out.splitlines()[-1])
    assert first == screen and margin == 0
    assert then == [1360, 800]


def test_a_minimized_window_comes_back_as_large_as_it_was(hosts, open_window):
    """As a later start of Horda or a notification brings it back."""
    window = open_window()
    window.showMaximized()
    wait_until(lambda: window.size() == window.screen().size())
    window.showMinimized()
    # At once: Qt's Wayland says it is minimized only until mutter answers.
    assert window.isMinimized()
    window.come_forward("")
    assert not window.isMinimized() and window.windowState() & Qt.WindowState.WindowMaximized
    window.showNormal()
    wait_until(lambda: not window.isMaximized() and window.size() != window.screen().size())
