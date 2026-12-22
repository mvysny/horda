"""What a project's first tab is: the preferences' choice, see D_first_tab."""

from dataclasses import replace
from enum import Enum
from pathlib import Path

from horda import state


class Kind(Enum):
    """What a project opens with, by its name in the state file."""

    IDE = "ide"
    TERMINAL = "terminal"
    CLAUDE = "claude"


class FirstTab:
    """What a project that has no tabs yet opens with, a worktree too; kept in the state file. It
    counts from the next project on. A kind that this Horda doesn't know is the IDE. Raises
    StateError if the file is unusable."""

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        saved = state.read(state_path).first_tab
        self.kind = next((kind for kind in Kind if kind.value == saved), Kind.IDE)

    def set_kind(self, kind: Kind) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if kind is self.kind:
            return
        self.kind = kind
        state.update(self._path, lambda saved: replace(saved, first_tab=kind.value))
