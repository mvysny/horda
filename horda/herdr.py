"""The terminals that herdr-core keeps in a VM, in place of tmux's sessions: the same jobs as
horda.shell has for tmux, by the same names, for horda.keeper to pick from. See D_herdr_core.

A terminal is found by its label LABEL, which holds the mark that its shell has too. The scripts go
to the VM as base64, see `_sh`, as they need the quotes that `ssh.in_sh` can't take.
"""

import base64
import json
import re
from typing import Any

from horda import shell
from horda.shell import Program, Session

NAME = "herdr-core"
"""What the user knows it by."""

HISTORY = 5000
"""How many lines that scrolled off the terminal keeps itself, and asks for at each attach.
herdr-core keeps as many as its `history_mb` has room for, some 3,000 of 200 columns
(R_herdr_core)."""

LABEL, GROUP, PROGRAM = "horda", "horda_group", "horda_program"
"""The labels of a terminal that `create` made: its mark; the folder of its group of tabs, see
shell.kept_group; and the Program that it runs in place of a shell, if any.

https://github.com/mvysny/horda-herdr, which shows the terminals on a phone, reads the last two:
their names and their formats change there too."""

DETACH_KEY = b"\x1e"
"""Ctrl+^, which herdr-core would take for leaving the terminal: it needs a key for that. The
default, Ctrl+\\, is a program's. Horda never sends it, see horda.ui.qterm_view.QTermView."""

_LOST = 1
"""`attach`'s exit status when herdr-core let go of a terminal that goes on, as while it is updated:
as a lost connection."""

_ID = re.compile(r"t[1-9][0-9a-z]*")
"""herdr-core's own name for a terminal of this VM. One of a machine that is joined to its core has
the machine's name before it, and is none of Horda's."""

_OWN = re.compile(r"=horda-(?:(?:git|claude)-)?([0-9a-f]+)")
"""What shell.own gives, with the mark in it."""

_ENDS_AT_LOGOUT = "horda: ends at logout"
"""What `create` prints where the VM's systemd ends the terminals with the user's last login."""

# The installer's folder last, as sshd's PATH may lack it: Ubuntu's ~/.profile, which adds it, is
# read by a login shell alone.
_FIND = 'PATH="$PATH:$HOME/.local/bin"'

# A quote inside a string of the record is `\"` there, so none of these is found in a VM's words.
_LOOK = r"""
look() { record=$(herdr-core get "$t" --json 2>/dev/null); }
live() { case "$record" in *'"state":"live"'*) return 0;; esac; return 1; }
pid() { printf %s "$record" | sed -n 's/.*"pid":\([0-9][0-9]*\),"reason".*/\1/p'; }
running() { if live; then ps -o comm= --ppid "$(pid)"; fi; }
"""


def own(mark: str, program: Program | None = None) -> str:
    """As shell.own: how the terminal that `create` made for this mark is named to the others."""
    return shell.own(mark, program)


def _sh(script: str) -> str:
    """A `sh` command that runs this script, with herdr-core found."""
    encoded = base64.b64encode(f"{_FIND}\n{script}".encode()).decode()
    return f'eval "$(echo {encoded} | base64 -d)"'


def _target(target: str) -> str:
    """Into `$t`, herdr-core's own name for the terminal, empty if there is none; and what looks at
    it. Of one that `create` made, by its label, also once it ended."""
    if _ID.fullmatch(target):
        return f"t={target}{_LOOK}"
    made = _OWN.fullmatch(target)
    assert made is not None, target
    return (
        f"t=$(herdr-core ls --all --json --label {LABEL}={made[1]}"
        rf""" | sed -n 's/.*"address":"\(t[0-9a-z]*\)".*/\1/p'){_LOOK}"""
    )


LIST_COMMAND = _sh(
    """command -v herdr-core >/dev/null || exit 0
echo "$HOME"
echo '{"jsonrpc":"2.0","id":1,"method":"terminal.list","params":{}}' | herdr-core connect"""
)
"""The live terminals, if the VM has herdr-core, whose core this starts: one that crashed left its
terminals running, and one that was off brings back those made with `--keep`."""


def parse_sessions(output: str) -> list[Session]:
    """Reads what LIST_COMMAND printed, the oldest first. Leaves out a record it can't read, and the
    terminals of other machines that are joined to the VM's core."""
    home = ""
    for line in output.splitlines():
        if line.startswith("{"):
            break
        home = line.rstrip("/")
    else:
        return []
    try:
        records = json.loads(line)["result"]["terminals"]
        found = [_session(each, home) for each in records]
    except (ValueError, KeyError, TypeError):
        return []
    sessions = [session for session in found if session is not None]
    return sorted(sessions, key=lambda each: (each.created, len(each.target), each.target))


def _session(record: Any, home: str) -> Session | None:
    """A record of herdr-core's, whose words are the VM's; None if it isn't one."""
    if not isinstance(record, dict):
        return None
    target, created, folder = (record.get(key) for key in ("address", "created_ms", "cwd"))
    labels = record.get("labels")
    if not (isinstance(target, str) and _ID.fullmatch(target) and isinstance(folder, str)):
        return None
    if type(created) is not int or not isinstance(labels, dict):
        return None
    mark, group, kind = (str(labels.get(key, "")) for key in (LABEL, GROUP, PROGRAM))
    name = record.get("name")
    if re.fullmatch("[0-9a-f]+", mark):
        program = next((each for each in Program if each.value == kind), None)
        name = shell.session_name(mark, program)
    return Session(
        target,
        created,
        name if isinstance(name, str) else "",
        shell.below_home(folder, home),
        shell.read_group(group),
    )


def create(
    folder: str, follow: str | None, mark: str, program: Program | None = None, group: str = ""
) -> str:
    """As shell.create: a `sh` command that makes a terminal without attaching to it, or ends with
    shell.NO_TMUX or shell.NO_PROGRAM.

    The mark is in the environment of the shell alone, and of all that it starts, and in the
    terminal's label. The first program is the login shell in any case, which then gives its place
    to `env`: herdr-core names a terminal after it, for a phone and for `hc ls`.

    Prints what `ends_at_logout` reads."""
    assert re.fullmatch("[0-9a-f]+", mark)
    steps = [f"command -v herdr-core >/dev/null || exit {shell.NO_TMUX}"]
    labels = [f"{LABEL}={mark}", f"{GROUP}={shell.kept_group(group)}"]
    marked = f"exec env {shell.MARK}={mark}"
    if program:
        steps.append(shell.needs(program))
        labels.append(f"{PROGRAM}={program.value}")
        run = f'"$SHELL" -l -c "{marked} {program.value}"'
    else:
        run = f'"$SHELL" -c "{marked} \\"$SHELL\\" -l"'
    steps += shell.into(folder, follow)
    lingers = 'loginctl show-user "$(id -u)" --property=Linger --value 2>/dev/null'
    steps.append(f'[ "$({lingers})" != no ] || echo "{_ENDS_AT_LOGOUT}"')
    labelled = " ".join(f"--label {label}" for label in labels)
    steps.append(f'exec herdr-core run --bg --cwd "$PWD" {labelled} -- {run}')
    return _sh("\n".join(steps))


def ends_at_logout(output: str) -> bool:
    """Whether `create` printed that the VM's systemd ends the terminal soon after the user's last
    login does, as lingering is off for them (R_herdr_core): so, soon after Horda ends."""
    return _ENDS_AT_LOGOUT in output.splitlines()


def attach(target: str) -> str:
    """As shell.attach: a `sh` command that attaches the terminal, and ends with 0 once the terminal
    ended, or with shell.GONE, shell.TMUX_FAILED or shell.FAILED. With any other status, the
    connection was lost.

    First it empties the terminal's own history, in the stream that what follows comes in, as
    herdr-core then prints the history again. With no `CSI 2 J`, which would put the screen into
    qtermwidget's history (R_qtermwidget).

    herdr-core takes a key for leaving the terminal, DETACH_KEY for this attach alone: it reads its
    config in a folder of the attach's own, the user's config but for that key, which goes with it
    (R_herdr_core).

    A Program that failed stays in sight, also one that did before the attach: what it said is
    printed then."""
    return _sh(
        f"""{_target(target)}
over() {{
    case "$record" in *'"reason":"exited"'*|*'"reason":"killed"'*) ;; *) exit {shell.GONE};; esac
    case "$record" in *'"{PROGRAM}":'*) ;; *) exit 0;; esac
    case "$record" in *'"reason":"killed"'*|*'"exit_code":0,'*) exit 0;; esac
    exit {shell.FAILED}
}}
[ -n "$t" ] || exit {shell.GONE}
look
if ! live; then
    case "$record" in *'"{PROGRAM}":'*) herdr-core read "$t" --lines 1000;; esac
    over
fi
at=$(mktemp -d "$XDG_RUNTIME_DIR/horda.XXXXXX" 2>/dev/null || mktemp -d) || exit {shell.TMUX_FAILED}
trap 'rm -rf "$at"' EXIT
trap 'exit {_LOST}' HUP TERM
mkdir "$at/herdr-core"
{{
    echo 'detach_key = "ctrl+^"'
    sed '/^[[:space:]]*detach_key[[:space:]]*=/d' \\
        "${{XDG_CONFIG_HOME:-$HOME/.config}}/herdr-core/config.toml" 2>/dev/null
}} >"$at/herdr-core/config.toml"
printf '\\033[H\\033[J\\033[3J'
XDG_CONFIG_HOME="$at" herdr-core attach --history {HISTORY} "$t"
status=$?
look
live || over
[ $status = 0 ] && exit {_LOST}
exit {shell.TMUX_FAILED}"""
    )


def pane_folder(target: str) -> str:
    """As shell.pane_folder: a `sh` command that prints the folder of the program in front."""
    return _sh(
        f"""{_target(target)}
look
if live; then readlink "/proc/$(ps -o tpgid= -p "$(pid)" | tr -d ' ')/cwd"; fi"""
    )


def running(target: str) -> str:
    """As shell.running: a `sh` command that prints the names of what the terminal's own program
    started; nothing if the terminal is gone."""
    return _sh(f"{_target(target)}\nlook\nrunning")


def end(target: str, whatever_runs: bool) -> str:
    """As shell.end: a `sh` command that ends the terminal, or ends with shell.RUNNING and prints
    what runs in it."""
    asked = f"""names=$(running)
if [ -n "$names" ]; then echo "$names"; exit {shell.RUNNING}; fi
"""
    return _sh(
        f"""{_target(target)}
look
live || exit 0
{"" if whatever_runs else asked}herdr-core kill "$t" >/dev/null"""
    )
