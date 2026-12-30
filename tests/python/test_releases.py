"""Whether Horda says that a newer one is out: its versions, and the whole window with GitHub's part
played here. See D_release_check."""

import re
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from horda import about, releases, state
from horda.releases import order
from horda.ui import preferences
from horda.ui.window import Window
from tests.python.test_about import open_about
from tests.python.test_window import preferences_switch
from tests.support.desktop import wait_until
from tests.support.window import (
    about_dialog,
    button,
    focus,
    has_keys,
    labels,
    labels_in,
    preferences_closed,
)


class GitHub:
    """Sends whoever asks for the newest release on to the page of its tag, as GitHub does."""

    def __init__(self) -> None:
        self.newest: str | None = "0.3"
        """The tag; None while GitHub is down."""
        self.asked: list[str] = []
        """Each request, by its method."""
        github = self

        class Answers(BaseHTTPRequestHandler):
            def do_HEAD(self) -> None:
                github.asked.append(self.command)
                self.send_response(503 if github.newest is None else 302)
                if github.newest is not None:
                    tag = f"/mvysny/horda/releases/tag/{github.newest}"
                    self.send_header("Location", f"{github.address}{tag}")
                self.end_headers()

            def log_message(self, *said: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Answers)
        self.address = f"http://127.0.0.1:{self._server.server_port}"
        self.latest = f"{self.address}/mvysny/horda/releases/latest"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> Iterator[GitHub]:
    served = GitHub()
    monkeypatch.setattr(releases, "LATEST", served.latest)
    yield served
    served.stop()


@pytest.fixture
def runs(tmp_path, monkeypatch):
    """Makes the next window a Flatpak's, of this version."""

    def of(version: str) -> None:
        built = tmp_path / "version"
        built.write_text(f"{version} (1a2b3c4, 2026-12-28)\n")
        monkeypatch.setattr(about, "BUILT", built)

    return of


def notice(window: Window) -> str | None:
    """What Projects says of a newer release."""
    return next(
        (said for said in labels_in(window) if re.fullmatch(r"Horda \S+ is out", said)), None
    )


def test_versions_come_in_order():
    ordered = ["0.2", "0.3.dev0", "0.3", "0.3.1.dev0", "0.3.1", "0.4.dev0", "0.9", "0.10", "1.0"]
    orders = [order(version) for version in ordered]
    assert None not in orders
    assert orders == sorted(orders) and len(set(orders)) == len(orders)


def test_what_is_no_version_has_no_order():
    wrong = ["", "3", "v0.3", "0.3-1", "0.3.1.2", "0.3.dev1", "0.3\n", "0.٣", "0." + "9" * 5000]
    for text in wrong:
        assert order(text) is None, text


def test_the_checkouts_version_is_one():
    said = (about.ROOT / "pyproject.toml").read_text()
    version = re.search(r'^version = "(.*)"$', said, re.MULTILINE)
    assert version is not None and order(version[1]) is not None


def test_projects_says_that_a_newer_horda_is_out(hosts, open_window, desktop, github, runs):
    hosts.vm("tower", "web")  # with a host, the browser's stand-in has a folder to write to
    runs("0.2")
    window = open_window()
    wait_until(lambda: notice(window) == "Horda 0.3 is out")
    assert github.asked == ["HEAD"]
    # The keys reach its button, before the preferences'.
    button(window, "Preferences").setFocus()
    desktop.press("Shift+Tab")
    wait_until(lambda: focus() is button(window, "See the Release"))
    desktop.press("Enter")
    opened = hosts.root / "opened"
    wait_until(opened.exists)
    assert opened.read_text() == f"open {github.latest}\n"
    assert "Horda 0.3 is out" in open_about(window, desktop)


@pytest.mark.parametrize("version", ["0.3", "0.3.1", "0.4.dev0"])
def test_says_nothing_of_a_release_that_is_not_newer(
    hosts, open_window, desktop, github, runs, version
):
    runs(version)
    window = open_window()
    lines = open_about(window, desktop)
    dialog = about_dialog(window)
    assert dialog is not None
    wait_until(lambda: "No newer release is out" in labels_in(dialog), instead=lambda: lines)
    assert notice(window) is None


def test_a_build_on_the_way_to_a_release_is_older_than_it(hosts, open_window, github, runs):
    runs("0.3.dev0")
    window = open_window()
    wait_until(lambda: notice(window) == "Horda 0.3 is out")


def test_a_checkout_asks_nobody(hosts, open_window, desktop, github):
    window = open_window()
    lines = open_about(window, desktop)
    assert not any("release" in line for line in lines)
    assert (github.asked, notice(window)) == ([], None)


def test_asks_again_after_it_failed_but_once_a_day_after_an_answer(
    hosts, open_window, desktop, github, runs, monkeypatch
):
    monkeypatch.setattr(releases, "TICK_SECONDS", 0.1)
    runs("0.2")
    github.newest = None
    window = open_window()
    open_about(window, desktop)
    dialog = about_dialog(window)
    assert dialog is not None
    problem = "Couldn't look for a newer release: curl: (22)"
    wait_until(lambda: any(line.startswith(problem) for line in labels_in(dialog)))
    assert notice(window) is None
    desktop.press("Escape")
    wait_until(lambda: about_dialog(window) is None and has_keys(window))
    github.newest = "0.3"
    wait_until(lambda: notice(window) == "Horda 0.3 is out")
    asked = len(github.asked)
    time.sleep(0.5)
    assert len(github.asked) == asked
    # A day later.
    github.newest = "0.3.1"
    monkeypatch.setattr(releases, "DAY_SECONDS", 0)
    wait_until(lambda: notice(window) == "Horda 0.3.1 is out")


def test_an_answer_that_names_no_version_is_a_problem(hosts, open_window, desktop, github, runs):
    runs("0.2")
    github.newest = "<b>9.9</b>"
    window = open_window()
    open_about(window, desktop)
    dialog = about_dialog(window)
    assert dialog is not None
    said = "Couldn't look for a newer release: GitHub named no version"
    wait_until(lambda: said in labels_in(dialog))
    assert notice(window) is None


def test_the_preferences_turn_it_off_and_on(hosts, open_window, desktop, github, runs, state_path):
    runs("0.2")
    window = open_window()
    wait_until(lambda: notice(window) is not None)
    switch = preferences_switch(window, desktop, preferences.RELEASES)
    assert switch.isChecked()
    desktop.press(" ")
    wait_until(lambda: not switch.isChecked())
    assert not state.read(state_path).look_for_releases
    desktop.press("Escape")
    preferences_closed(window)
    assert notice(window) is None
    # Nor does the next start ask.
    asked = len(github.asked)
    later = open_window()
    assert "Looking for newer releases is off" in open_about(later, desktop)
    assert len(github.asked) == asked
    desktop.press("Escape")
    wait_until(lambda: about_dialog(later) is None and has_keys(later))
    preferences_switch(later, desktop, preferences.RELEASES)
    desktop.press(" ")
    wait_until(lambda: notice(later) == "Horda 0.3 is out", instead=lambda: labels(later))
    assert state.read(state_path).look_for_releases
