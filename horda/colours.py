"""The colour of each VM's tabs, so that a glance says in which VM a tab is."""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path

from horda import state
from horda.hosts import VM

PALETTE = ("#3584e4", "#ed5b00", "#3a944a", "#9141ac", "#c88800", "#e62d42", "#2190a4", "#d56199")
"""libadwaita's accent colours, made to read in the light style and the dark one, but not its slate,
which looks like no colour. A few far apart, and the first few farthest: blue, orange, green,
purple, yellow, red, teal, pink. Colours made up on the fly come out close and muddy."""


def fresh(taken: Iterable[str | None], instead_of: str | None = None) -> str:
    """The colour of the palette that the fewest VMs have, the first such; never `instead_of`."""
    count = Counter(taken)
    return min((colour for colour in PALETTE if colour != instead_of), key=lambda c: count[c])


class Colours:
    """Each VM's colour, `#rrggbb` or None, as the state file keeps it.

    `on_change` gets the VM whose colour changed. Raises StateError if the file is unusable.
    """

    def __init__(self, state_path: Path, on_change: Callable[[VM], None]) -> None:
        self._path = state_path
        self._on_change = on_change
        self._colours = state.read(state_path).colours

    def of(self, vm: VM) -> str | None:
        return self._colours.get(vm.id)

    def give(self, vm: VM) -> None:
        """A fresh colour for a VM seen for the first time. See `set` for what it raises."""
        if vm.id not in self._colours:
            self.set(vm, fresh(self._colours.values()))

    def another(self, vm: VM) -> str:
        """A fresh colour, other than the VM's own: the fewest other VMs have it."""
        others = (colour for other, colour in self._colours.items() if other != vm.id)
        return fresh(others, self.of(vm))

    def set(self, vm: VM, colour: str | None) -> None:
        """If the colour can't be kept, raises StateError or OSError, and it lasts until Horda
        ends."""
        assert colour is None or state.COLOUR.fullmatch(colour), colour
        self._colours[vm.id] = colour
        self._on_change(vm)
        state.update(self._path, lambda saved: replace(saved, colours=self._colours))
