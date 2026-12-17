"""Whether the process of a page is in Chromium's sandbox, as Chromium's own `chrome://sandbox`
says: in a user, a PID and a network namespace of its own, behind seccomp's filters. Ubuntu's
AppArmor refuses Horda the namespaces unless a profile lets it, and then a page has only the
filters, see R_qt_webengine_sandbox; the README says how to give it the rest."""

import os

SKIP = "HORDA_DANGEROUSLY_SKIP_SANDBOX_CHECK"
"""Set to 1, nothing is found missing: for the tests, which run where pages have no sandbox, see
design/testing.md. Not in the README, as there it would only hide what is wrong."""

_NAMESPACES = {"user": "user", "pid": "PID", "net": "network"}
"""Each namespace that a page's process should have of its own: its name in /proc, and in words."""


def problem(pid: int) -> str | None:
    """What the process `pid`, a page's, lacks of Chromium's sandbox, in words that follow "its
    process"; None if it lacks nothing, or if SKIP is 1. A process that can't be looked into
    lacks it too, as far as Horda can tell."""
    if os.environ.get(SKIP) == "1":
        return None
    try:
        shared = [
            words
            for kind, words in _NAMESPACES.items()
            if os.readlink(f"/proc/{pid}/ns/{kind}") == os.readlink(f"/proc/self/ns/{kind}")
        ]
        filtered = _status(pid, "Seccomp") == "2"
    except OSError as e:
        return f"can't be looked into: {e.strerror}"
    lacks = []
    if shared:
        lacks.append(f"shares Horda's {_listed(shared)} namespaces")
    if not filtered:
        lacks.append("has no seccomp filters")
    return " and ".join(lacks) or None


def _status(pid: int, key: str) -> str:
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
