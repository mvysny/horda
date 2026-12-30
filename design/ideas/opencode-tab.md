# Alt+T O opens OpenCode, as Alt+T C opens Claude Code

Put off on 2026-12-17, the owner's call: Claude Code's tab first, until it is stable.

It was built and taken back: commit `ba78d21` has it, `git show ba78d21`. That commit made
`shell.Program.OPENCODE` and its session `horda-opencode-<mark>`, an icon of Horda's own (a square
O), one rank for the agents' tabs together before the terminals (gone since: a new tab comes right
after the one it was opened from, `D_tab_groups`), OpenCode's icon for a terminal
whose program says `app=opencode`, and parametrized the agents' tests over a stand-in that answers
to either name. Its `tests/python/test_action_menu.py` lacked the menu's new line, which `73d9705` added.

## Open

- `Q_path`: OpenCode's installer puts `~/.opencode/bin` on bash's PATH in `~/.bashrc` alone, which
  Ubuntu's reads only for an interactive shell, so the login shell that Horda asks finds no
  `opencode` there (`R_opencode_path`). The manual telling Ubuntu's users to copy the line into
  `~/.profile`, or Horda looking in `~/.opencode/bin` as well?
