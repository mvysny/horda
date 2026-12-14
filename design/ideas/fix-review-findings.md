# Fix what the review of the first code-server version found

What is left of 23 problems, found on 2026-12-14 by reviewing commit `f2aa69d`, whose tests all
pass. Each says what goes wrong, then the fix that was proposed. They were reproduced or measured
unless marked *not reproduced*. Delete an entry once its fix and a test for it are in, and the file
after the last.

Suggested order: the sections from top to bottom, one commit each.

## Keys and focus

- **After Start, Enter doesn't open the match.** Key capture puts the letters into the search without
  moving the focus there, so Enter goes to whatever has it. The test for Start stops before Enter.
  *Fix:* move the focus to the search entry when a search starts, without selecting its text.
- **A tab in the background takes the keyboard.** `CodeTab._load()` always grabs the focus, also when
  the connection arrives while the user types in another tab. *Fix:* only if the tab is mapped; the
  `map` handler does the rest.
- **Ctrl+Home, Ctrl+End and Ctrl+Tab change Horda's tab** instead of reaching code-server, as do
  Ctrl+PageUp and Ctrl+PageDown, because Adw.TabView has shortcuts of its own, all on by default. README
  promises that all other keys go to code-server. *Fix:*
  `set_shortcuts(Adw.TabViewShortcuts.NONE)`, as `Window._switch` has the keys Horda wants.
- **Escape does nothing once the focus is in the matches.** Only the search entry's `stop-search` is
  handled. *Fix:* handle Escape for the whole of `ProjectsTab`.
- **The selection jumps back to the first match.** Any change in any VM rebuilds `FolderList`, and an
  unreachable VM reports a change at every retry, so Enter opens the wrong folder. *Fix:* in
  `VMRow._failed`, call `_changed()` only if something did change, and keep the focused folder when the
  list is rebuilt.
- **Alt+1 to Alt+9 where digits need Shift,** on French, Czech or Slovak keyboards: `Window._switch`
  compares the typed character, which is `&` or `+` there. *Not reproduced:* the test compositor has
  only a US keyboard. *Fix:* compare the key's place, the `code` that the handler gets and drops.

## Finding folders

- **One failed refresh hides all folders of a running VM.** The first letter typed asks every VM again,
  and `VMRow._failed` sets `listing` to None, although `refresh` promises that the old ones stay. A VM
  that is busy for 5 seconds is enough. *Fix:* keep the old listing while the VM runs, and show the
  problem next to it.
- **A listing that was cut off counts as complete.** `VMRow._got_folders` ignores the error if there is
  any output, which is meant for folders that `find` may not read, but covers a lost connection too.
  *Not reproduced.* *Fix:* treat ssh's exit status 255 as a failure, which needs the exit status in
  `process.Answer`.
- **Enter is lost if the VMs haven't answered yet.** Right after the start the list says "No such
  folder", and `_open_first()` drops the wish to open. The test helper `open_folder` avoids it by
  waiting. *Fix:* tell `FolderList` whether VMs are still being asked, say so, and keep `_open_best`
  until they answered.
- **Folders behind a symbolic link are never found,** such as `~/work` that links to `/data/work`:
  `find` in `folders.LIST_COMMAND` doesn't follow links, while fzf's Alt+C does. *Fix:* `find -L` or
  `-xtype d`, after checking what loops and links out of the home do to it.

## ssh and the connection

- **Two VMs on a box can get the same host key name.** `ssh.host_name` makes `web-1` of `web 1`, and
  `vm` of any name without Latin letters or digits. Once the key of one is accepted, ssh refuses the
  other, and the advice in the window can't help. *Fix:* add a part of the UUID to the alias whenever
  the name had to be changed.
- **`RemoteCommand` or `RequestTTY force` in `~/.ssh/config` break a box or VM.** With the first, ssh
  refuses to run; with the second every line ends in a carriage return, and the box stays at
  "Connecting…" without an error. *Fix:* `-T` and `-o RemoteCommand=none` in `_SSH`.
- **A configured `LocalForward` whose port is taken blocks the tab.** `in_vm` with a `forward` leaves
  `ClearAllForwardings` out, as it would drop the `-L` too, and `ExitOnForwardFailure` makes the user's
  own forwards fatal. Seen in what `ssh -G` prints. *Fix:* open; perhaps a generated config.
- **Two VMs can get the same local port,** as `local_port` is the UUID modulo 12000: about 0.4% with 10
  VMs, 6% with 40, calculated. Then they can never be open together, and the message doesn't name the
  other VM. *Fix:* keep the ports in `state.json` and take the next free one, or at least name the other
  VM.
- **A changed port or password isn't read again** while any tab of the VM is open, so "Try again" fails
  the same way and a new tab logs in with the old password. *Not reproduced.* *Fix:* "Try again"
  connects anew, or `config.yaml` is read before each `_load()`.

## Smaller

- **Start can stay disabled at "starting…"** if the VM ends before the box's next report: the state is
  off before and after, so `VMRow.update` returns early. *Fix:* reset the row at the first report after
  a start, whatever it says.
- **A refused download can replace the page** with "code-server doesn't answer", if a normal link turns
  into a download; the test covers only `<a download>`. *Fix:* `CodeTab._load_failed` also ignores
  `WebKit.PolicyError.FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE`.
