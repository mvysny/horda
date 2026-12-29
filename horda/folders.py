"""The folders in the VMs, and finding one by typing parts of its path."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from horda import process
from horda.hosts import VM, State

# A folder that holds one of these is a project: a git repository, also a worktree or a submodule,
# where `.git` is a file, or what a build tool reads. See D_projects.
PROJECT_MARKS = (
    ".git",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "settings.gradle",
    "settings.gradle.kts",
    "Gemfile",
    "pyproject.toml",
    "setup.py",
    "go.mod",
    "Cargo.toml",
    "package.json",
)
_IS_MARK = " -o ".join(f"-name {mark}" for mark in PROJECT_MARKS)

# Every folder below the home, as fzf's Alt+C walks them: through links to folders, also out of
# the home, and without node_modules. Unlike Alt+C, nothing hidden, nothing in /proc or /sys,
# which are endless, nothing through a link to /, which holds the whole system (R_find_links), and
# not ~/snap, where Ubuntu's snaps keep their own data; a folder named snap anywhere else is
# listed. A folder comes as `d` and its path, a project's mark as `p` and its path. It never goes
# into a git repository, whose folders could flood the list; into any other project it does, and
# parse_listing leaves out what is inside (D_projects). Runs in the VM's login shell, so it has to
# mean the same in bash and fish. Names end with NUL, the one character a path can't contain.
LIST_COMMAND = (
    r"find -L ~/ -mindepth 1"
    rf" \( {_IS_MARK} \) -printf 'p%P\0' -prune"
    r" -o \( -name '.*' -o -name node_modules -o -path ~/snap"
    r" -o -samefile / -o -fstype proc -o -fstype sysfs -o -fstype devtmpfs \) -prune"
    r" -o -type d -printf 'd%P\0' -exec test -e '{}/.git' \; -printf 'p%P/.git\0' -prune"
)
FIND_PARTLY = 1
"""find's exit status when it listed all it could, but couldn't read a folder or met a loop."""

# More than anybody reads: type another letter instead. Each is a row, which takes the window some
# 3 ms to show for the first time.
MOST_FOUND = 30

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

    @property
    def key(self) -> tuple[str, str]:
        """Tells it from any other folder, also once its VM is in another state."""
        return self.vm.id, self.path


@dataclass(frozen=True)
class Listing:
    """A VM's folders: its projects, and the other folders, but none inside a project.

    Each is the paths below the home, each ending with NUL. They come from the VM: show them as
    plain text, never as markup.
    """

    projects: bytes = b""
    others: bytes = b""

    @property
    def count(self) -> int:
        return self.projects.count(b"\0") + self.others.count(b"\0")

    def has(self, path: str) -> bool:
        """Whether the folder can be opened: it is listed, or it is inside a project that is."""
        name = path.encode()
        ends = [end for end, byte in enumerate(name) if byte == ord("/")]
        return _lists(self.others, name) or any(
            _lists(self.projects, name[:end]) for end in [*ends, len(name)]
        )

    def holder(self, path: str) -> str | None:
        """The listed project that the folder is inside, as a worktree is inside its project's
        folder; never the folder itself. None if no project holds it."""
        name = path.encode()
        for end, byte in enumerate(name):
            if byte == ord("/") and _lists(self.projects, name[:end]):
                return name[:end].decode(errors="replace")
        return None


def parse_listing(output: bytes) -> Listing:
    """Reads what LIST_COMMAND printed, in whatever order. The folders inside a project are left
    out, and the home is never a project; see D_projects."""
    lines = output.split(b"\0")
    projects = {line[1:].rpartition(b"/")[0] for line in lines if line.startswith(b"p")}
    projects.discard(b"")  # a mark in the home itself
    kept = [line[1:] for line in lines if line.startswith(b"d") and not _inside(line[1:], projects)]
    return Listing(
        projects=b"".join(path + b"\0" for path in kept if path in projects),
        others=b"".join(path + b"\0" for path in kept if path not in projects),
    )


def _inside(path: bytes, projects: set[bytes]) -> bool:
    """Whether the folder is below one of the projects."""
    end = path.find(b"/")
    while end != -1:
        if path[:end] in projects:
            return True
        end = path.find(b"/", end + 1)
    return False


def _lists(paths: bytes, name: bytes) -> bool:
    """Whether the paths, each ending with NUL, have this one."""
    return paths.startswith(name + b"\0") or b"\0" + name + b"\0" in paths


class Haystack:
    """The folders of several VMs, ready to be searched.

    Built once and searched at every key. The folders stay bytes, as there can be hundreds of
    thousands; only those found become a Folder.
    """

    def __init__(self, listings: Mapping[VM, Listing]) -> None:
        self._vms = list(listings)
        self._projects = _lines(listing.projects for listing in listings.values())
        self._others = _lines(listing.others for listing in listings.values())

    def search(self, typed: str, on_found: Callable[[list[Folder], str | None], None]) -> None:
        """Finds folders the way fzf's Alt+C does, because fzf does it: the projects first, then
        the other folders, each the best match first.

        `on_found` also gets what went wrong, if anything.
        """

        def projects_found(projects: list[Folder], error: str | None) -> None:
            if error is not None or len(projects) == MOST_FOUND:
                on_found(projects, error)
                return

            def others_found(others: list[Folder], error: str | None) -> None:
                on_found([*projects, *others][:MOST_FOUND], error)

            self._search(self._others, typed, others_found)

        self._search(self._projects, typed, projects_found)

    def _search(
        self,
        lines: bytes,
        typed: str,
        on_found: Callable[[list[Folder], str | None], None],
    ) -> None:
        def found(matches: list[tuple[int, bytes]], error: str | None) -> None:
            folders = [Folder(self._vms[n], path.decode(errors="replace")) for n, path in matches]
            on_found(folders, error)

        _filter(lines, typed, found)


def search(
    folders: Sequence[Folder],
    typed: str,
    on_found: Callable[[list[Folder], str | None], None],
) -> None:
    """Finds among a few folders, fewer than MOST_FOUND, the way fzf does: those in a running VM
    first, then the others, see D_projects; each the best match first, and of two that match as
    well, the one that comes first in `folders`, see R_fzf_filter.

    `on_found` also gets what went wrong, if anything.
    """

    def found(matches: list[tuple[int, bytes]], error: str | None) -> None:
        best_first = [folders[n] for n, _ in matches]
        # Stable, so that fzf's order stays within each part.
        on_found(sorted(best_first, key=lambda each: each.vm.state is not State.RUNNING), error)

    # A path can't hold a NUL, and one from the state file that does would end its line early.
    lines = b"".join(
        b"%d\t%s\0" % (i, folder.path.encode())
        for i, folder in enumerate(folders)
        if "\0" not in folder.path
    )
    _filter(lines, typed, found)


def _filter(
    lines: bytes,
    typed: str,
    on_found: Callable[[list[tuple[int, bytes]], str | None], None],
) -> None:
    """The lines that match, each a number, a tab and a path, best first; as the number and the
    path. `on_found` also gets what went wrong, if anything."""
    argv = [
        # The user's own fzf options are for fzf's screen, and some change what it prints.
        "env", "-u", "FZF_DEFAULT_OPTS", "-u", "FZF_DEFAULT_OPTS_FILE",
        "fzf", "--read0", "--print0", "--scheme=path", "--delimiter=\t", "--nth=2..",
        f"--filter={typed}",
    ]  # fmt: skip

    def answered(answer: process.Answer) -> None:
        found = answer.output.split(b"\0", MOST_FOUND)[:MOST_FOUND]
        matches = (line.partition(b"\t") for line in found if line)
        on_found([(int(number), path) for number, _, path in matches], answer.error)

    # fzf's exit status 1 is "nothing matches". It prints some of the lines it got, never more.
    most = max(len(lines), process.MOST_BYTES)
    process.ask(argv, answered, stdin=lines, fine=(0, 1), most=most)


def _lines(listings: Iterable[bytes]) -> bytes:
    """A line for each folder: its VM's number, a tab and the path. A VM can't pose as another
    one: whatever it prints, its own number goes in front of every piece."""
    return b"".join(
        b"%d\t%s\0" % (i, paths.removesuffix(b"\0").replace(b"\0", b"\0%d\t" % i))
        for i, paths in enumerate(listings)
        if paths
    )
