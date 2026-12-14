# Terminals in tmux, a tab for every session

Today a terminal tab is `ssh -t` into the VM and a login shell, ended with the tab: a lost
connection, a suspend or a closed Horda kills whatever ran in it, an agent too. Instead each
terminal tab is one tmux session in its VM, and every tmux session in every running VM is a tab.

The owner reaches the VMs only through Horda, so a session that has no tab doesn't exist for
them: a tab for **every** session, also those started by hand. Before shutting a VM down, they
close its tabs, and see on the way that nothing important still runs.

## Rules, as a browser's tabs

- **A tab is a session,** not a window of a shared session per project. Horda's tab bar lists
  them, so a session that Horda makes has tmux's status bar off.
- **The shell ends:** the session ends, and the tab closes, as today.
- **Closing a tab ends its session.** If something still runs in it, Horda asks first, naming it,
  as GNOME Terminal does. Why not only detach: the close button would close nothing, the sessions
  would pile up out of sight, and come back at the next start anyway.
- **Quitting Horda only detaches.** At the next start every session comes back.
- **A lost connection connects again by itself,** to the same session, so nothing is lost: at once,
  then again while it can't, the banner saying why; its button connects at once. On waking from a
  suspend, every terminal connects again at once (logind's `PrepareForSleep`), without waiting the
  15 s that ssh takes to notice.
- **A session that is gone** (the VM was restarted) leaves its tab with what it showed last and a
  banner that says so; closing the tab ends nothing.
- **At start,** Horda asks every running VM for its sessions and opens a tab for each. A VM that is
  off has none: they died with it, so no VM is started for this.

## Fits the invariants

- Horda's sessions are named `horda-<mark>`, the hex mark that `shell.py` makes already; Horda's
  word, so it may go into a command.
- The mark goes into the session's environment, `new-session -e HORDA_TAB=<mark>`, so Alt+T from a
  terminal follows its shell as today: `D_terminal_folder` stays. Not exported in the client's
  environment: a tmux server takes that as its global one, and every later session would have the
  mark. Not `#{pane_current_path}`: that is the agent's folder, which `D_terminal_folder` rejects.
- A session Horda didn't make is named by tmux's id, `$3`, from the VM: checked against a pattern,
  then into the command as base64, as a folder goes. Its name and folder are shown as plain text.
- No control mode (`tmux -CC`, iTerm2's native tabs for tmux windows): Horda would parse what the VM
  prints, on the host, which `D_terminal_escapes` rules out.
- tmux becomes a must in each VM (README). A VM without it: the tab says so.

## Scrolling back — try both

tmux draws on the alternate screen: VTE's 10,000 lines stay empty, and its wheel sends arrow keys,
which go through the shell's history.

- `mouse on`: the wheel scrolls tmux's copy mode; selecting for the clipboard needs Shift+drag, as
  VTE ignores OSC 52 (`R_vte`).
- `terminal-overrides ',*:smcup@:rmcup@'`: tmux draws on the normal screen, so its lines go into
  VTE's own scrollback. Good with one window per session; what came before a reattach isn't there.

Both are fine, and beat a killed terminal. Both are a server's options, so they change the owner's
own sessions too, which is fine: there are no others.

## Steps

1. tmux behind every terminal tab; close ends the session, quit detaches; connecting again by
   itself, and on waking.
2. A tab for every session of every running VM, at start.

## Open

- `Q_detach`: tmux's own detach (prefix d) ends the client with 0, as the session's end does. Tell
  them apart by asking tmux after the client ends, and show a banner instead of closing?
- `Q_code_tabs`: code tabs don't come back after a restart. Not now: terminals first.
