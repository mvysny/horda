# A Files tab that copies between this computer and a VM

A tab with two panes, this computer's files on the left and a VM's on the right, to copy files both
ways. It speaks SFTP over the connection that the VM's terminals share. Brainstormed on 2026-12-18.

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

Links that open in the browser, an app's port and a bell's notification are of that kind already. It
also draws the line for this tab: what one side can do alone, such as viewing or editing a file,
stays out.

## Proposed, for the first version

- **Opens** with Alt+T and then F, in the folder where Alt+T and then T would open a terminal
  (`D_terminal_folder`). From a VM's row in Projects too, in the home folder there, where lazygit is
  greyed out.
- **Keys** as in Krusader and Midnight Commander: Tab changes the pane, F5 copies, F6 moves or
  renames, F7 makes a folder, F8 deletes, after a question. Each with a button, as the mouse has to
  do too.
- **Files dropped** from Nautilus onto the VM's pane are copied there. Not the other way: the file
  would have to be on this computer by the time it is dropped; the left pane is for that.
- **Left out:** viewing, editing, thumbnails, and opening a file. Opening is how something from a VM
  would reach a program on the host.
- **A copy shows how far it is, and can be stopped.** It goes to a name of its own next to the
  target and is renamed at the end, so a lost connection leaves no half a file under the real name.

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

Names show as plain text, and a name that isn't UTF-8 still has to be copied under its own bytes.
Deleting a folder in the VM never follows a link in it.

## How

SFTP sends a name as bytes with their length, and no shell reads it, so the invariant about the VM's
words in commands holds without base64. The session is `ssh -s web sftp`, with the options of
`ssh.in_vm` `via` the terminals' master; the tab holds the master as a terminal does
(`horda.master`), so it needs no handshake, no port and no mount, and connects again after a lost
connection or a suspend.

Tried on 2026-12-18, with a throwaway client of 60 lines of Python, over a pipe to OpenSSH's
`sftp-server` on this computer:

- As one more session on a shared connection to an sshd on this computer, it copied 300 MiB intact
  at about 350 MiB/s, with 64 requests of 32 KiB under way; without ssh, at about 410 MiB/s.
- It listed names with quotes, `$`, backquotes, a line end, a leading `-` and bytes that aren't
  UTF-8 as they are.

It only listed and read, and it waited for each answer. Horda's has to write too, and to stay off
the main loop's way: `process.ask` and `process.follow` can't write to a program that runs, so
`horda.process` needs a third way that does both.

Not checked yet:

- Whether the cloud images' sshd has the `sftp` subsystem on, as Fedora's and Ubuntu's packages are
  thought to.
- sshd is thought to start `sftp-server` through the login shell, so a `~/.bashrc` that prints
  something would break into the protocol. The tab should then say that, not show a garbled error.
- The session counts towards the VM's `MaxSessions`, as a terminal's does; beyond it ssh connects by
  itself (`D_shared_connections`), and says why on stderr.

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

## Open

- `Q_lag`: does typing in a terminal lag while a big file is copied? They share one connection, and
  one of their own for the copies would help only in part, as all of a box's go through the box's
  (`D_shared_connections`). To be measured over a real network, before anything else is built. Fewer
  requests under way, or a limit to the speed, may be enough.
- `Q_delete`: SFTP deletes a file at a time, so a `node_modules` takes long. Is F8 in the first
  version, with a terminal for the big ones?
- `Q_left`: where does the left pane start: in Downloads, or where it was last?
- `Q_conflicts`: when a folder is copied over another, one question for each file, or one for all?
- `Q_restart`: does the tab come back when Horda starts again? It has no session in the VM to be
  found by, like a code tab (`terminal-tabs.md`).
- `Q_between_vms`: copying from one VM to another takes two copies through this computer. Enough?
