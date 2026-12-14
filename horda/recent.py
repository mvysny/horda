"""The folders opened last, so that the usual ones are a key away, also in a VM that is off."""

from collections.abc import Iterable, Mapping

from horda.boxes import VM
from horda.folders import Folder

MOST = 20

Recent = list[tuple[str, str]]
"""Newest first, each folder as its VM's id and its path below the home, as the state file keeps
them: a VM's state changes, its id doesn't."""


def opened(recent: Recent, folder: Folder) -> Recent:
    """The folder first, the others after it as they were, and no more than MOST."""
    first = (folder.vm.id, folder.path)
    return [first, *(other for other in recent if other != first)][:MOST]


def shown(recent: Recent, vms: Iterable[VM], listings: Mapping[VM, bytes]) -> list[Folder]:
    """Those that can be opened: in a VM that a box reports, running or not, and among its
    folders once it has listed them. A VM that is off has no listing, so its folders stay."""
    by_id = {vm.id: vm for vm in vms}
    listed = {vm.id: listing for vm, listing in listings.items()}
    found = []
    for vm_id, path in recent:
        vm = by_id.get(vm_id)
        listing = listed.get(vm_id)
        if vm is not None and (listing is None or _lists(listing, path)):
            found.append(Folder(vm, path))
    return found


def _lists(listing: bytes, path: str) -> bool:
    """Whether a listing, as folders.LIST_COMMAND printed it, has this folder."""
    name = path.encode() + b"\0"
    return listing.startswith(name) or b"\0" + name in listing
