"""The groups that the tabs come in: a folder's, or a VM's own; the order of the groups; and the two
letters that stand for one where there is no room for its name."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QTextBoundaryFinder


@dataclass(frozen=True)
class Group:
    """The tabs of a folder in a VM: its code-server, lazygit, Claude Code and terminals. Or the
    VM's own, with `folder` empty: its terminals in the home folder and from the root, and its
    Orca. See D_tab_groups.

    `folder` is below the home folder, as the VM said it: plain text, never markup."""

    vm: str
    """The VM's id."""
    folder: str = ""

    @staticmethod
    def of(vm: str, folder: str) -> "Group":
        """The group that a tab opened in this folder goes to, if no tab says otherwise: the home
        folder and those from the root go to the VM's own."""
        return Group(vm, "" if folder.startswith("/") else folder)

    @property
    def own(self) -> bool:
        """Whether it is the VM's own group."""
        return not self.folder

    @property
    def name(self) -> str:
        """The folder's own name, as its label shows it."""
        return self.folder.rsplit("/", 1)[-1]


def arranged(groups: Sequence[Group], holder: Mapping[Group, Group]) -> list[Group]:
    """The groups in the order the tabs show them, given in the order they came.

    The folders' in the order they came, and the VMs' own last, as their tabs are visited least and
    would take the first digits. A group inside another's folder, as a worktree is inside its
    project's, right after that one, or while that one has no tabs, after the first of those
    inside it; `holder` has these.
    """
    came = {group: place for place, group in enumerate(groups)}
    stands_in: dict[Group, int] = {}
    for group in groups:
        if group in holder and holder[group] not in came:
            stands_in.setdefault(holder[group], came[group])

    def place(group: Group) -> tuple[int, int, int, int]:
        if group.own:
            return 1, came[group], 0, 0
        outer = holder.get(group)
        if outer is not None:
            first = came[outer] if outer in came else stands_in[outer]
            return 0, first, 1, came[group]
        return 0, came[group], 0, 0

    return sorted(groups, key=place)


def monogram(name: str) -> str:
    """Two letters for a name, which may be the VM's, so anything: the initials of its first two
    words, as `hg` for `horda-gateway`, or the first two characters of its only one, lower case.
    A character is what a reader takes for one, such as an emoji of several code points."""
    words = [word for word in re.split(r"[-_.\s]+", name) if word]
    if len(words) > 1:
        return (_first(words[0], 1) + _first(words[1], 1)).lower()
    return _first(words[0] if words else name.strip(), 2).lower() or "?"


def _first(text: str, count: int) -> str:
    """The first `count` characters, by Unicode's grapheme clusters; of a cluster of more than 32
    code points, as of marks piled on a letter, no more than that."""
    text = text[: 32 * count]
    finder = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme, text)
    ends = [finder.toNextBoundary() for _ in range(count)]
    # Qt counts in UTF-16, and says -1 past the end.
    units = text.encode("utf-16-le", "surrogatepass")
    end = max(ends) * 2
    return units[:end].decode("utf-16-le", "surrogatepass") if end > 0 else ""
