"""Whether a newer Horda is out than the one that runs: see D_release_check."""

import logging
import re
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from horda import process, state

LATEST = "https://github.com/mvysny/horda/releases/latest"
"""The page of the newest release: GitHub sends whoever asks for it on to the page of its tag."""

DAY_SECONDS = 24 * 3600
"""How long an answer counts, also one that came before a suspend."""

TICK_SECONDS = 3600
"""How often Horda sees whether it should ask, so how soon it asks again after it failed."""

_CURL = (
    *("curl", "--silent", "--show-error", "--fail", "--head", "--max-time", "30"),
    *("--output", "/dev/null", "--write-out", "%{redirect_url}"),
)
"""Prints the address that a page sends one on to, without going there."""

_VERSION = re.compile(r"(\d{1,4})\.(\d{1,4})(?:\.(\d{1,4}))?(\.dev0)?", re.ASCII)


def order(version: str) -> tuple[int, int, int, bool] | None:
    """What versions compare by: `0.3.dev0`, on the way to 0.3, is before `0.3`, then come `0.3.1`
    and `0.10`. None if it is no version as RELEASING.md has them."""
    found = _VERSION.fullmatch(version)
    if found is None:
        return None
    major, minor, bugfix, dev = found.groups()
    return int(major), int(minor), int(bugfix or 0), dev is None


class Releases(QObject):
    """Asks GitHub for the newest release at Horda's start and then once a day, until the user turns
    it off in the preferences, which the state file keeps. It fetches a version number, never a
    release.

    `installed` is the version of the Flatpak that runs; None in a checkout, which git updates, and
    which never asks. Raises StateError if the state file is unusable.
    """

    changed = Signal()
    """`newer` or `said` may be another now."""

    def __init__(self, state_path: Path, installed: str | None) -> None:
        super().__init__()
        self._path = state_path
        self._installed = order(installed) if installed is not None else None
        self.on = state.read(state_path).look_for_releases
        """Whether it asks."""
        self.newer: str | None = None
        """The version of the newest release, if it is newer than the one that runs."""
        self._problem = ""
        """Why the last try failed."""
        self._asking = False
        self._answered_at: float | None = None
        """When GitHub last named a release, by the clock that goes on in a suspend."""
        self._tick = QTimer(self, interval=round(TICK_SECONDS * 1000))
        self._tick.timeout.connect(self._look)
        self._tick.start()
        self._look()

    @property
    def said(self) -> str:
        """For About, in a line; empty in a checkout."""
        if self._installed is None:
            return ""
        if not self.on:
            return "Looking for newer releases is off"
        if self.newer is not None:
            return f"Horda {self.newer} is out"
        if self._problem:
            return f"Couldn't look for a newer release: {self._problem}"
        return "Looking for a newer release …" if self._asking else "No newer release is out"

    def set_on(self, on: bool) -> None:
        """Asks at once if turned on. If it can't be kept, raises StateError or OSError, and it
        lasts until Horda ends."""
        if on == self.on:
            return
        self.on = on
        self.newer, self._problem, self._answered_at = None, "", None
        self._look()
        self.changed.emit()
        state.update(self._path, lambda saved: replace(saved, look_for_releases=on))

    def _look(self) -> None:
        if self._installed is None or not self.on or self._asking:
            return
        if self._answered_at is not None and _now() - self._answered_at < DAY_SECONDS:
            return
        self._asking = True
        process.ask([*_CURL, LATEST], self._answered)

    def _answered(self, answer: process.Answer) -> None:
        self._asking = False
        if not self.on:
            return
        version = answer.output.decode(errors="replace").rpartition("/releases/tag/")[2]
        newest = order(version)
        if answer.error is not None or newest is None:
            self._problem = answer.error or "GitHub named no version"
            logging.getLogger(__name__).warning("no newest release: %s", self._problem)
        else:
            self._problem, self._answered_at = "", _now()
            assert self._installed is not None  # else it never asks
            self.newer = version if newest > self._installed else None
        self.changed.emit()


def _now() -> float:
    return time.clock_gettime(time.CLOCK_BOOTTIME)
