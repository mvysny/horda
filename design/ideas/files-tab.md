# A Files tab that copies between this computer and a VM

A very simple commander, in the manner of Krusader and Midnight Commander: a tab with two panes,
this computer's files in one and a VM's in the other, to copy files both ways over the connection
that the VM's terminals share. Brainstormed on 2026-12-18.

Copying is the main use, the owner's call, and the reason for it to be Horda's own: a program in the
VM has only the VM's files, so no tab that shows one can do it. Today it takes `scp` by hand, and
Horda says so when it refuses a download (`code_tab._refuse`, the README). Tidying up a VM's home
folder comes along with it, which code-server is poor at.

## The promise it changes

"It opens tabs and never looks inside them" rules out a file tree today. The promises are the
owner's to write; proposed:

> **It opens tabs and never looks inside them.** No agent chat, no diff viewer, no editor: those are
> programs in the VM that a tab shows. Horda itself does only what needs both sides, such as copying
> files between this computer and a VM.

Links that open in the browser, an app's port and a bell's notification are of that kind already.

## Decided (the owner, 2026-12-18)

- **Two panes of plain lists,** as a commander has, not Nautilus's icons.
- **The tab belongs to one VM,** as every other tab does, and copies to and from that VM alone. To
  another VM, a file is copied to this computer first, and from there in the other VM's tab.
- **The right pane is always the VM's,** so the hands learn which side is which. The left one is
  this computer's at first, and turns to the VM and back. Both local can't be, and makes no sense:
  Krusader does that, and far more.
- **The title bar of a pane shows its path, and its colour says whose it is:** the VM's colour, or a
  neutral grey for this computer.
- **Hidden files show** by default.
- **It copies, moves, renames, makes folders and deletes.** Perhaps it views a file as text, and
  refuses a binary one.
- **It opens no file,** but starts a terminal in the folder it shows.
- **Two kinds of copy:** between this computer and the VM over SFTP; and with both panes the VM's,
  the VM does the work itself, and the files don't come through this computer.
- **A simple dialog while it copies, modal for the tab alone:** the panes wait, the other tabs go
  on. So one copy at a time in a tab, with no queue and none in the background.
- **Whether typing in a terminal lags meanwhile is not measured first.** If it bites, see "If typing
  lags" below.

## Proposed

```
┌ this computer ⇄  ~/Downloads ────────────┐┌ web on tower  ~/work/shop ───────────────┐
│ Name                    Size  Modified   ││ Name                    Size  Modified   │
│ ..                                       ││ ..                                       │
│ invoices/                     12-02 09:14││ .git/                         12-18 10:02│
│ logo.png              48 KiB  12-17 16:40││ src/                          12-18 09:55│
│ dump.sql.gz          212 MiB  12-18 08:01││ .env                   312 B  12-01 11:20│
│                                          ││ README.md            4.1 KiB  12-16 14:33│
├──────────────────────────────────────────┤├──────────────────────────────────────────┤
│ 2 of 3 selected, 212 MiB                 ││ 5 entries                                │
└──────────────────────────────────────────┘└──────────────────────────────────────────┘
  F3 View   F5 Copy   F6 Move   F7 New Folder   F8 Delete
```

- **Opens** with Alt+T and then F, in the folder where Alt+T and then T would open a terminal
  (`D_terminal_folder`). From a VM's row in Projects too, in the home folder there, where lazygit is
  greyed out.
- **The left pane turns** with a button in its title bar.
- **The pane that has the focus stands out** by more than its title bar's colour, as both bars have
  the VM's colour when both panes are the VM's: deleting on the wrong side is the mistake to guard
  against. The bar also names this computer or the VM, for whoever can't tell the colours apart.
- **Keys:** Tab changes the pane, Enter goes into a folder and Backspace out of it, Insert selects
  and steps down, Shift and the arrows select too, typing jumps to a name, Alt+. hides and shows the
  hidden files. The F keys are the buttons at the bottom, as the mouse has to do too.
- **A terminal in the folder shown needs no key of its own:** Alt+T and then T opens one in the
  folder that a tab shows, and so do G lazygit, I code-server and C Claude Code. Here that is the
  folder of the VM's pane, also while this computer's has the focus; with both panes the VM's, the
  one that has the focus.
- **F3 views text,** to see whether it is the right file before it is copied or deleted: plain, the
  first MiB alone, and a file with a NUL byte in its first 8 KiB counts as binary, as git has it.
  No search, no colours: that is `less` in a terminal. Enter on a file does the same.
- **F8 asks first.** On this computer it moves to the Trash; in a VM the file is gone, and the
  question says so.
- **Files dropped** from Nautilus onto the VM's pane are copied there. Not the other way: the file
  would have to be on this computer by the time it is dropped; the local pane is for that.
- **The dialog** names the file, shows how far the copy is, and has a Stop button. It asks in the
  same place before it overwrites, and stays to say what went wrong, as after a lost connection, and
  which files were copied. `cp` in the VM doesn't say how far it is, so there it only says that it
  copies. Moving and deleting show it too, as they can take as long.
- **It is a widget over the two panes, not a `QDialog`:** that one, window-modal as the preferences
  are, would hold up every tab.
- **A copy goes to a name of its own** next to the target and is renamed at the end, so a lost
  connection or Stop leaves no half a file under the real name.
- **Closing the tab while it copies asks first,** as a terminal's does while something runs.

## Keeping the host out of reach

The VM says what its files are called, what they are and how long, and may lie. On the way to this
computer:

- A name with a `/`, or that is `.`, `..` or empty, is refused, also deep in a folder: it would
  write outside the folder that the user chose.
- Nothing is overwritten without a question that names the file.
- Links are skipped, and the copy says which. So are sockets, pipes and devices.
- The executable bit is dropped.
- A file or a listing without an end is stopped, as `process.ask` stops a program that prints too
  much.

Names show as plain text, as does a file that F3 views, and a name that isn't UTF-8 still has to be
copied under its own bytes.

## How

Who does the work depends on where the two panes are:

| Panes | Copy and move | Rename, delete, new folder |
|---|---|---|
| this computer and a VM | SFTP, through the terminals' connection | each side its own |
| the VM twice | the VM's own `cp` and `mv` | the VM's own `mv`, `rm`, `mkdir` |

**Inside a VM,** the commands are fixed and the names come on stdin, each ended by a NUL:
`xargs -0 -r -n 2 cp -aT --`, the same with `mv -T`, and `xargs -0 -r rm -rf --`. So no name of the
VM's becomes part of a command, not even as base64, `process.ask` can do it as it is, and a
`node_modules` goes at once, where SFTP deletes a file at a time. Tried on 2026-12-18 on this
computer, through `ssh.in_sh` in bash and in fish: names with quotes, `$`, backquotes, a line end at
their end, a leading `-` or bytes that aren't UTF-8 all went right, `rm` left alone what a link
pointed to, and a failure came back with `mv`'s own words. `mv -T` and `cp -T` overwrite a file
without asking, so the question comes before.

**To and from this computer,** SFTP sends a name as bytes with their length, and no shell reads it.
The session is `ssh -s web sftp`, with the options of `ssh.in_vm` `via` the terminals' master; the
tab holds the master as a terminal does (`horda.master`), so it needs no handshake, no port and no
mount, and connects again after a lost connection or a suspend. A throwaway client of 60 lines of
Python, over a pipe to OpenSSH's `sftp-server` on this computer, 2026-12-18:

- As one more session on a shared connection to an sshd on this computer, it copied 300 MiB intact
  at about 350 MiB/s, with 64 requests of 32 KiB under way; without ssh, at about 410 MiB/s.
- It listed names as odd as those above as they are.

It only listed and read, and it waited for each answer. Horda's has to write too, and to stay off
the main loop's way: `process.ask` and `process.follow` can't write to a program that runs, so
`horda.process` needs a third way that does both.

**This computer's pane** could be Gio's asynchronous file functions, which have the Trash too. Not a
`sftp-server` here, though it would make both panes one thing: Fedora has it in `openssh-server`,
which Horda needs only for its tests.

**If typing lags:** the copy shares one connection with the VM's terminals, and one of its own would
help only in part, as all of a box's go through the box's (`D_shared_connections`). Fewer requests
under way, or a limit to the speed, come first.

Not checked yet:

- Whether the cloud images' sshd has the `sftp` subsystem on, as Fedora's and Ubuntu's packages are
  thought to.
- sshd is thought to start `sftp-server` through the login shell, so a `~/.bashrc` that prints
  something would break into the protocol. The tab should then say that, not show a garbled error.
- The session counts towards the VM's `MaxSessions`, as a terminal's does; beyond it ssh connects by
  itself (`D_shared_connections`), and says why on stderr.
- Whether a `cp` in the VM ends when its ssh is stopped. One that prints nothing may run on.

## Why not

- **Krusader in a tab:** on Wayland one program can't put another's window into its own.
- **A tab that only makes the VM reachable for Krusader or Nautilus.** Over sshfs, the VM's files
  would be a folder on this computer: a lost connection can hang whatever looks into it, a double
  click opens a VM's file in a program on the host, and git run in there obeys the repository's own
  `.git/config`, which can name a program to run. Over a forwarded port, the file manager would log
  in again by itself and ask about the host key of each port. The tab would be empty either way.
- **Krusader by itself, over `sftp://`:** it works for whoever writes each VM's address and the way
  through its box into `~/.ssh/config`. Horda asks the box for the address instead, and doesn't need
  that.
- **Midnight Commander in the VM, as lazygit's tab is:** the cheapest by far, and good for the home
  folder, but it has only the VM's side.
- **A pane for any VM,** so that files go from one VM to another: two VMs have no way to log in to
  each other, and Horda gives them none (`D_vm_keys`), so each copy would go through Horda, from one
  connection into the other, and the tab would belong to no VM. Two copies by way of this computer
  do the same, at the price of the room on its disk.

## Open

- `Q_no_colour`: a VM's menu has "No colour" (`colours.Colours`). Its title bar must not be the grey
  of this computer's: a bar with only an outline, or the window's own background?
- `Q_local`: where does the local pane start: in Downloads, or where it was last?
- `Q_conflicts`: when a folder is copied over another, one question for each file, or one for all?
- `Q_restart`: does the tab come back when Horda starts again? It has no session in the VM to be
  found by, like a code tab (`terminal-tabs.md`).
