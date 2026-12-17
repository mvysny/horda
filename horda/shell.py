"""The tmux session that a terminal shows: where its shell starts in the VM, or lazygit in its
place, how the terminal attaches to it again, how the next terminal finds where its shell went, and
how it ends. And the sessions that a VM has, each a terminal's."""

import base64
import binascii
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

MARK = "HORDA_TAB"
"""The variable in the environment of a session's shell, and of all that it starts, that says which
terminal it belongs to."""

NO_TMUX = 5
"""`create`'s exit status when the VM has no tmux."""
NO_LAZYGIT = 7
"""`create`'s exit status when the VM's login shell finds no lazygit."""

DETACHED = 3
"""`attach`'s exit status when the terminal was detached from the session, which goes on."""
GONE = 4
"""`attach`'s exit status when there is no such session, as after a restart of the VM."""
TMUX_FAILED = 6
"""`attach`'s exit status when tmux couldn't attach, or refused the keys; it said why in the
terminal."""

RUNNING = 3
"""`end`'s exit status when something still runs in the session, which goes on; it printed what."""

_ID = re.compile(r"\$[0-9]+")

GROUP = "@horda_group"
"""The session's option that says which group of tabs it was opened in, see `create`."""

# The sessions there are, if any: tmux's own name, `:` and `.` replaced, can't hold a colon; the
# group is base64, without a space.
LIST_COMMAND = "; ".join(
    [
        "command -v tmux >/dev/null || exit 0",
        "tmux has-session 2>/dev/null || exit 0",
        'echo "$HOME"',
        "tmux list-sessions -F"
        f' "#{{session_id}} #{{session_created}} #{{{GROUP}}} #{{session_name}}:#{{session_path}}"',
    ]
)

MOST_SESSIONS = 30
"""Of the sessions in a VM, how many get a tab: a VM could make Horda unusable with thousands."""

KEYS = Path(__file__).parent / "tmux.conf"
"""The keys of the terminals, tmux's key table `horda`; `attach` hands it to the VM's tmux."""

TITLE = "#{?#{==:#{pane_title},#{host}},,#{pane_title}}"
"""The terminal's title, tmux's format: the pane's title, empty while it is the host name."""


@dataclass(frozen=True)
class Session:
    """A tmux session that a VM listed. Its name and folder are the VM's: shown as plain text."""

    target: str
    """Its id, `$3`, which only tmux gives out."""
    created: int
    name: str
    folder: str
    """Where it started: below the home folder, or from the root if it starts with `/`."""
    group: str | None = None
    """The folder of the group of tabs it was opened in, below the home folder; empty for the VM's
    own group. None if `create` didn't make it, or a Horda that kept no group did. See
    D_tab_groups."""

    @property
    def mark(self) -> str | None:
        """The mark of its shell, or of its lazygit, if `create` made it."""
        made = re.fullmatch("horda-(?:git-)?([0-9a-f]+)", self.name)
        return made.group(1) if made else None

    @property
    def lazygit(self) -> bool:
        """Whether `create` made it for lazygit. A session named so by hand passes for one: that
        changes only its tab's icon."""
        return re.fullmatch("horda-git-[0-9a-f]+", self.name) is not None


def parse_sessions(output: str) -> list[Session]:
    """Reads what LIST_COMMAND printed, the oldest first. Leaves out a line it can't read, as the
    rest of a folder whose name has a line break."""
    home, *lines = output.split("\n")
    home = home.rstrip("/")
    sessions = []
    for line in lines:
        session_id, _, rest = line.partition(" ")
        created, _, rest = rest.partition(" ")
        group, _, rest = rest.partition(" ")
        name, colon, path = rest.partition(":")
        if not (_ID.fullmatch(session_id) and created.isdigit() and colon):
            continue
        if path == home:
            path = ""
        elif path.startswith(f"{home}/"):
            path = path[len(home) + 1 :]
        sessions.append(Session(session_id, int(created), name, path, _group(group)))
    return sorted(sessions, key=lambda session: (session.created, int(session.target[1:])))


def _group(said: str) -> str | None:
    """The folder that `create` kept as the session's group, `g` and base64; None if there is none,
    or what is there isn't that."""
    if not said.startswith("g"):
        return None
    try:
        return base64.b64decode(said[1:], validate=True).decode()
    except (binascii.Error, UnicodeDecodeError):
        return None


def new_mark() -> str:
    """One for each session: it outlives the connections to it."""
    return secrets.token_hex(8)


def own(mark: str, lazygit: bool = False) -> str:
    """The target of the session that `create` made for this mark: by its whole name."""
    return f"={_name(mark, lazygit)}"


def _name(mark: str, lazygit: bool) -> str:
    return f"horda-git-{mark}" if lazygit else f"horda-{mark}"


def create(
    folder: str, follow: str | None, mark: str, lazygit: bool = False, group: str = ""
) -> str:
    """A `sh` command that makes a session, without attaching to it, whose shell starts in
    `folder`, or where the shell marked `follow` is if it still runs. Its shell is the login shell,
    marked `mark`; it doesn't run yet when the command ends. See D_terminal_folder.

    The session keeps `group`, the folder of the group of tabs it is opened in, below the home
    folder, or empty for the VM's own, so that its tab comes back to that group: in its option
    GROUP, as `g` and base64, which has no space for the listing to split at. See D_tab_groups.

    `folder` is below the home folder, or from the root if it starts with `/`. It comes from the VM,
    so it goes as base64, in which no shell reads anything, and the VM decodes it. Where the other
    shell is never leaves the VM: the folder of the oldest process with its mark, as the shell
    starts before all that it runs, which have the mark too.

    The mark goes into the session's environment, never into tmux's own: the first session starts
    tmux's server, and every later session, also one made by hand, would get the mark of the first.

    With `lazygit`, the login shell only finds lazygit, as a terminal's shell would, and gives its
    place to it; the session ends with lazygit, unless it failed. See D_lazygit.
    """
    assert all(re.fullmatch("[0-9a-f]+", each) for each in (follow or "0", mark))
    encoded = base64.b64encode(folder.encode()).decode()
    home = "" if folder.startswith("/") else "$HOME/"
    steps = [f"command -v tmux >/dev/null || exit {NO_TMUX}"]
    if lazygit:
        steps.append(f'"$SHELL" -l -c "command -v lazygit" >/dev/null 2>&1 || exit {NO_LAZYGIT}')
    steps.append(f'cd "{home}$(echo {encoded} | base64 -d)"')
    if follow is not None:
        steps += [
            # The environment of every process at once: one by one takes ten times as long.
            f"marked=$(grep -lzx {MARK}={follow} /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3)",
            'for p in $(ps -o pid= --sort=start_time -p "$(echo $marked)" 2>/dev/null); do'
            " cd -P /proc/$p/cwd 2>/dev/null; break; done",
        ]
    name = _name(mark, lazygit)
    new = f'exec tmux new-session -d -s {name} -c "$PWD" -e {MARK}={mark}'
    if lazygit:
        # Several words, which tmux runs as they are, rather than one, which it gives to `$SHELL -c`
        # (R_tmux). The empty line keeps what a failed lazygit said in sight, see R_tmux.
        new += f' "$SHELL" -l -c "echo; exec lazygit" ";" set -t ={name}: remain-on-exit failed'
    kept = base64.b64encode(group.encode()).decode()
    # A pane of the session as the target, whose session takes the option: see R_tmux.
    new += f' ";" set -t ={name}: {GROUP} g{kept}'
    steps.append(new)
    return "; ".join(steps)


def attach(target: str) -> str:
    """A `sh` command that attaches the terminal to a session, as `own` or a Session names it, and
    ends with 0 once the session ended. Or with DETACHED, GONE or TMUX_FAILED.

    Without tmux's status bar, as the tab bar lists the sessions, and with the mouse on: the wheel
    scrolls back through what the session showed (R_tmux_scrolling). And detached once the session
    ends, whatever the user's config says: else tmux would show another session, which another tab
    shows already (R_tmux). The bell goes on to the terminal, whatever that config says, as it
    marks the tab (D_bell).

    With the title of the session's pane passed on to the terminal, as a program in it set it,
    once at the attach and again at every change, but not the VM's host name, which is a pane's
    title until a program sets one (R_tmux); see D_terminal_escapes.

    With the keys of KEYS alone and no prefix, whatever the user's config binds: those would open
    windows that no tab shows, or show another session in the tab. The table is the server's, so it
    goes to tmux at every attach; the options are the session's, and stay with it. As base64 for its
    quotes, which bash and fish read differently, see `ssh.in_sh`.
    """
    keys = base64.b64encode(KEYS.read_bytes()).decode()
    return "; ".join(
        [
            _target(target),
            f'tmux has-session -t "$t" 2>/dev/null || exit {GONE}',
            f"echo {keys} | base64 -d | tmux source-file - || exit {TMUX_FAILED}",
            'tmux attach-session -t "$t" ";" set status off ";" set mouse on'
            ' ";" set detach-on-destroy on ";" set key-table horda ";" set prefix None'
            ' ";" set prefix2 None ";" set bell-action any ";" set visual-bell off'
            f' ";" set -w monitor-bell on ";" set set-titles on ";" set set-titles-string "{TITLE}"'
            f" || exit {TMUX_FAILED}",
            # The client ends with 0 also when something detached it, from here or elsewhere.
            f'if tmux has-session -t "$t" 2>/dev/null; then exit {DETACHED}; fi',
            "exit 0",
        ]
    )


def end(target: str, whatever_runs: bool) -> str:
    """A `sh` command that ends the session, unless something other than its shells runs in it
    and not `whatever_runs`: then it prints the names of what runs, one a line, and ends with
    RUNNING. Ends with 0 also if the session was gone already."""
    steps = [_target(target), 'tmux has-session -t "$t" 2>/dev/null || exit 0']
    if not whatever_runs:
        # What each pane's own program, mostly a shell, started: an agent, an editor, a build.
        steps += [
            'running=$(for p in $(tmux list-panes -s -t "$t" -F "#{pane_pid}"); do'
            " ps -o comm= --ppid $p; done)",
            f'if [ -n "$running" ]; then echo "$running"; exit {RUNNING}; fi',
        ]
    steps.append('tmux kill-session -t "$t"')
    return "; ".join(steps)


def _target(target: str) -> str:
    """Into `$t`: as base64, for the `$` of an id, though nothing else special gets in."""
    assert re.fullmatch(r"=horda-(?:git-)?[0-9a-f]+|\$[0-9]+", target)
    return f"t=$(echo {base64.b64encode(target.encode()).decode()} | base64 -d)"
