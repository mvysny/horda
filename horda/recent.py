"""The folders opened last, so that the usual ones are a key away, also in a VM that is off."""

from collections.abc import Iterable, Mapping

from horda.boxes import VM
from horda.folders import Folder, Listing

MOST = 20

Recent = list[tuple[str, str]]
"""Newest first, each folder as its VM's id and its path below the home, as the state file keeps
them: a VM's state changes, its id doesn't."""


def opened(recent: Recent, folder: Folder) -> Recent:
    """The folder first, the others after it as they were, and no more than MOST."""
    return [folder.key, *(other for other in recent if other != folder.key)][:MOST]


def forgotten(recent: Recent, folder: Folder) -> Recent:
    """The others, as they were. Opened again, the folder is back."""
    return [other for other in recent if other != folder.key]


def shown(recent: Recent, vms: Iterable[VM], listings: Mapping[VM, Listing]) -> list[Folder]:
    """Those that can be opened: in a VM that a box reports, running or not, and among its
    folders once it has listed them, see Listing.has. A VM that is off has no listing, so its
    folders stay."""
    by_id = {vm.id: vm for vm in vms}
    listed = {vm.id: listing for vm, listing in listings.items()}
    found = []
    for vm_id, path in recent:
        vm = by_id.get(vm_id)
        listing = listed.get(vm_id)
        if vm is not None and (listing is None or listing.has(path)):
            found.append(Folder(vm, path))
    return found
