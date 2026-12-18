# Alt+T opens a git worktree of the project, makes it if it's new, and its tabs go when it does

An agent that works in a worktree of its own leaves the project's folder alone, so several can work
on one project. Horda shows a worktree well once its folder is open: a group of its own, right
after its project's, its code-server first (`D_tab_groups`). Getting there is the hard part:

- From code-server: Create Worktree… in its Source Control menu, then Open Worktree in New Window,
  which should become a tab of Horda's as Claude Code's chat's does (`D_links`). Read in the code,
  not tried.
- From a terminal: `claude -w fix` makes one, and then no key leads to it. Alt+T and then I shows
  the code-server of the terminal's group, the project's, and Projects can't find the worktree, as
  the list of folders leaves out hidden ones (`folders.LIST_COMMAND`).

## Decided (2026-12-18, the owner's call)

- One line in Alt+T's menu, "Worktree…", both opens a worktree that is there and makes a new one.
- Once a worktree is deleted, all its tabs close, as their folder is gone.

## Proposed

The line asks for a name, over the list of the project's worktrees, whoever made them. Typing
narrows the list; Enter opens the one picked, or makes the one typed if there is none. Either way
the worktree's code-server comes up in its own group, and from there Alt+T and then C, T, G and F
open in the worktree, as they do in any folder. From Projects, it is for the row that has the
focus, as T and F are.

- **The list** is `git worktree list --porcelain -z`, run in the tab's folder. It names the main
  one first, also when asked from inside another. One whose folder was deleted by hand is still in
  it, with a `prunable` line: left out. One outside the home is shown but can't be opened, as no
  folder there can (`D_links`).
- **A new one** is `git worktree add -b worktree-fix .claude/worktrees/fix`, in the main worktree's
  folder: Claude Code's own place and name for the branch, so that `claude -w fix` finds it too.
  There is no standard place: git takes any, and VS Code makes `shop.worktrees/<branch>` beside
  `shop`, whose group wouldn't come after the project's.
- **It starts from the `HEAD` of the tab's folder.** Claude Code starts from the remote's default
  branch unless its `worktree.baseRef` is `head`, and so leaves out commits that aren't pushed.
- **Why git rather than `claude -w`:** it needs no Claude Code, and Claude Code deletes a worktree
  that it made, or offers to, when it ends, with code-server still open in it. What that gives up:
  `.worktreeinclude`, by which Claude Code copies ignored files such as `.env` into a new one.
- **The name** is typed by the user, but git takes `fix;rm` for a branch, so it goes into the
  command as base64, as a folder does (`D_terminal_folder`), and so does a path from the list, which
  is the VM's word. No `/` in it: `a/b` would be a folder in a folder.
- **What git refuses** is said in the prompt, in git's words: the branch is there already, or the
  folder was deleted but git still has it registered.
- Horda deletes no worktree: git, code-server's Delete Worktree… and Claude Code do.

### When a worktree is deleted

- Its tabs are those of its group: code-server, terminals, lazygit, Claude Codes and Files. A
  terminal of the project's group whose shell went into the worktree stays, as a tab stays in its
  group wherever its shell goes.
- Only the VM's answer that the folder isn't there closes them. A VM that is off, a lost connection
  or a command that failed says nothing about the folder, and closes nothing.
- It goes from Recent as well. Recent shows any folder inside a listed project without knowing
  whether it is there (`folders.Listing.has`), so one deleted while Horda was closed would still be
  offered: Horda asks before it opens one, too.

## Open

- `Q_key`: W, or N for new? W says worktree, but in the menu it closes the tab today, as the last
  of an action's keys does it, whatever is held (`D_keys`, `ActionMenu`, and the README says so).
  Leaning to W: in the menu, W alone or with Alt is then the worktree, and Ctrl+Alt+W still closes
  the tab, there as everywhere. Whoever presses W to close gets a prompt, and Escape is all it
  costs. The menu then has to tell two actions with one last key apart by what is held.
- `Q_shift`: Shift+C and Shift+I in the menu, for Claude Code and code-server in a worktree? Leaning
  to no: it doubles the letters, each would ask for the name again, and G, T and F would want theirs
  too. After W, the plain letters do it.
- `Q_running`: what of a tab where something still works? An agent that merges its branch and then
  deletes its own worktree is in the middle of its answer, and closing the tab ends its session
  (`D_terminal_tmux`), its last words with it. `shell.end`'s check doesn't see it: it looks for what
  Claude Code started, and one that is thinking started nothing. Leaning to: such a tab closes once
  its program says it no longer works (`D_program_status`), one where `shell.end` finds something
  running once that ended, and Files once its copy did. Without tmux 3.9 no program says so.
- `Q_noticed`: how does Horda learn of it? The list of folders has no hidden ones and is made
  once. Leaning to asking for the folders of all the open worktrees of a VM at once, every few
  seconds, through the connection that its terminals share (`horda.master`), which a group with
  code-server alone would then have to hold as well. Twice gone before anything closes, for a
  worktree that is deleted and made again at once?
- `Q_any_folder`: only worktrees, or any folder with a group, as a project that was deleted or
  renamed? The same check would do. Only worktrees were asked for.
- `Q_ignored`: a project whose `.gitignore` lacks `.claude/worktrees/` shows `.claude/` as
  untracked once there is a worktree, and an agent may commit it. Leave that to the user, or add
  the line to the repository's own `.git/info/exclude`, which nobody else gets?
- `Q_promise`: "Horda itself does only what needs both sides", and making a worktree needs only the
  VM. One git command, for the sake of the tabs, or list and open alone, with the making left to
  `claude -w` and code-server? If it makes them, the promise in `AGENTS.md` needs the owner's words.

## Where the facts are from, for `design/research.md`

- Claude Code's place, branch, `worktree.baseRef`, `.worktreeinclude` and what it deletes when it
  ends: code.claude.com/docs/en/worktrees, read 2026-12-18.
- VS Code's place: the git extension in code-server 4.151.0, `dist/main.js`; that it is what the
  prompt offers wasn't tried.
- git's list, its `prunable`, its refusals, the untracked `.claude/` and `fix;rm`: tried with git
  2.56.1.
