---
title: Worktrees
nav_order: 6
---

# Worktrees

With a git worktree, an agent works on a branch of its own, beside you or another agent.

## Open or make one

Open Worktree, W in the [action menu](use.md#the-action-menu), lists those of the project you are
in. Type a name, or a part of it: Enter opens the first match in a group of its own, as a project,
or makes a new worktree if none matches, from the commit that your tab's folder is at; with Down you
get to the new one also past a match. From there, C, T, G and F open in the worktree.

Worktrees are where Claude Code has its own, in the project's `.claude/worktrees/`, on a branch such
as `worktree-fix`, so `claude --worktree fix` finds it too, and one that Claude Code made is in the
list. Put `.claude/worktrees/` into the project's `.gitignore`, or git shows them as untracked.

## Delete one

Delete Worktree, D in the action menu, closes all of a worktree's tabs and deletes it. It asks
first, and says which files aren't committed, whether all is merged into what the project has
checked out, and what still runs. Files that git ignores go too. The branch goes if it is merged,
and else stays: W with the same name takes it up again. Close a worktree's last tab, and Horda asks
the same by itself; Enter keeps it.