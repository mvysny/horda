"""What Horda needs of this computer that Linux and a Mac each do their own way, one class for each:
`HOST` is this computer's, `horda.linux.Linux` or `horda.mac.Mac`, and only it calls what one of
them alone has. What Qt or Python do alike on both stays where it is used. See D_host."""

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from horda.sandbox import Problem
from horda.tab_keys import Keys


class Notices(Protocol):
    """A bell's desktop notification while Horda's window doesn't have the focus, and the
    preferences' switches for it, as Linux's `horda.notices.Notices` has them."""

    on: bool
    critical: bool

    def set_on(self, on: bool) -> None: ...

    def set_critical(self, on: bool) -> None: ...

    def send(self, key: object, title: str, body: str, on_click: Callable[[str], None]) -> None: ...

    def withdraw(self) -> None: ...

    def end(self) -> None: ...


class Host(Protocol):
    fallback_font: str
    """The terminals' font until the user picks one, as Pango describes it, from a family that
    every such computer has."""

    keys: Keys
    """Horda's own keys, as this system's apps have theirs, see D_keys."""

    def watch_wake(self, on_woken: Callable[[], None]) -> Callable[[], None]:
        """Calls `on_woken` each time this computer has woken up from a suspend, on the main loop.
        Returns what stops it. Where it can't tell, it never calls."""
        ...

    def watch_end(self, pid: int, on_ended: Callable[[], None]) -> None:
        """Calls `on_ended` once, on the main loop, once the child `pid` ended; reaping it is the
        caller's. Raises OSError."""
        ...

    def notices(self, state_path: Path, app_id: str, on_problem: Callable[[str], None]) -> Notices:
        """The bell's notifications, named by `app_id`, the desktop's name for Horda; `on_problem`
        gets why one couldn't be shown. Raises StateError if the state file is unusable."""
        ...

    def sandbox_problem(self, pid: int) -> Problem | None:
        """What a page's process `pid` lacks of Chromium's sandbox; None if it lacks nothing, or if
        this computer can't tell."""
        ...

    def write_launcher(self, app_id: str) -> None:
        """What the desktop knows Horda by, before its window is shown: its name, its icon and how
        to start it. Raises OSError."""
        ...


# Each run of mypy sees one of them, as on that system alone: tests/check runs it for both.
if sys.platform == "darwin":
    from horda.mac import Mac as _ThisComputer
else:
    from horda.linux import Linux as _ThisComputer

HOST: Host = _ThisComputer()
