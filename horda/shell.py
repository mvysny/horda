"""The login shell that a terminal shows: where it starts in the VM, and how the next terminal finds
where it went."""

import base64
import re
import secrets

MARK = "HORDA_TAB"
"""The variable in the environment of a terminal's shell, and of all that it starts, that says which
terminal it belongs to."""


def new_mark() -> str:
    """One for each connection: a terminal that connects again has another shell."""
    return secrets.token_hex(8)


def start(folder: str, follow: str | None, mark: str) -> str:
    """A `sh` command that goes to `folder`, then to where the shell marked `follow` is if it still
    runs, and becomes the login shell, marked `mark`. See D_terminal_folder.

    `folder` is below the home folder, or from the root if it starts with `/`. It comes from the VM,
    so it goes as base64, in which no shell reads anything, and the VM decodes it. Where the other
    shell is never leaves the VM: the folder of the oldest process with its mark, as the shell
    starts before all that it runs, which have the mark too.
    """
    assert all(re.fullmatch("[0-9a-f]+", each) for each in (follow or "0", mark))
    encoded = base64.b64encode(folder.encode()).decode()
    home = "" if folder.startswith("/") else "$HOME/"
    steps = [f'cd "{home}$(echo {encoded} | base64 -d)"']
    if follow is not None:
        steps += [
            # The environment of every process at once: one by one takes ten times as long.
            f"marked=$(grep -lzx {MARK}={follow} /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3)",
            'for p in $(ps -o pid= --sort=start_time -p "$(echo $marked)" 2>/dev/null); do'
            " cd -P /proc/$p/cwd 2>/dev/null; break; done",
        ]
    steps.append(f'export {MARK}={mark}; exec "$SHELL" -l')
    return "; ".join(steps)
