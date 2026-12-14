"""The folders in the VMs, and finding one by typing parts of its path."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from gi.repository import GLib

from horda import process
from horda.boxes import VM

# Every folder below the home, as fzf's Alt+C walks them: through links to folders, also out of
# the home, and without node_modules. Unlike Alt+C, nothing hidden, and nothing in /proc or /sys,
# which are endless; see R_find_links. Runs in the VM's login shell, so it has to mean the same in
# bash and fish. Names end with NUL, the one character a path can't contain.
LIST_COMMAND = (
    r"find -L ~/ -mindepth 1"
    r" \( -name '.*' -o -name node_modules -o -fstype proc -o -fstype sysfs -o -fstype devtmpfs \)"
    r" -prune -o -type d -printf '%P\0'"
)
FIND_PARTLY = 1
"""find's exit status when it listed all it could, but couldn't read a folder or met a loop."""

# More than anybody reads: type another letter instead.
MOST_FOUND = 100

# What a VM may answer to LIST_COMMAND: about three million folders, where 200,000 take 6 MB.
MOST_LISTED = 100 * 2**20


@dataclass(frozen=True)
class Folder:
    """A folder in a VM. The path comes from the VM: show it as plain text, never as markup."""

    vm: VM
    path: str
    """Below the home folder, such as `work/shop`."""

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


class Haystack:
    """The folders of several VMs, ready to be searched.

    Built once and searched at every key. The folders stay the bytes that LIST_COMMAND printed, as
    there can be hundreds of thousands; only those found become a Folder.
    """

    def __init__(self, listings: Mapping[VM, bytes]) -> None:
        self._vms = list(listings)
        # A line is the VM's number, a tab and the path. A VM can't pose as another one: whatever
        # it prints, its own number goes in front of every piece.
        self._lines = GLib.Bytes.new(
            b"".join(
                b"%d\t%s\0" % (i, listing.removesuffix(b"\0").replace(b"\0", b"\0%d\t" % i))
                for i, listing in enumerate(listings.values())
                if listing
            )
        )

    def search(self, typed: str, on_found: Callable[[list[Folder], str | None], None]) -> None:
        """Finds folders the way fzf's Alt+C does, because fzf does it; the best match first.

        `on_found` also gets what went wrong, if anything.
        """
        argv = [
            # The user's own fzf options are for fzf's screen, and some change what it prints.
            "env", "-u", "FZF_DEFAULT_OPTS", "-u", "FZF_DEFAULT_OPTS_FILE",
            "fzf", "--read0", "--print0", "--scheme=path", "--delimiter=\t", "--nth=2..",
            f"--filter={typed}",
        ]  # fmt: skip

        def answered(answer: process.Answer) -> None:
            lines = answer.output.split(b"\0", MOST_FOUND)[:MOST_FOUND]
            on_found([self._folder(line) for line in lines if line], answer.error)

        # fzf's exit status 1 is "nothing matches". It prints some of the lines it got, never more.
        most = max(self._lines.get_size(), process.MOST_BYTES)
        process.ask(argv, answered, stdin=self._lines, fine=(0, 1), most=most)

    def _folder(self, line: bytes) -> Folder:
        number, _, path = line.partition(b"\t")
        return Folder(self._vms[int(number)], path.decode(errors="replace"))
