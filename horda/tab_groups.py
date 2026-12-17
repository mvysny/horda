"""The groups that the tabs come in: a folder's, or a VM's own; and the order of the groups."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Group:
    """The tabs of a folder in a VM: its code-server, lazygit, Claude Code and terminals. Or the
    VM's own, with `folder` empty: its terminals in the home folder and from the root. See
    D_tab_groups.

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


def arranged(
    groups: Sequence[Group],
    digit: Callable[[Group], int | None],
    holder: Mapping[Group, Group],
) -> list[Group]:
    """The groups in the order the tabs show them, given in the order they came.

    The VMs' own first; then those with a digit, by it; then the others. A group inside another's
    folder, as a worktree is inside its project's, right after that one, or where it would stand
    by its digit if it has no tabs; `holder` has these, and `digit` gives each group's. Otherwise
    in the order they came.
    """
    came = {group: place for place, group in enumerate(groups)}

    def place(group: Group) -> tuple[int, int, int, int]:
        if group.own:
            return 0, came[group], 0, 0
        outer = holder.get(group)
        if outer is not None:
            outer_digit = digit(outer)
            if outer_digit is not None:
                return 1, outer_digit, 1, came[group]
            if outer in came:
                return 2, came[outer], 1, came[group]
        given = digit(group)
        if given is not None:
            return 1, given, 0, came[group]
        return 2, came[group], 0, came[group]

    return sorted(groups, key=place)
