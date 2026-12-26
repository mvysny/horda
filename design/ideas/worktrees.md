# What is left of the worktrees

Alt+T and then W opens or makes a git worktree, and D deletes one, see `D_worktrees`.

## Open

- `Q_squashed`: a branch that was merged by squashing looks unmerged to git, so D keeps it, and they
  pile up. Offer to delete it in the dialog, or leave it to the user?
- `Q_ignored`: a project whose `.gitignore` lacks `.claude/worktrees/` shows `.claude/` as
  untracked once there is a worktree, and an agent may commit it. The manual tells the user to add
  the line. Or should Horda add it to the repository's own `.git/info/exclude`, which nobody else
  gets?
- `Q_code_server`: does code-server go on in the VM after its tab closed, with a language server
  that puts files back into the deleted folder? To be tried.
