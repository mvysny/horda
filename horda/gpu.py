"""Whether Qt WebEngine, Chromium inside, draws code-server's pages with the GPU."""

from dataclasses import replace
from pathlib import Path

from horda import state


class Gpu:
    """On until the user turns it off in the preferences, and kept in the state file.

    Off, the processor alone draws the pages, which may be slower: it tells whether a glitch of a
    page, or the GPU's memory filling up, comes from drawing with the GPU, see R_gpu_memory.
    Chromium takes it as a switch when Horda starts, for all its pages at once, so a change counts
    from Horda's next start. Raises StateError if the file is unusable.
    """

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        self.used = state.read(state_path).pages_use_gpu
        """Whether the pages of this run use it."""
        self.wanted = self.used
        """Whether the pages of the next run will, as the user said last."""

    def flags(self) -> list[str]:
        """Chromium's switches for this run, which Qt WebEngine reads from the QApplication's
        arguments: none, or the one that leaves the GPU out."""
        return [] if self.used else ["--disable-gpu"]

    def want(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and the next run draws as before."""
        if on == self.wanted:
            return
        self.wanted = on
        state.update(self._path, lambda saved: replace(saved, pages_use_gpu=on))
