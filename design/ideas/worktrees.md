# Alt+T W opens a git worktree of the project, or makes it, and Alt+T D deletes it with its tabs

An agent that works in a worktree of its own leaves the project's folder alone, so several can work
on one project. Horda shows a worktree well once its folder is open: a group of its own, right
after its project's, its code-server first (`D_tab_groups`). Getting there is the hard part:

- From code-server: Create Worktree… in its Source Control menu, then Open Worktree in New Window,
  which should become a tab of Horda's as Claude Code's chat's does (`D_links`). Read in the code,
  not tried.
- From a terminal: `claude -w fix` makes one, and then no key leads to it. Alt+T and then I shows
  the code-server of the terminal's group, the project's, and Projects can't find the worktree, as
  the list of folders leaves out hidden ones (`folders.LIST_COMMAND`).

## Decided (2026-12-18, the owner's calls)

- **Alt+T and then W** both opens a worktree that is there and makes a new one. W alone, or with
  Alt, where it closes the tab today as the last of Ctrl+Alt+W's keys (`D_keys`, `ActionMenu`, the
  README). Ctrl+Alt+W closes the tab in the menu too, so the menu has to tell two actions with one
  last key apart by what is held.
- **No Shift+C or Shift+I** for Claude Code or code-server in a worktree: after W, the plain letters
  do it.
- **The worktree gets a group of its own, code-server first,** and that tab is shown.
- **Alt+T and then D deletes the worktree,** once a dialog was confirmed: all its tabs close, and
  its folder goes.
- **Horda doesn't watch for deleted folders.** A worktree deleted elsewhere keeps its tabs, whose
  programs soon fail, until Close Project, or D, which then only has the tabs to close.
- **A terminal stays where it was opened,** also when `claude -w` in it makes a worktree and works
  there, as one does whose shell goes to another project. W then lists that worktree.
- **A worktree's group comes right after its project's,** never with another project's in between.
- **Once Horda starts again,** a worktree's terminals are in its group again, and its code-server
  with them. They are already: the session keeps its group (`shell.create`, `Window._found`).

## Proposed: W

It asks for a name, over the list of the project's worktrees. Typing narrows the list; Enter opens
the one picked, or makes the one typed if there is none. From Projects, it is for the row that has
the focus, as T and F are.

- **Horda's worktrees are those in the project's `.claude/worktrees/`,** whoever made them: Claude
  Code's own place. The path alone then says that a group is a worktree's and whose, for the order
  of the groups and for D, also before git was asked. One made elsewhere, such as VS Code's
  `shop.worktrees/<branch>` beside `shop`, is in Projects like any other folder.
- **The list** is `git worktree list --porcelain -z`, run in the tab's folder. It names the main
  one first, also when asked from inside another. One whose folder was deleted by hand is still in
  it, with a `prunable` line: left out.
- **A new one** is `git worktree add -b worktree-fix .claude/worktrees/fix`, in the main worktree's
  folder: Claude Code's name for the branch too, so that `claude -w fix` finds it. If the branch is
  there already, left by a worktree that was deleted, it is checked out, with its commits.
- **It starts from the `HEAD` of the tab's folder.** Claude Code starts from the remote's default
  branch unless its `worktree.baseRef` is `head`, and so leaves out commits that aren't pushed.
- **Why git rather than `claude -w`:** it needs no Claude Code, and Claude Code deletes a worktree
  that it made, or offers to, when it ends, with code-server still open in it. What that gives up:
  `.worktreeinclude`, by which Claude Code copies ignored files such as `.env` into a new one.
- **The name** is typed by the user, but git takes `fix;rm` for a branch, so it goes into the
  command as base64, as a folder does (`D_terminal_folder`), and so does a path from the list, which
  is the VM's word. No `/` in it: `a/b` would be a folder in a folder.
- **What git refuses** is said in the prompt, in git's words.
- **The order of the groups** needs a change for a project without tabs: `tab_groups.arranged` then
  leaves its worktrees as they came, so another project's group may stand between two of them. The
  later ones go after the first.

## Proposed: D

Greyed out but in a worktree's group, so it can't reach a project; and git refuses to delete a main
worktree.

1. **Horda asks the VM what would be lost,** and the dialog says it: changed and untracked files,
   commits that no other branch has, what still runs in the tabs. Cancel is what Enter does
   (`ask_to_end`). With nothing to lose it asks all the same, as ignored files go without a word
   from git, `.env` among them.
2. **The tabs close first,** whatever runs in them: git deletes the folder under a running program,
   which then writes into nothing, or puts a file back while git deletes.
3. **`git worktree remove`,** with `--force` only if the dialog named files that are lost. One that
   is locked stays, and the dialog says git's reason for the lock rather than offering to delete.
   If it fails, a toast says why in git's words; the worktree is still there, for W to open again.
4. **`git branch -d`,** which deletes the branch only if it is merged. One that isn't stays, and the
   dialog says so: the commits are safe, and W with the same name takes it up again.
5. It goes from Recent.

## Open

- `Q_promise`: "Horda itself does only what needs both sides", and a worktree needs only the VM.
  The promise in `AGENTS.md` needs the owner's words for making and deleting one.
- `Q_squashed`: a branch that was merged by squashing looks unmerged to git, so D keeps it, and they
  pile up. Offer to delete it in the dialog, or leave it to the user?
- `Q_ignored`: a project whose `.gitignore` lacks `.claude/worktrees/` shows `.claude/` as
  untracked once there is a worktree, and an agent may commit it. Leave that to the user, or add
  the line to the repository's own `.git/info/exclude`, which nobody else gets?
- `Q_code_server`: does code-server go on in the VM after its tab closed, with a language server
  that puts files back into the deleted folder? To be tried.

## Where the facts are from, for `design/research.md`

- Claude Code's place, branch, `worktree.baseRef`, `.worktreeinclude` and what it deletes when it
  ends: code.claude.com/docs/en/worktrees, read 2026-12-18.
- VS Code's place: the git extension in code-server 4.151.0, `dist/main.js`; that it is what the
  prompt offers wasn't tried.
- What git lists, refuses and deletes, the ignored file that goes, the branch that stays and is
  checked out again, the program whose folder goes, the untracked `.claude/` and `fix;rm`: tried
  with git 2.56.1.
