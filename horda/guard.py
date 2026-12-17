"""Whether Horda connects to a VM whose network lets another VM pose as it."""

from dataclasses import replace
from pathlib import Path

from horda import state


class Guard:
    """Off until the user turns it on in the preferences, and kept in the state file.

    On, Horda connects only to VMs whose network is clean, see horda.boxes.parse_network; off, also
    to the others, where another VM could take a VM's tab. A connection that is open already stays
    when it is turned on: the next one is refused. See D_vm_keys. Raises StateError if the file is
    unusable.
    """

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        self.only_clean = state.read(state_path).only_clean_networks

    def set_only_clean(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and it lasts until Horda ends."""
        if on == self.only_clean:
            return
        self.only_clean = on
        state.update(self._path, lambda saved: replace(saved, only_clean_networks=on))
