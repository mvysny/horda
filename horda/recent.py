"""The folders opened last, so that the usual ones are a key away, also in a VM that is off; and
the digit that Alt takes to each one's tabs."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from horda.boxes import VM
from horda.folders import Folder, Listing

MOST = 20

DIGITS = range(1, 10)
"""Those that Alt takes to a folder's tabs; Alt+0 is Projects'."""


@dataclass(frozen=True)
class Opened:
    """A folder opened last: its VM's id and its path below the home, as the state file keeps
    them, as a VM's state changes and its id doesn't; and its digit, if it got one."""

    vm: str
    path: str
    digit: int | None = None

    @property
    def key(self) -> tuple[str, str]:
        """As `Folder.key` has it."""
        return self.vm, self.path


Recent = list[Opened]
"""Newest first."""


def opened(recent: Recent, folder: Folder, nested: bool = False) -> Recent:
    """The folder first, the others after it as they were, and no more than MOST. It keeps its
    digit; without one, it gets the lowest digit that no other has, if any is left. Never if it is
    `nested`, inside a project, as a worktree is: those come and go, and would take the digits of
    the projects. See D_tab_groups."""
    was = next((each for each in recent if each.key == folder.key), None)
    others = [each for each in recent if each.key != folder.key][: MOST - 1]
    digit = None if was is None else was.digit
    if digit is None and not nested:
        taken = {each.digit for each in others}
        digit = next((free for free in DIGITS if free not in taken), None)
    return [Opened(folder.vm.id, folder.path, digit), *others]


def forgotten(recent: Recent, folder: Folder) -> Recent:
    """The others, as they were; its digit is free again. Opened again, the folder is back."""
    return [each for each in recent if each.key != folder.key]


def digits(recent: Recent) -> dict[tuple[str, str], int]:
    """Each folder's digit, by `Folder.key`; one each, the newest's if two had the same, as only a
    hand that edited the state file can give them."""
    found: dict[tuple[str, str], int] = {}
    for each in reversed(recent):
        if each.digit is not None:
            found = {key: digit for key, digit in found.items() if digit != each.digit}
            found[each.key] = each.digit
    return found


def unique(recent: Recent) -> Recent:
    """With each digit once, the newest's: see `digits`."""
    kept = digits(recent)
    return [
        each if kept.get(each.key) == each.digit else replace(each, digit=None) for each in recent
    ]


def shown(recent: Recent, vms: Iterable[VM], listings: Mapping[VM, Listing]) -> list[Folder]:
    """Those that can be opened: in a VM that a box reports, running or not, and among its
    folders once it has listed them, see Listing.has. A VM that is off has no listing, so its
    folders stay."""
    by_id = {vm.id: vm for vm in vms}
    listed = {vm.id: listing for vm, listing in listings.items()}
    found = []
    for each in recent:
        vm = by_id.get(each.vm)
        listing = listed.get(each.vm)
        if vm is not None and (listing is None or listing.has(each.path)):
            found.append(Folder(vm, each.path))
    return found
