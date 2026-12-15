# Fewer ssh handshakes per terminal

A new terminal takes a second or two before its shell shows. It makes five connections, one after
the other (`terminal_tab._connect`): `locate` runs `virsh` on the box; making the tmux session runs
ssh to the box and, through it, to the VM; attaching to the session does both again. Each is a key
exchange and a login. A reconnect doesn't make the session: three. Every connection stands alone
(`-S none`), so that a `ControlPath` of the user's, keyed by the address, can't share one between
VMs of two boxes that have the same address.

## Measured (2026-12-15)

The box was this computer as `localhost`, over its real sshd: all of ssh's work is in, but no
network, where each handshake waits for some round trips more. The VMs were `bin/vms`'s. The
command lines were Horda's own, from `horda.ssh` and `horda.shell`, with `-S none` swapped for a
master's socket where one was tried; the attach detached once attached. Medians of 7, Fedora /
Ubuntu:

| | new tab | reconnect |
|---|---|---|
| box over ssh, today | 1155 / 1075 ms | 798 / 693 ms |
| box on this computer, today | 686 / 558 ms | 314 / 318 ms |
| box over ssh, with a master of the box | 787 / 613 ms | 330 / 375 ms |
| a master of the VM already up | 208 / 99 ms | 71 / 43 ms |

Where a new tab's 1.1 s goes:

- Handshakes, about 0.6 s: a key exchange and login takes 80–100 ms to the box and about 105 ms to
  a VM, CPU alone here.
- The box's login shell, about 100 ms in each `locate`: sshd runs every command through it, and
  fish took 167 ms to start here. A `-W` has no session and skips it; a master of the box doesn't.
- `locate`'s `virsh` calls, 62 ms with two VMs and no filtered port; one call more for each
  filtered port.
- A session in the VM: 48 ms in Fedora, 10 ms in Ubuntu; bash itself starts in 2 ms.

A master connects in 60–130 ms. What ssh's masters do when they can't serve a client is
`R_ssh_master`.

## Sketch

- **A route kept for a while: not needed.** With a master of the VM up, a new tab needs no route at
  all. Without one, it would save one box handshake and 62 ms of `virsh`, at the price of `D_vm_keys`'
  "a check at each connection holds": the report sees neither a NIC hot-plugged with `virsh
  attach-device --live` nor a filter changed, and either can make a network unclean.
- **Make and attach in one connection: dropped.** The exit statuses would pass, as make's 5 and 7
  and attach's 3, 4 and 6 differ. But ssh's 255 means both "never connected" and "lost later", so
  after a failed first try Horda can't know whether the session was made: making it again would,
  after a restart of the VM, make a new one where `D_terminal_tmux` says it is gone; attaching
  would call a session that was never made gone, as at every try at a booting VM. And under `-t`
  nothing reaches Horda but through the terminal, whose text is the VM's. A master of the VM saves
  the same handshakes without either.
- **One connection to each box: done, `D_shared_connections`.** The report's connection becomes a master, with a socket named by
  a hash of the box's host, as a socket's path holds at most 107 bytes; `locate` and each `-W`
  become its clients. A box over ssh then costs about what a box on this computer does: a new tab
  0.37–0.46 s less, a reconnect 0.32–0.47 s less, and every other connection to a VM, code-server's,
  an app's, a listing's, one box handshake less. The box's key is checked when the master
  connects, as for today's report connection; a client that connects by itself checks it with its
  own options. A master never gets the lax options of a VM.
  - Clients pass `-o ControlMaster=no` and the master `-o ControlPersist=no`: else
    `ControlMaster auto` and `ControlPersist` in `~/.ssh/config` make a client a master, and keep a
    master after the report.
  - The master deletes a socket left behind first, as `tunnel.dig` does, or it runs without one.
  - After a suspend the master is dead until `ServerAliveInterval` notices, 15 s, and a client
    waits that long before it connects by itself. `box_group` doesn't watch for waking; it has to
    restart the master before the terminals connect again, or they connect alone meanwhile.
- **One connection to each VM.** Terminals open as sessions on a master of the VM's, named by its
  UUID. A new tab then takes 0.1–0.2 s, a reconnect under 0.1 s. All of a VM's terminals share one
  TCP connection, and they drop together when it does; tmux keeps the sessions, and each tab
  reconnects as now. In its favour:
  - The clean-network check of `D_vm_keys` is needed only when the master connects. Whatever goes
    through the master after that rides a connection already at the right VM, even if an
    unfiltered VM joins the bridge later.
  - A VM still booting turns away one login rather than one per tab: each refused login has its
    sshd shut out the box's address for a while, for every computer going through that box
    (`R_sshd_boot`).
  - After a wake, one handshake per VM rather than three per tab; a VM's sshd drops some of those
    beyond 10 at once (`MaxStartups`).
  - sshd's `MaxSessions`, 10 in both cloud images, is no limit: the 11th session connects by
    itself. That connection dials the address the master was given, with no new `locate`.
  - ssh's escapes stay off: the client's `EscapeChar=none` holds whatever the master's.
  - Code-server's tunnel and each app's could ride it too, with `-O forward`, sparing
    `D_app_ports`' ssh for each app; but `D_own_forward` deletes that socket so that nothing else
    uses the connection. They stay apart at first.

## Open questions

- `Q_owner`: who holds a VM's master, and for how long? Its first terminal, until the last one
  closes; the VM's row, while the VM runs; or something under both that the terminals ask for
  theirs. After a wake the terminals wait for it rather than each going alone.
- `Q_noise`: a client that connects by itself prints why, `Session open refused by peer`, or
  `Connection refused` for a socket left behind; a terminal's ssh prints it into the terminal.
  `LogLevel=QUIET` on the clients would hide ssh's other errors there too.
- `Q_switch`: turning on the switch that refuses an unclean VM has to end the masters made without
  its check, as today it refuses the next connection (`guard.py`).
- `Q_socket`: a master's socket lets any program of the user's open sessions in the box or VM
  without logging in. That is no more than the user's own key allows, unless the key wants a touch
  or a confirmation for each use, as a FIDO key or `ssh-add -c` do: the socket skips that.
  `D_own_forward` deletes the code-server connection's socket for a narrower reason. Keep the
  sockets for the masters' lifetime, or not have masters? Leaning: keep them, in a folder of the
  runtime dir that only the user can open; with such a key, today's five handshakes a tab would
  probably each ask.
