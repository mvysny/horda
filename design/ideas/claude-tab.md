# Alt+A C opens Claude Code

**Alt+A C opens Claude Code in the folder, as Alt+A G opens lazygit (`D_lazygit`):** a session named
so that Horda knows it, `"$SHELL" -l -c "echo; exec claude"`, Claude's icon, and a place in the
folder's group. C is free in the menu: G, P and `,` are taken.

Whether it works, waits or is done needs nothing of Claude Code's own: any terminal tab shows what
its program says with OSC 7501 (`D_program_status`). So what one agent needs here is its word, its
letter and its icon; another agent, say OpenCode on Alt+A O, is one more line.

## Decided (2026-12-17)

- Claude Code starts as it is, without a permission mode of Horda's: its auto mode does the job,
  and the VM's own settings say the rest (`Q_mode`, answered by the owner).
- Its state comes from OSC 7501 alone, which `D_program_status` graduated; nothing per agent.

## Open

- `Q_more`: one Claude Code per folder, as lazygit, or another with each Alt+A C, as terminals?
- `Q_app`: a hand-started agent says `app=claude-code`: does that give its tab Claude's icon, from a
  fixed list of Horda's own, as a session named by hand gets lazygit's?
- `Q_missing`: a VM without `claude` on its login shell's PATH says so in the tab's banner and tries
  again, as one without lazygit does?
