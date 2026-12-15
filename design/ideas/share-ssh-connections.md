# Fewer ssh handshakes per terminal

A new terminal takes a second or two before its shell shows. It makes five connections, one after
the other (`terminal_tab._connect`): `locate` runs `virsh` on the box; making the tmux session runs
ssh to the box and, through it, to the VM; attaching to the session does both again. Each is a key
exchange and a login. Every connection stands alone (`-S none`), so that a `ControlPath` of the
user's, keyed by the address, can't share one between VMs of two boxes that have the same address.

## Sketch, cheapest first

- **A route kept for a while.** `locate` asks the box again for each tab. The box's report comes
  every two seconds and lists the running VMs; a route could stand until the VM stops or the report
  changes. With `keys-behind-clean-traffic.md`, the bridge's verdict would be kept too, and it has to
  go as soon as a VM starts or stops, which changes the bridge's ports.
- **Make and attach in one connection.** The `sh` that `ssh.login` runs could make the session if it
  is missing, then `exec tmux attach`. `D_terminal_tmux` makes it first, without a terminal, to tell
  a session that is gone from one never made; the same test could run before the `exec`, with its
  answer printed for Horda rather than into the terminal.
- **One connection to each box.** A master of Horda's own, with a socket named by the box, perhaps
  the one that already brings the report. `locate` and each `-W` to a VM become clients of it, with
  no handshake with the box. A `-W` through a master works as far as I know; not tried. The box's
  key is checked when the master connects, as it is for today's report connection that stays open;
  a key that changes while the master is up counts from its next connection. A master never gets
  the lax options of a VM on a clean network (`keys-behind-clean-traffic.md`).
- **One connection to each VM.** Terminals open as sessions on a master of the VM's, named by its
  UUID. This saves the last handshake, but all of a VM's terminals share one TCP connection, and they
  drop together when it does; tmux keeps the sessions, and each tab reconnects as now. In its
  favour: the clean-network check of `keys-behind-clean-traffic.md` is needed only when the master
  connects. Whatever goes through the master after that rides a connection already at the right
  VM, even if an unfiltered VM joins the bridge later. And a VM still booting turns away one login
  rather than one per tab: each refused login has its sshd shut out the box's address for a while,
  for every computer going through that box (`R_sshd_boot`).

## Open questions

- `Q_measure`: where do the two seconds go? `bin/testbed` over the real ssh, timed per step, before
  choosing.
- `Q_socket`: a master's socket lets any program of the user's open sessions in the box or VM
  without logging in. That is no more than the user's own key allows, unless the key wants a touch
  or a confirmation for each use, as a FIDO key or `ssh-add -c` do: the socket skips that.
  `D_own_forward` deletes the code-server connection's socket for a narrower reason. Keep the
  sockets for the masters' lifetime, or not have masters?
