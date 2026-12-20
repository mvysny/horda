# A path in a terminal opens in the IDE tab

Claude Code names the files it made, above all pictures in its temp folder, as plain text:
`/tmp/claude-1000/…/scratchpad/gradient.png`. To see one, the user copies the path, goes to the IDE
tab, presses Ctrl+O and pastes it. Shift and a click on the path should do all of that, as it opens
a web address today, and show the IDE tab of the terminal's group.

## What it does

- Shift held, a path from the root or from `~/` is underlined under the pointer, which is a hand, as
  a web address is. `:42` after it is a line. Relative paths are left out: from which folder is a
  guess.
- The VM is asked whether the file is there. If not, a toast says so, and no tab changes.
- It opens in the IDE tab of the terminal's group, which opens if the group has none, and Horda shows
  that tab, unless the user left the terminal meanwhile.
- A link that a program set to a `file:` address goes the same way. Nothing of it reaches a program
  on this computer.

## How code-server is told

Not by keys typed into its page: with Ctrl+O on another command, as with IntelliJ's keys, the path
would land in whatever has the focus. Not by an extension: nothing of Horda's is installed in a VM.

Each window of code-server has a socket in the VM that takes JSON, `{"type": "open", "fileURIs":
[…]}`, which is what `code-server <file>` in a terminal sends; and code-server's own socket says
which window shows a folder. So `curl` in the VM, over the terminals' connection, its requests on
stdin. Tried on code-server 4.151.0: the page isn't loaded anew, and a picture from `/tmp` opens in
the project's window.

Asked for a folder, code-server names the window that registered last among those that show the
folder *or one above it*. So for a worktree it may name its project's window, and after a resume the
order is chance. Horda can tell, and look past that window: see the lookup in `horda/opening.py`
once it is there.

Not by loading the page anew with the file in its address, `&payload=`: it opens the file, but the
window's other editors are gone, an unsaved one among them.

## Open

- `Q_wrapped`: Claude Code wraps a long path itself and indents what follows. Join the two lines and
  let the VM say which reading is a file? The first try does.
- `Q_relative`: `horda/links.py:12` is what compilers and Claude Code print most. The pane's current
  folder is a good guess for them, and the VM can say whether the file is there.
- `Q_longest`: code-server should prefer the window with the longest folder that matches. A change
  for upstream, which would make the lookup short.
