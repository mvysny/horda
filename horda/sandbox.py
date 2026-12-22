"""Whether the process of a page is in Chromium's sandbox, as Chromium's own `chrome://sandbox`
says: in a user, a PID and a network namespace of its own, behind seccomp's filters. Ubuntu's
AppArmor refuses Horda the namespaces unless a profile lets it, and then a page has only the
filters, see R_qt_webengine_sandbox; the README says how to give it the rest.

In a Flatpak it is Flatpak's sandbox that holds the page, as Flathub's Chromium asks for it: with
files, PIDs and filters of its own, but Horda's network, and the user namespace of the app, in
which the page's process has no rights. See design/ideas/flatpak.md."""

import os
from dataclasses import dataclass

from horda import flatpak

SKIP = "HORDA_DANGEROUSLY_SKIP_SANDBOX_CHECK"
"""Set to 1, nothing is found missing: for the tests, which run where pages have no sandbox, see
design/testing.md. Not in the README, as there it would only hide what is wrong."""

_NAMESPACES = {"user": "user", "pid": "PID", "net": "network"}
"""Each namespace that a page's process should have of its own: its name in /proc, and in words."""

_FLATPAK_NAMESPACES = {"mnt": "file", "pid": "PID", "net": "network"}
"""The same in a Flatpak."""


@dataclass(frozen=True)
class Problem:
    """What a page's process lacks of the sandbox."""

    lacks: str
    """In words that follow "its process"."""
    means: str
    """What a VM could do with it, and what the user can do about it, in whole sentences."""
    known: bool = False
    """Whether every page lacks it here and the user can't change that, so that once a run is
    enough to say so."""


def problem(pid: int) -> Problem | None:
    """What the process `pid`, a page's, lacks of the sandbox; None if it lacks nothing, or if SKIP
    is 1. A process that can't be looked into lacks it too, as far as Horda can tell."""
    if os.environ.get(SKIP) == "1":
        return None
    inside = flatpak.ID is not None
    try:
        shared = [
            words
            for kind, words in (_FLATPAK_NAMESPACES if inside else _NAMESPACES).items()
            if os.readlink(f"/proc/{pid}/ns/{kind}") == os.readlink(f"/proc/self/ns/{kind}")
        ]
        filtered = _status(pid, "Seccomp") == "2"
        if inside:  # where every process is behind Flatpak's own filters, Horda too
            filtered = _filters(pid) > _filters("self")
    except (OSError, ValueError) as e:
        why = e.strerror if isinstance(e, OSError) else "its filters can't be counted"
        return judged([], True, inside, f"can't be looked into: {why}")
    return judged(shared, filtered, inside)


def judged(shared: list[str], filtered: bool, inside: bool, why: str = "") -> Problem | None:
    """What is to be said of a page's process that shares these namespaces with Horda, in words, and
    is behind filters or not; `inside` a Flatpak or not. `why`, if it couldn't be looked into."""
    lacks = [why] if why else []
    if shared:
        lacks.append(f"shares Horda's {_listed(shared)} namespace{'s' * (len(shared) > 1)}")
    if not filtered:
        lacks.append(f"has no seccomp filters{' of its own' * inside}")
    if not lacks:
        return None
    said = " and ".join(lacks)
    if not inside:
        means = (
            "Should the VM break out of the page, it could reach your files. Horda's README says"
            " how to give pages the sandbox, under Install."
        )
        return Problem(said, means)
    if said == "shares Horda's network namespace":
        means = (
            "So it is with every page in a Flatpak, until Flathub's Chromium changes. The page sees"
            " none of your files, and Chromium's filters keep it off the network."
        )
        return Problem(said, means, known=True)
    means = "Should the VM break out of the page, it could reach whatever this Flatpak may."
    return Problem(said, means)


def _filters(pid: int | str) -> int:
    """How many seccomp filters the process is behind. Raises ValueError if Linux doesn't say."""
    return int(_status(pid, "Seccomp_filters"))


def _status(pid: int | str, key: str) -> str:
    """A line of the process's `status`, without its key; empty if it has none."""
    with open(f"/proc/{pid}/status") as status:
        for line in status:
            name, _, value = line.partition(":")
            if name == key:
                return value.strip()
    return ""


def _listed(words: list[str]) -> str:
    """The words, as in "user", "user and network" or "user, PID and network"."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"
