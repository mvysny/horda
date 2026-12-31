"""The tmux session that a terminal shows: where its shell starts in the VM, or lazygit or Claude
Code in its place, how the terminal attaches to it again, how the next terminal finds where its
shell went, and how it ends. And the sessions that a VM has, each a terminal's. horda.herdr does the
same with herdr-core, and has the exit statuses and what else isn't tmux's from here; horda.keeper
picks one of the two."""

import base64
import binascii
import os
import re
import secrets
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

NAME = "tmux"
"""What the user knows it by."""

HISTORY = 0
"""How many lines that scrolled off the terminal keeps itself: none, as tmux keeps them."""

MARK = "HORDA_TAB"
"""The variable in the environment of a session's shell, and of all that it starts, that says which
terminal it belongs to."""

NO_TMUX = 5
"""`create`'s exit status when the VM has no tmux, or no herdr-core."""
NO_PROGRAM = 7
"""`create`'s exit status when the VM's login shell finds no such Program."""

DETACHED = 3
"""`attach`'s exit status when the terminal was detached from the session, which goes on."""
GONE = 4
"""`attach`'s exit status when there is no such session, as after a restart of the VM."""
TMUX_FAILED = 6
"""`attach`'s exit status when tmux couldn't attach, or refused the keys, or when herdr-core
couldn't attach; it said why in the terminal."""
FAILED = 8
"""`attach`'s exit status when the Program that the session was made for failed, with herdr-core
alone: tmux keeps such a session, and what the program said, in sight itself."""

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

BELL = base64.b64encode(b"\a").decode()
"""What rings a terminal, for a command that can't hold a backslash, see `ssh.in_sh`."""

TITLE = "#{?#{==:#{pane_title},#{host}},,#{pane_title}}"
"""The terminal's title, tmux's format: the pane's title, empty while it is the host name."""


class Program(Enum):
    """What a session runs in place of its shell, which the VM's login shell finds: lazygit
    (D_lazygit) or Claude Code (D_claude). The value is the command, Horda's own word."""

    LAZYGIT = "lazygit"
    CLAUDE = "claude"

    @property
    def tag(self) -> str:
        """What the session's name says of it, between `horda-` and the mark."""
        return "git" if self is Program.LAZYGIT else "claude"


_TAGS = {program.tag: program for program in Program}
_NAME = re.compile(r"horda-(?:(git|claude)-)?([0-9a-f]+)")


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
    def key(self) -> str:
        """What no other session of the VM has, nor had: its mark, or for one that `create` didn't
        make its id and when it was made, as a keeper that starts anew gives out the ids again."""
        return self.mark or f"{self.target} {self.created}"

    @property
    def mark(self) -> str | None:
        """The mark of its shell, or of its Program, if `create` made it."""
        made = _NAME.fullmatch(self.name)
        return made.group(2) if made else None

    @property
    def program(self) -> Program | None:
        """What `create` made it for, if not a shell. A session named so by hand passes for one:
        that changes only its tab."""
        made = _NAME.fullmatch(self.name)
        return _TAGS[made.group(1)] if made and made.group(1) else None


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
        folder = below_home(path, home)
        sessions.append(Session(session_id, int(created), name, folder, read_group(group)))
    return sorted(sessions, key=lambda session: (session.created, int(session.target[1:])))


def below_home(path: str, home: str) -> str:
    """A path from the root as Session.folder has it; `home` without a `/` at its end."""
    if path == home:
        return ""
    return path.removeprefix(f"{home}/")


def kept_group(group: str) -> str:
    """The folder of a session's group as `create` keeps it: `g` and base64."""
    return f"g{base64.b64encode(os.fsencode(group)).decode()}"


def read_group(said: str) -> str | None:
    """The folder that `create` kept as the session's group, see `kept_group`; None if there is
    none, or what is there isn't that."""
    if not said.startswith("g"):
        return None
    try:
        return os.fsdecode(base64.b64decode(said[1:], validate=True))
    except binascii.Error:
        return None


def ends_at_logout(output: str) -> bool:
    """Whether `create` printed that the session ends with the user's last login: never, as tmux
    goes on (R_herdr_core)."""
    return False


def new_mark() -> str:
    """One for each session: it outlives the connections to it."""
    return secrets.token_hex(8)


def own(mark: str, program: Program | None = None) -> str:
    """The target of the session that `create` made for this mark: by its whole name."""
    return f"={session_name(mark, program)}"


def session_name(mark: str, program: Program | None) -> str:
    """What `create` names the session, which Session.mark and Session.program read."""
    return f"horda-{program.tag}-{mark}" if program else f"horda-{mark}"


def into(folder: str, follow: str | None) -> list[str]:
    """The steps of a `sh` command that go to `folder`, or to where the shell marked `follow` is if
    it still runs; see `create`."""
    assert follow is None or re.fullmatch("[0-9a-f]+", follow)
    encoded = base64.b64encode(os.fsencode(folder)).decode()
    home = "" if folder.startswith("/") else "$HOME/"
    steps = [f'cd "{home}$(echo {encoded} | base64 -d)"']
    if follow is not None:
        steps += [
            # The environment of every process at once: one by one takes ten times as long.
            f"marked=$(grep -lzx {MARK}={follow} /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3)",
            'for p in $(ps -o pid= --sort=start_time -p "$(echo $marked)" 2>/dev/null); do'
            " cd -P /proc/$p/cwd 2>/dev/null; break; done",
        ]
    return steps


def whereabouts(folder: str, follow: str | None) -> str:
    """A `sh` command that prints the home folder, and then the folder that `create` would start a
    shell in, each whole, with no link in it, and ended by a NUL."""
    steps = [
        'cd "$HOME"',
        'home="$(pwd -P)"',
        *into(folder, follow),
        'find "$home" "$(pwd -P)" -maxdepth 0 -print0',
    ]
    return "; ".join(steps)


def needs(program: Program) -> str:
    """The step of a `sh` command that ends it with NO_PROGRAM unless the login shell finds this."""
    found = f'"$SHELL" -l -c "command -v {program.value}" >/dev/null 2>&1'
    return f"{found} || exit {NO_PROGRAM}"


def create(
    folder: str, follow: str | None, mark: str, program: Program | None = None, group: str = ""
) -> str:
    """A `sh` command that makes a session, without attaching to it, whose shell starts in
    `folder`, or where the shell marked `follow` is if it still runs. Its shell is the login shell,
    marked `mark`; it doesn't run yet when the command ends. See D_terminal_folder.

    The session keeps `group`, the folder of the group of tabs it is opened in, below the home
    folder, or empty for the VM's own, so that its tab comes back to that group: in its option
    GROUP, as `g` and base64, which has no space for the listing to split at. See D_tab_groups.

    `folder` is below the home folder, or from the root if it starts with `/`; as os.fsdecode() has
    it, whose bytes need not be UTF-8, and so is `group`. It comes from the VM, so it goes as
    base64, in which no shell reads anything, and the VM decodes it. Where the other
    shell is never leaves the VM: the folder of the oldest process with its mark, as the shell
    starts before all that it runs, which have the mark too.

    The mark goes into the session's environment, never into tmux's own: the first session starts
    tmux's server, and every later session, also one made by hand, would get the mark of the first.

    With a `program`, the login shell only finds it, as a terminal's shell would, and gives its
    place to it; the session ends with the program, unless it failed. See D_lazygit and D_claude.
    """
    assert re.fullmatch("[0-9a-f]+", mark)
    steps = [f"command -v tmux >/dev/null || exit {NO_TMUX}"]
    if program:
        steps.append(needs(program))
    steps += into(folder, follow)
    name = session_name(mark, program)
    new = f'exec tmux new-session -d -s {name} -c "$PWD" -e {MARK}={mark}'
    if program:
        # Several words, which tmux runs as they are, rather than one, which it gives to `$SHELL -c`
        # (R_tmux). The empty line keeps what a failed program said in sight, see R_tmux.
        run = f'"$SHELL" -l -c "echo; exec {program.value}"'
        new += f' {run} ";" set -t ={name}: remain-on-exit failed'
    # A pane of the session as the target, whose session takes the option: see R_tmux.
    new += f' ";" set -t ={name}: {GROUP} {kept_group(group)}'
    steps.append(new)
    return "; ".join(steps)


def attach(target: str) -> str:
    """A `sh` command that attaches the terminal to a session, as `own` or a Session names it, and
    ends with 0 once the session ended. Or with DETACHED, GONE or TMUX_FAILED.

    Without tmux's status bar, as Horda's tabs list the sessions, and with the mouse on: the wheel
    scrolls back through what the session showed (R_tmux_scrolling). And detached once the session
    ends, whatever the user's config says: else tmux would show another session, which another tab
    shows already (R_tmux). The bell goes on to the terminal, whatever that config says, as it
    marks the tab (D_bell). One rung while no client was attached rings the terminal just before
    the attach, which makes tmux forget it: only the current window's, the one that the attach
    shows, as tmux would keep another's and it would ring at every attach (R_tmux).

    With the title of the session's pane passed on to the terminal, as a program in it set it,
    once at the attach and again at every change, but not the VM's host name, which is a pane's
    title until a program sets one (R_tmux); see D_terminal_escapes.

    With the keys of KEYS alone and no prefix, whatever the user's config binds: those would open
    windows that no tab shows, or show another session in the tab. The table is the server's, so it
    goes to tmux at every attach; the options are the session's, and stay with it. As base64 for its
    quotes, which bash and fish read differently, see `ssh.in_sh`.

    With the links that programs set, OSC 8, passed on to the terminal, which says it has them,
    `-T hyperlinks`, for this client alone: unless tmux is older than 3.2 and refuses `-T`, which
    `tmux -T hyperlinks -V` finds out first (R_tmux). See D_terminal_links.
    """
    keys = base64.b64encode(KEYS.read_bytes()).decode()
    return "; ".join(
        [
            _target(target),
            f'tmux has-session -t "$t" 2>/dev/null || exit {GONE}',
            f"echo {keys} | base64 -d | tmux source-file - || exit {TMUX_FAILED}",
            'rang=$(tmux display-message -p -t "$t:" "#{window_bell_flag}")',
            f'if [ "$rang" = 1 ]; then echo {BELL} | base64 -d; fi',
            "set --",
            "if tmux -T hyperlinks -V >/dev/null 2>&1; then set -- -T hyperlinks; fi",
            'tmux "$@" attach-session -t "$t" ";" set status off ";" set mouse on'
            ' ";" set detach-on-destroy on ";" set key-table horda ";" set prefix None'
            ' ";" set prefix2 None ";" set bell-action any ";" set visual-bell off'
            f' ";" set -w monitor-bell on ";" set set-titles on ";" set set-titles-string "{TITLE}"'
            f" || exit {TMUX_FAILED}",
            # The client ends with 0 also when something detached it, from here or elsewhere.
            f'if tmux has-session -t "$t" 2>/dev/null; then exit {DETACHED}; fi',
            "exit 0",
        ]
    )


def pane_folder(target: str) -> str:
    """A `sh` command that prints the folder that the session's pane is in now, as tmux has it:
    that of the program in front, such as Claude Code; nothing if the session is gone."""
    shown = 'tmux display-message -p -t "$t:" "#{pane_current_path}" 2>/dev/null'
    return f"{_target(target)}; {shown}"


def running(target: str) -> str:
    """A `sh` command that prints the names of what runs in the session other than its panes' own
    programs, mostly shells: an agent, an editor, a build; one a line, and nothing if the session
    is gone."""
    return f"{_target(target)}; {_RUNNING} 2>/dev/null"


_RUNNING = 'for p in $(tmux list-panes -s -t "$t" -F "#{pane_pid}"); do ps -o comm= --ppid $p; done'
"""Prints what each pane's own program started, in the session `$t`."""


def end(target: str, whatever_runs: bool) -> str:
    """A `sh` command that ends the session, unless something other than its shells runs in it
    and not `whatever_runs`: then it prints the names of what runs, one a line, and ends with
    RUNNING. Ends with 0 also if the session was gone already."""
    steps = [_target(target), 'tmux has-session -t "$t" 2>/dev/null || exit 0']
    if not whatever_runs:
        steps += [
            f"running=$({_RUNNING})",
            f'if [ -n "$running" ]; then echo "$running"; exit {RUNNING}; fi',
        ]
    steps.append('tmux kill-session -t "$t"')
    return "; ".join(steps)


def _target(target: str) -> str:
    """Into `$t`: as base64, for the `$` of an id, though nothing else special gets in."""
    assert re.fullmatch(r"=horda-(?:(?:git|claude)-)?[0-9a-f]+|\$[0-9]+", target)
    return f"t=$(echo {base64.b64encode(target.encode()).decode()} | base64 -d)"
