"""The tmux session that a terminal shows: where its shell starts in the VM, how the terminal
attaches to it again, how the next terminal finds where its shell went, and how it ends."""

import base64
import re
import secrets

MARK = "HORDA_TAB"
"""The variable in the environment of a session's shell, and of all that it starts, that says which
terminal it belongs to."""

NO_TMUX = 5
"""`create`'s exit status when the VM has no tmux."""

DETACHED = 3
"""`attach`'s exit status when the terminal was detached from the session, which goes on."""
GONE = 4
"""`attach`'s exit status when there is no such session, as after a restart of the VM."""
TMUX_FAILED = 6
"""`attach`'s exit status when tmux couldn't attach; it said why in the terminal."""

RUNNING = 3
"""`end`'s exit status when something still runs in the session, which goes on; it printed what."""

_ID = re.compile(r"\$[0-9]+")


def new_mark() -> str:
    """One for each session: it outlives the connections to it."""
    return secrets.token_hex(8)


def own(mark: str) -> str:
    """The target of the session that `create` made for this mark: by its whole name."""
    return f"=horda-{mark}"


def found(session_id: str) -> str:
    """The target of a session that tmux listed: by its id, which only tmux gives out. Raises
    ValueError if the VM answered something else."""
    if not _ID.fullmatch(session_id):
        raise ValueError(f"not a session id: {session_id!r}")
    return session_id


def create(folder: str, follow: str | None, mark: str) -> str:
    """A `sh` command that makes a session, without attaching to it, whose shell starts in
    `folder`, or where the shell marked `follow` is if it still runs. Its shell is the login shell,
    marked `mark`; it doesn't run yet when the command ends. See D_terminal_folder.

    `folder` is below the home folder, or from the root if it starts with `/`. It comes from the VM,
    so it goes as base64, in which no shell reads anything, and the VM decodes it. Where the other
    shell is never leaves the VM: the folder of the oldest process with its mark, as the shell
    starts before all that it runs, which have the mark too.

    The mark goes into the session's environment, never into tmux's own: the first session starts
    tmux's server, and every later session, also one made by hand, would get the mark of the first.
    """
    assert all(re.fullmatch("[0-9a-f]+", each) for each in (follow or "0", mark))
    encoded = base64.b64encode(folder.encode()).decode()
    home = "" if folder.startswith("/") else "$HOME/"
    steps = [
        f"command -v tmux >/dev/null || exit {NO_TMUX}",
        f'cd "{home}$(echo {encoded} | base64 -d)"',
    ]
    if follow is not None:
        steps += [
            # The environment of every process at once: one by one takes ten times as long.
            f"marked=$(grep -lzx {MARK}={follow} /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3)",
            'for p in $(ps -o pid= --sort=start_time -p "$(echo $marked)" 2>/dev/null); do'
            " cd -P /proc/$p/cwd 2>/dev/null; break; done",
        ]
    steps.append(f'exec tmux new-session -d -s horda-{mark} -c "$PWD" -e {MARK}={mark}')
    return "; ".join(steps)


def attach(target: str) -> str:
    """A `sh` command that attaches the terminal to a session, as `own` or `found` named it, and
    ends with 0 once the session ended. Or with DETACHED, GONE or TMUX_FAILED.

    Without tmux's status bar, as the tab bar lists the sessions, and with the mouse on: the wheel
    scrolls back through what the session showed (R_tmux_scrolling).
    """
    return "; ".join(
        [
            _target(target),
            f'tmux has-session -t "$t" 2>/dev/null || exit {GONE}',
            'tmux attach-session -t "$t" ";" set status off ";" set mouse on'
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
    """Into `$t`: as base64, though `own` and `found` let nothing special in, for its `$`."""
    assert re.fullmatch(r"=horda-[0-9a-f]+|\$[0-9]+", target)
    return f"t=$(echo {base64.b64encode(target.encode()).decode()} | base64 -d)"
