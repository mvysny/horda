"""Whether WebKit draws code-server's pages with the GPU."""

from pathlib import Path

from horda import state


class Gpu:
    """On until the user turns it off in the preferences, and kept in the state file.

    Off, the processor alone draws the pages, which may be slower: it tells whether a glitch of a
    page, or the GPU's memory filling up, comes from WebKit drawing with the GPU, see R_webkit_gpu
    and R_gpu_memory. A change counts from Horda's next start, so that all the pages of one run are
    drawn the same way. Raises StateError if the file is unusable.
    """

    def __init__(self, state_path: Path) -> None:
        self._path = state_path
        self.used = state.pages_use_gpu(state_path)
        """Whether the pages of this run use it."""
        self.wanted = self.used
        """Whether the pages of the next run will, as the user said last."""

    def want(self, on: bool) -> None:
        """If it can't be kept, raises StateError or OSError, and the next run draws as before."""
        if on == self.wanted:
            return
        self.wanted = on
        state.save_pages_use_gpu(self._path, on)
