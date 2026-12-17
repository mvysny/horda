# A tab says whether its agent works or waits, and Alt+A C opens Claude Code

An agent works for minutes and then waits for the user, while the user is in another tab. Today
only a bell tells, and only from a Claude Code that is set to ring one (`D_bell`).

## What the tools nearest to Horda do

Each guesses per agent, from several sources at once, and keeps fixing the guesses:

- Orca (`R_orca_status`) installs hooks into each agent, which post to a server of its own; it
  falls back on OSC 7501 and on the glyphs in the agents' titles.
- Herdr (`R_herdr`) knows the agent by its process, then matches the screen's last lines and the
  title against 17 regular expressions for Claude Code alone. It took Claude Code's hooks back to
  the session's id, because hooks missed cancels and subagents.
- Claude Code 2.1.228's new spinner broke both glyph tables.

## Proposal

**The state is the terminal's, not the agent's.** OSC 7501 (`R_program_status`) is a terminal's
standard way to hear "working", "waiting on you" (`blocked`, with a reason) or "done" from the
program itself, like the bell and the title (`D_terminal_escapes`). Claude Code sends it, OpenCode,
Codex and pi do too, and so may a build. Horda would read it the way it reads the bell: nothing
about any agent, no screen read.

- Horda's Python already passes every byte that tmux sends on to qtermwidget or pyte. There it
  takes the OSC 7501 reports out and keeps the last one per tab.
- It answers tmux's probe, `OSC 7501 ; ?`, with the same fixed bytes, the only thing sent back.
- The tab shows the state: working, waiting (the message in the tooltip, as plain text through
  `rows.tooltip`), done until the tab is seen, as the bell is now.
- A report is checked as the spec says: state and kind from fixed lists, `app` in its character
  set, `msg` decoded and refused when it holds a control character, and each one under its size
  limit.

**Alt+A C opens Claude Code in the folder, as Alt+A G opens lazygit (`D_lazygit`):** a session named
so that Horda knows it, `"$SHELL" -l -c "echo; exec claude"`, Claude's icon, and a place in the
folder's group. What one agent needs is its word, its letter and its icon; another agent, say
OpenCode on Alt+A O, is one more line.

## What stands in the way

tmux. Up to 3.8a it doesn't answer the probe, so Claude Code in tmux never reports, and it drops a
report that a program sends anyway. tmux's master, for 3.9, answers the probe, keeps each pane's
status and sends the active pane's status on to a client's terminal that answers the probe, which
with one pane per session is just this tab. Until the VMs have tmux 3.9, nothing comes.

## Not taken

- Reading the screen, as Herdr does: rules per agent and per version, and Horda would look inside
  its tabs.
- Reading the title's glyph: `D_bell` says why. Also, once its terminal answers OSC 7501, Claude
  Code drops the glyph from its title.
- Hooks as the source of the state, as Orca does: they go into the agent's own configuration in the
  VM, need a way from the VM back to Horda, and miss cancels and subagents (`R_herdr`).

## Open

- `Q_meanwhile`: until tmux 3.9 is in the VMs, the bell alone? Or hooks given only to the Claude
  Code that Alt+A C starts, with `claude --settings '<json>'`, so nothing in the VM changes, whose
  commands are Horda's own words: one that writes a report wrapped in tmux's passthrough to the
  pane, which needs `allow-passthrough on`, or one that sets a pane option of tmux's that Horda
  reads. Does `--settings` take JSON on the command line?
- `Q_attach`: does tmux 3.9 send the status to a client that attaches after the report, as Horda's
  does after a suspend? Build tmux's master in a container and see.
- `Q_probe`: answer tmux's probe, or tell tmux with `terminal-features` as Horda attaches, as it sets
  the bell's options?
- `Q_tests`: the tests use Fedora's tmux, 3.8; tmux's master built for them, or wait?
- `Q_look`: how does a tab show working, waiting and done beside the bell? Is waiting with a reason
  (a permission, a question, a login) worth more than one mark?
- `Q_mode`: in a VM, which is the sandbox, should Alt+A C start Claude Code in a permission mode
  of its own, auto or bypass? The VM may still hold a token that can push. A preference, or the
  user's own setting in the VM?
- `Q_more`: one Claude Code per folder, as lazygit, or another with each Alt+A C, as terminals?
- `Q_app`: a hand-started agent says `app=claude-code`: does that give its tab Claude's icon, from a
  fixed list of Horda's own, as a session named by hand gets lazygit's?
