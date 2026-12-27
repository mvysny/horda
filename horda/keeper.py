"""Which program keeps the terminals in the VMs, tmux or herdr-core: the preferences' choice, one
for all of Horda, see D_herdr_core."""

from collections.abc import Callable
from dataclasses import replace
from enum import Enum
from pathlib import Path
from typing import Protocol

from horda import herdr, shell, state
from horda.shell import Program, Session


class Keeper(Protocol):
    """What a terminal and those who look into it need of the program that keeps it: the `sh`
    commands of horda.shell, which says what each is, for tmux; horda.herdr has them for herdr-core.
    The exit statuses are horda.shell's for both."""

    NAME: str
    HISTORY: int
    LIST_COMMAND: str

    def parse_sessions(self, output: str) -> list[Session]: ...
    def own(self, mark: str, program: Program | None = None) -> str: ...
    def create(
        self,
        folder: str,
        follow: str | None,
        mark: str,
        program: Program | None = None,
        group: str = "",
    ) -> str: ...
    def ends_at_logout(self, output: str) -> bool: ...
    def attach(self, target: str) -> str: ...
    def pane_folder(self, target: str) -> str: ...
    def running(self, target: str) -> str: ...
    def end(self, target: str, whatever_runs: bool) -> str: ...


class Kind(Enum):
    """The programs, by their names in the state file."""

    TMUX = "tmux"
    HERDR = "herdr-core"


_KEEPERS: dict[Kind, Keeper] = {Kind.TMUX: shell, Kind.HERDR: herdr}


class Kept:
    """What keeps the terminals that are listed and made from now on; kept in the state file. One
    that this Horda doesn't know is tmux. `on_change` is called once another was picked. Raises
    StateError if the file is unusable."""

    def __init__(self, state_path: Path, on_change: Callable[[], None]) -> None:
        self._path = state_path
        self._on_change = on_change
        saved = state.read(state_path).terminals_in
        self.kind = next((kind for kind in Kind if kind.value == saved), Kind.TMUX)

    @property
    def by(self) -> Keeper:
        return _KEEPERS[self.kind]

    def set_kind(self, kind: Kind) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if kind is self.kind:
            return
        self.kind = kind
        self._on_change()
        state.update(self._path, lambda saved: replace(saved, terminals_in=kind.value))
