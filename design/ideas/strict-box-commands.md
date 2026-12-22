# A box that lets Horda do only what it needs

Horda logs in to a box as the user, with a key that may do anything there. So whoever takes Horda
over has the box: every file of the user's, and, through libvirt, root. Horda needs five things of a
box. A key could be held to those five, by the box itself.

It came up with VMs on this computer for a Horda in a sandbox (`flatpak.md`): a box `localhost`,
reached over ssh, shows them without `virsh` or libvirt's socket in the sandbox, but an ordinary
login at localhost is a way straight out of it (owner, 2026-12-22). It is no matter of the Flatpak's
alone: a box elsewhere gains the same.

## What Horda does on a box

All of it is in `boxes.py`, and all of it goes through `ssh.on_box`, but for the last:

| What | Today | What varies |
|---|---|---|
| the report, every two seconds | `REPORT_COMMAND` | nothing |
| where a VM is, and whether its network is clean | `locate_command` | the VM's UUID |
| start a VM | `start_command` | the UUID |
| shut a VM down | `shutdown_command` | the UUID |
| a connection to a VM's sshd | `ssh -W <address>:<port>` | the address, and the port, 22 unless `~/.ssh/config` says another |

Terminals, code-server, Files and git all run in the VM, over ssh to the VM inside that connection.
So the box sees none of their commands, nor code-server's port or an app's: the only port that it
sees is the VM's sshd's.

## Is it possible? Yes

sshd can tie a key to one program: `command="…",restrict` before the key in the box's
`authorized_keys`. Whatever is asked for, that program runs, with the request in
`$SSH_ORIGINAL_COMMAND`, and it does it or refuses. `restrict` turns off forwarding, ptys and the
rest.

Tried on 2026-12-22, with OpenSSH 10.2p1 and a trial program of three commands:

- Its own commands work, also through a shared connection as Horda's (`D_shared_connections`): each
  session is held to the program, not only the first.
- `sh -c 'id'`, a start with `;id` or a second line after the UUID, a terminal, and SFTP are
  refused.
- So is ssh's own forwarding: `-W`, and `-L` to a unix socket, such as libvirt's, which an ordinary
  key does reach (that one on Ubuntu 26.04's own sshd).
- So `-W` has to become a command of the program's, `connect`, which passes the bytes on: a login to
  another sshd through it worked, as `ProxyCommand`.

## The shape

One script on the box, short enough to read before it is put there, and a line in `authorized_keys`.
It takes a word and its arguments, and each request has to match one regular expression as a whole:

| Request | |
|---|---|
| `report` | |
| `locate <uuid>` | |
| `start <uuid>` | |
| `shutdown <uuid>` | |
| `connect <uuid> <port>` | the port as `[1-9][0-9]{0,4}`, as it can vary |

- **The regular expressions check the arguments, not today's shell text.** Matching the text that
  `boxes.py` sends would need no change to Horda, but every change to a command there would need the
  same one in the script on each box, and the script would run a text that it was sent. With words,
  what runs is the script's own, and only a UUID and a number come from outside.
- **`connect` takes the UUID and not an address,** and finds the address itself. Given an address,
  it would be a way to anything that the box can reach, its own sshd among them.
- Why not `-W` with `permitopen`: it takes literal addresses alone, no pattern, so each new VM or
  address would need another line, and it can't tell a VM's address from what took its place.

## What it holds, and what not

A Horda that was taken over could still see the box's VMs, start and shut them down, and log in to
each one, as that is what Horda is for. It couldn't read a file of the box, run a program there,
make a VM or change one, and so not hand a VM the host's disk.

**It holds only if Horda has no other key that the box takes.** An agent offers all its keys, so
with the user's everyday key in it, and that key in the box's `authorized_keys`, the strict one
changes nothing. So:

- Horda has a key of its own, held to the script on each box and an ordinary one in each VM.
- Horda sees an agent with that key alone, not the user's. In a Flatpak that is a matter of which
  socket it is given. From a checkout nothing keeps Horda from the user's agent and files, so there
  this gives little.
- Whether an agent's `ssh-add -h`, which ties a key to the hosts it may log in to, does as well: to
  look into.

At `localhost` it also takes an sshd on the user's own computer, which many desktops don't run. It
should listen on `127.0.0.1` alone, and the key's line can say `from="127.0.0.1"`.

## Open questions

- `Q_optional`: is the script asked of every box, or only offered? Leaning to offered: a box works
  today with nothing put there. Then Horda speaks two ways, and has to know which one a box takes;
  or it sends the script's own text to a box without it, so that there is one text for both.
- `Q_connect_with`: what passes the bytes on: `nc`, `socat`, or a few lines of Python, as in the
  trial? Which of them do the boxes have?
- `Q_which_address`: `locate` gives a clean network's address or else the lease's (`D_vm_keys`), and
  the preferences may refuse the lease's. `connect` has to go to the same one that was checked: does
  it take which of the two is meant?
- `Q_versions`: a Horda newer than the script asks for something it doesn't know. The refusal has to
  say in the window that the box's script is old.
- `Q_own_user`: a user of its own on the box, rather than the user's login? A mistake in the script
  would then not reach the user's files. But who may use the system's libvirt is as good as root,
  unless libvirt's own access control, through polkit, holds that user to start and shut down.
- `Q_install`: who puts the script there? Horda itself can't, once it is held to it, and shouldn't
  be able to change it. A command for the user to paste, as for the AppArmor profile in the README?

Why not a helper of Horda's on the host, on a socket of its own, for `localhost`: it would be a
second kind of connection to check, with a protocol of its own, for one box alone. Why not Flatpak's
`org.freedesktop.Flatpak`, which starts programs on the host: any program, so no sandbox is left.
