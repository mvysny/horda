"""The folders opened last, so that the usual ones are a key away, also in a VM that is off."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from horda.folders import Folder, Listing
from horda.hosts import VM

MOST = 20


@dataclass(frozen=True)
class Opened:
    """A folder opened last: its VM's id and its path below the home, as the state file keeps
    them, as a VM's state changes and its id doesn't."""

    vm: str
    path: str

    @property
    def key(self) -> tuple[str, str]:
        """As `Folder.key` has it."""
        return self.vm, self.path


Recent = list[Opened]
"""Newest first."""


def opened(recent: Recent, folder: Folder) -> Recent:
    """The folder first, the others after it as they were, and no more than MOST."""
    others = [each for each in recent if each.key != folder.key]
    return [Opened(folder.vm.id, folder.path), *others][:MOST]


def forgotten(recent: Recent, folder: Folder) -> Recent:
    """The others, as they were. Opened again, the folder is back."""
    return [each for each in recent if each.key != folder.key]


def shown(recent: Recent, vms: Iterable[VM], listings: Mapping[VM, Listing]) -> list[Folder]:
    """Those that can be opened: in a VM that a host reports, running or not, and among its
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
