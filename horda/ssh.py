"""What Horda's ways to ssh have in common: the connection to a host that the others share, and a
command that means the same in any login shell. The command line itself is `gateway.Keys.ask`'s."""

import hashlib
import os
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from horda.hosts import VmHost

FAILED = 255
"""ssh's exit status when it fails itself, or loses the connection; any other is the command's."""

ALONE = ["-S", "none"]
"""A connection that shares none and that none shares."""


def as_master(control: str) -> list[str]:
    """The connection that listens on `control`; ended when Horda ends it."""
    return ["-M", "-S", control, "-o", "ControlPersist=no"]


def through(control: str) -> list[str]:
    """Goes through the master on `control` if there is one, and connects by itself if not, with
    its own options (R_ssh_master)."""
    return ["-o", "ControlMaster=no", "-S", control]


def host_socket(host: VmHost) -> Path:
    """Where the master of the host's connections listens: its report's connection, see
    D_shared_connections. In a folder of this user's runtime folder, apart for each Horda, and
    short, as a socket's path has room for about a hundred bytes. See `fresh_socket`."""
    digest = hashlib.sha256(host.name.encode()).hexdigest()[:16]
    runtime = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
    return Path(runtime, "horda", f"{os.getpid()}-{digest}")


def fresh_socket(path: Path) -> None:
    """Makes the folder of a host's socket, only the user's, and takes away a socket left behind
    there by an ssh that was killed: a master would run without one (R_ssh_master). Raises OSError
    if the folder can't be made."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.unlink(missing_ok=True)


def in_sh(command: str) -> str:
    """Makes a login shell hand the command to `sh`, whichever shell it is.

    The command can't have a single quote or a backslash: bash and fish read those differently.
    """
    assert "'" not in command and "\\" not in command
    return f"sh -c '{command}'"
