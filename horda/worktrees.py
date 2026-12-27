"""The git worktrees of a project in a VM: which there are, making one, and what is lost with one
that is deleted. See D_worktrees.

Each `_command` is for `sh` in the VM, as ssh.in_sh takes it: every name in it goes as base64.
"""

import base64
import os
from collections.abc import Iterable
from dataclasses import dataclass, field

from horda import shell
from horda.keeper import Keeper

FOLDER = ".claude/worktrees"
"""Where a project has its worktrees: Claude Code's own place, see D_worktrees."""

GONE = 3
"""`losses_command`'s exit status when the worktree's folder isn't there."""
NO_GIT = 4
"""Every command's exit status when the VM has no git."""
NO_WORKTREE = 5
"""`losses_command`'s exit status when the folder is no worktree of git's, such as a clone."""

FILES_NAMED = 5
"""Of the files that are lost with a worktree, how many are named."""


@dataclass(frozen=True)
class Worktree:
    """A worktree in its project's FOLDER. Both come from the VM, or from the user: plain text."""

    project: str
    """The project's folder, below the home folder."""
    name: str

    @property
    def folder(self) -> str:
        """Below the home folder."""
        return f"{self.project}/{FOLDER}/{self.name}"

    @property
    def project_name(self) -> str:
        """The project's folder's own name."""
        return self.project.rsplit("/", 1)[-1]

    @property
    def branch(self) -> str:
        """The branch that is made with it, named as Claude Code names it."""
        return f"worktree-{self.name}"


def at(folder: str) -> Worktree | None:
    """The worktree whose folder this is, below the home folder: by its path alone, before git was
    asked. None for any other folder, also one inside a worktree."""
    project, between, name = folder.rpartition(f"/{FOLDER}/")
    return Worktree(project, name) if between and project and name and "/" not in name else None


@dataclass(frozen=True)
class Project:
    """A repository, by its main worktree, and its other worktrees that are in its FOLDER."""

    folder: str
    """Below the home folder."""
    worktrees: dict[Worktree, str] = field(default_factory=dict)
    """Each with the branch that it has checked out, empty if none; by their names."""


def list_command(folder: str) -> str:
    """Asks git about the repository that the folder is in, for `parse_project`."""
    return "; ".join(
        [
            _NEEDS_GIT,
            'cd "$HOME" || exit 1',
            "pwd -P",
            f"cd {_below_home(folder)} || exit 1",
            # The folders up to the top as the user named them, and the top with no link in it.
            "git rev-parse --show-cdup --show-toplevel || exit 1",
            "git worktree list --porcelain",
        ]
    )


def parse_project(folder: str, output: bytes) -> Project:
    """Reads what `list_command` printed for this folder. Raises ValueError where Horda can open no
    worktree of the repository: its folders are below the home folder (D_links).

    Without `-z`, which git has only from 2.36 on: a path with a line break is cut there.
    """
    home, up, top, *lines = [os.fsdecode(line) for line in output.split(b"\n")] + [""] * 3
    blocks: list[dict[str, str]] = []
    for line in lines:
        key, _, value = line.partition(" ")
        if key == "worktree":
            blocks.append({})
        if blocks and key:
            blocks[-1][key] = value
    if not blocks:
        raise ValueError("git lists no worktree, not even the project's own")
    main = blocks[0]["worktree"]
    below = main.removeprefix(home.rstrip("/") + "/")
    project = _project(folder, up.count("../"), top == main, below if below != main else "")
    if not project:
        raise ValueError(f"Horda opens folders in the home folder only, and the project is {main}")
    place = f"{main}/{FOLDER}/"
    found = {
        Worktree(project, path.removeprefix(place)): block.get("branch", "")
        for block in blocks[1:]
        # Deleted by hand, it is listed until git prunes it.
        if (path := block["worktree"]).startswith(place) and "prunable" not in block
    }
    there = sorted((each for each in found if "/" not in each.name), key=lambda each: each.name)
    return Project(project, {each: found[each].removeprefix("refs/heads/") for each in there})


def _project(folder: str, up: int, is_main: bool, below: str) -> str:
    """The main worktree's folder, below the home folder; empty if it isn't there. From a folder
    `up` folders below the top of one of the worktrees, which is the main one if `is_main`; `below`
    is the main one's path with no link in it, empty outside the home.

    As the user named it, which may be through a link: the folder itself at the top, and else the
    one `up` above it, but only for a project outside the home, as the link may be to the folder
    alone."""
    if up and below:
        return below
    parts = folder.split("/")
    top = "/".join(parts[: max(0, len(parts) - up)])
    if is_main:
        return top
    inside = at(top)
    return below if inside is None else inside.project


def add_command(folder: str, worktree: Worktree) -> str:
    """Makes the worktree, from the commit that `folder` has checked out, on its branch; on the
    branch as it is if it is there already, as a deleted worktree may leave it. One that was
    deleted by hand, which git still has in its list, is made anew."""
    return "; ".join(
        [
            _NEEDS_GIT,
            f"cd {_below_home(folder)} || exit 1",
            f"at={_below_home(worktree.folder)}",
            f"branch={_text(worktree.branch)}",
            '[ -e "$at" ] || git worktree remove "$at" 2>/dev/null',
            'if git show-ref --verify --quiet "refs/heads/$branch";'
            ' then git worktree add -q "$at" "$branch";'
            ' else git worktree add -q -b "$branch" "$at"; fi',
        ]
    )


@dataclass(frozen=True)
class Losses:
    """What deleting a worktree would end or lose, and what it would leave. The VM's words."""

    running: list[str] = field(default_factory=list)
    """The programs that its sessions' programs started."""
    changed: int = 0
    """How many files are changed, or not in git, but for those that git ignores."""
    files: list[str] = field(default_factory=list)
    """The first FILES_NAMED of them, as git names them."""
    commits: int = 0
    """How many commits are on no branch, as with a detached HEAD."""
    kept: int = 0
    """How many commits its branch has that no other has: the branch then stays."""
    unmerged: int = 0
    """How many of its commits aren't in what the project's own worktree has checked out. One that
    was merged by squashing counts, as git can't tell."""
    into: str = ""
    """The branch that the project's own worktree has checked out; empty if none."""
    submodules: bool = False
    locked: str | None = None
    """Why it is locked, maybe empty: git then refuses to delete it. None if it isn't."""

    @property
    def forced(self) -> bool:
        """Whether git deletes it only if told to lose what is there."""
        return bool(self.changed or self.submodules)

    @property
    def merged(self) -> bool:
        """Whether all that was done in it is committed, and in what the project has."""
        return not (self.forced or self.commits or self.kept or self.unmerged)


def losses_command(worktree: Worktree, sessions: Iterable[str], keeper: Keeper = shell) -> str:
    """Looks into the worktree, and into the sessions of `keeper` with these targets, for
    `parse_losses`. Ends with GONE, NO_GIT or NO_WORKTREE if there is nothing to look into; what
    runs in the sessions it says all the same."""
    count = "git rev-list --count"
    others = "--branches --remotes --tags"
    return "; ".join(
        [
            *(f'({keeper.running(target)}) | sed "s/^/running /"' for target in sessions),
            f"at={_below_home(worktree.folder)}",
            f'[ -d "$at" ] || exit {GONE}',
            _NEEDS_GIT,
            'cd "$at" || exit 1',
            "up=$(git rev-parse --show-cdup) || exit 1",
            # A clone's are the same; a plain folder is inside the project's own worktree.
            'own="$(git rev-parse --git-dir)"',
            'all="$(git rev-parse --git-common-dir)"',
            f'if [ -n "$up" ] || [ "$own" = "$all" ]; then exit {NO_WORKTREE}; fi',
            'lock="$(git rev-parse --git-path locked)"',
            'if [ -e "$lock" ]; then echo "locked $(head -n 1 "$lock")"; fi',
            # A line each, as git puts an odd name in quotes; and at the end, how many there are.
            "git -c core.quotePath=false status --porcelain --no-renames"
            f' | sed -n -e "1,{FILES_NAMED}s/^.. /file /p" -e "$=" | sed "s/^[0-9]*$/changed &/"',
            f"git symbolic-ref -q HEAD >/dev/null || echo commits $({count} HEAD --not {others})",
            f"branch={_text(worktree.branch)}",
            'if git show-ref --verify --quiet "refs/heads/$branch"; then'
            f' echo kept $({count} "refs/heads/$branch" --not --exclude="$branch" {others}); fi',
            # The HEAD beside what all worktrees share is the project's own worktree's.
            'echo "into $(git --git-dir="$all" symbolic-ref -q --short HEAD)"',
            # With no commit there, all of them count.
            'main=$(git --git-dir="$all" rev-parse -q --verify HEAD)',
            f"echo unmerged $({count} HEAD --not $main)",
            'if git ls-files --stage | grep -q "^160000 "; then echo submodules; fi',
        ]
    )


def parse_losses(output: bytes) -> Losses:
    """Reads what `losses_command` printed."""
    said: dict[str, list[str]] = {}
    for line in os.fsdecode(output).split("\n"):
        key, _, value = line.partition(" ")
        said.setdefault(key, []).append(value)

    def number(key: str) -> int:
        value = said.get(key, ["0"])[-1]
        return int(value) if value.isascii() and value.isdigit() else 0

    return Losses(
        running=list(dict.fromkeys(said.get("running", []))),
        changed=number("changed"),
        files=said.get("file", []),
        commits=number("commits"),
        kept=number("kept"),
        unmerged=number("unmerged"),
        into=said.get("into", [""])[0],
        submodules="submodules" in said,
        locked=said["locked"][0] if "locked" in said else None,
    )


def remove_command(
    worktree: Worktree, sessions: Iterable[str], force: bool, keeper: Keeper = shell
) -> str:
    """Ends the sessions of `keeper` with these targets, whatever runs in them, and then deletes the
    worktree; with `force`, also with files that git would lose. Then its branch, if it is merged,
    as `git branch -d` has it: else it prints `kept`. A worktree whose folder is gone already only
    leaves git's list."""
    forced = " --force" if force else ""
    return "; ".join(
        [
            *(f"({keeper.end(target, True)})" for target in sessions),
            _NEEDS_GIT,
            f"at={_below_home(worktree.folder)}",
            f"branch={_text(worktree.branch)}",
            f"cd {_below_home(worktree.project)} || exit 1",
            f'if [ -e "$at" ]; then git worktree remove{forced} "$at" || exit 1;'
            ' else git worktree remove "$at" 2>/dev/null; fi',
            'git branch -q -d "$branch" >/dev/null 2>&1',
            'if git show-ref --verify --quiet "refs/heads/$branch"; then echo kept; fi',
        ]
    )


_NEEDS_GIT = f"command -v git >/dev/null || exit {NO_GIT}"


def _text(text: str) -> str:
    """A word for `sh` that comes to this text, whatever is in it."""
    return f'"$(echo {base64.b64encode(os.fsencode(text)).decode()} | base64 -d)"'


def _below_home(folder: str) -> str:
    return f'"$HOME"/{_text(folder)}'
