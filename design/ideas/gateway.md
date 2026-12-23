# A gateway on each box

A small program on each box, the gateway, is all that Horda reaches there. It does five things and
nothing else, and it, not Horda, logs in to the VMs:

```
today:    Horda ──login──> box
          Horda ──login to each VM, through the box──> VM

gateway:  Horda ──one login──> box ──the box's own key──> its VMs
```

Tried on 2026-12-23, see "The trial"; nothing of it is built. It began as a box that holds Horda to
a few commands, and became the gateway in talking it over (owner, 2026-12-23).

## Why

- **Our own bugs are the threat,** more than a Horda taken over by a page or a terminal (owner).
  Horda logs in to a box as the user, who may do anything there, and it sends `rm -rf` to VMs
  (`horda/copying.py`). Sent to the box by mistake, the gateway refuses it.
- **Keys become simple.** Horda has one key, and each VM accepts one, its box's. A new computer is
  one line on each box and nothing in the VMs. Fewer keys in fewer places are fewer that slip to
  where they shouldn't be.
- **It splits the problem.** The gateway changes rarely and with care; Horda, the client, can take
  on more for the user's comfort.

## Decided (owner, 2026-12-23)

- **Every box needs the gateway.** One way to reach a box, so none that is seldom used and rots.
- **Over ssh, not HTTPS:** see "Why not".
- **A user `horda` on the box,** not the user's own login.
- **This computer is a box like any other,** over ssh to `localhost`. A unix socket is for v2.
- **One user.** All VMs of a box are the user's own, and a key that the box accepts opens every one.
- **The box may read the traffic to its VMs:** it has their disks and memory anyway.
- **Any port of a VM's own `127.0.0.1` may be asked for,** with no list of allowed ones.
- **Safe first, quick later,** where the two pull apart.
- **A repository of its own, later.** It starts in this one, in `gateway/`: see "Where it lives".
- **Horda runs in two ways, both supported:** from its checkout in a development VM, where an agent
  drives it to see a change work, and as a Flatpak for use (`flatpak.md`).

## What it does

| Request | |
|---|---|
| `report` | its version, then the box's report every two seconds, as `REPORT_COMMAND` today |
| `start <uuid>` | starts the VM |
| `shutdown <uuid>` | asks the VM to shut down |
| `run <uuid> <command>` | runs the command in the VM, with a terminal if ssh was asked for one |
| `port <uuid> <port>` | passes bytes to and from a port of the VM's own `127.0.0.1` |

- One Python file, on the standard library alone, run with `python3 -I`.
- Each request has to match one regular expression as a whole, with `re.fullmatch`. `grep -x` checks
  line by line, so a second line would slip through.
- It starts programs from lists of arguments, with no shell on the box. The command of `run` is one
  argument to the ssh that logs in to the VM. The gateway doesn't look into it: the VM is where
  Horda may do anything.
- It names `qemu:///system` itself, so the README's `uri_default` step goes away. A user's own
  session, such as GNOME Boxes', isn't seen.
- No request has an address in it. The gateway finds the VM by its UUID.

## On the box

sshd starts it for each request; in between, at most its connections to the VMs stay.

```
Match User horda
  ForceCommand /usr/local/bin/horda-gateway
  AuthorizedKeysFile /etc/ssh/horda_authorized_keys
  PasswordAuthentication no
  DisableForwarding yes
```

- **It ties down the account, not a key,** so whichever key gets in, the gateway is what runs. With
  `command=` before one key of the user's own `authorized_keys`, one wrong option of ssh's would
  offer another key and get a shell, and nobody would notice.
- **Horda always logs in as `horda`,** given in one place (`ssh._to_box`), and a box is no longer
  added as `user@tower`.
- **The program, sshd's file and the list of keys are root's,** so the gateway can't change them.
- **Horda's key goes into that list only, never into the user's own `authorized_keys`,** where it
  would open the user's account. So the setup writes the list, not the user by hand.
- `horda` has to be in the group `libvirt`, which is as good as root. So the program is the wall;
  the user of its own keeps smaller mistakes from the user's files and from `sudo`.

**The setup** is a short script in the checkout, run once with `sudo`, with Horda's public key as
its argument. It makes the user, the box's key for its VMs and sshd's file, and prints the public
key that the VMs have to accept.

**Horda never hands out the gateway or its setup.** It says "tower's gateway is version 1, this
needs 2", and the user takes the new one from where it can be read. A Horda that was taken over
could show another program to paste; a hash that Horda checks proves nothing for the same reason.

## Into a VM

- **The login name** is set once per box, at the setup. A VM that needs another, such as `fedora` in
  a cloud image, has it in `horda`'s own `~/.ssh/config` on the box. Horda sends no name.
- **Which VM answers** (`D_vm_keys`): `boxes.parse_network` moves to the gateway, which checks the
  network and connects to the filter's IP right after. The switch that refuses a VM whose network
  isn't clean moves too, from Horda's preferences to a file on the box: a rule that the box keeps,
  not one that Horda has to ask for.
- **A VM's key isn't checked,** as today: where the network is clean, only the VM can answer at its
  address. Nobody is asked to accept one.

## What protects what

| Protected | From | By |
|---|---|---|
| the box | Horda's bugs, or a Horda taken over | the gateway |
| the user's computer | the same, and what VMs send | the Flatpak |
| VMs from each other | one posing as another | the gateway's check of the network |
| what is in the VMs | Horda's bugs | Horda's own care alone |

So "whatever comes from a VM is untrusted" stays an invariant of Horda's, and so does care with what
it deletes in one. Horda's key opens every VM of its boxes.

**A Horda in a development VM has a key of its own, and no real box accepts it:** an agent drives
it, and on a real box it would open every VM. It gets a test gateway, on a box that has only test
VMs or a stand-in for `virsh`.

## Where it lives

- **In `gateway/`, for now,** with tests of its own, and it imports nothing of `horda/`. The
  requests will change often until it works, and one commit then changes both sides.
- **In a repository of its own from the first version that is installed for real.** An agent at work
  on Horda then can't change it in passing, and the user reads each of its diffs.
- **That repository owns the protocol,** with the version that `report` says. Horda knows which ones
  it speaks, and its tests run against a real gateway.
- An older gateway should go on working with something missing in the window, not fail. Between
  2026-12-14 and 2026-12-18 `REPORT_COMMAND` changed twice, both times for a CPU meter.

## The trial (2026-12-23)

`gateway/horda-gateway` and `gateway/90-horda.conf`, beside this file, first on the Ubuntu 26.04 VM of
`bin/vms` as the box (OpenSSH 10.2p1), with a stand-in for `virsh`, and the Fedora 45 VM behind it,
with a real code-server 4.151.0. It works, and the page is as quick as today.

**The account holds.** Refused: a shell, with a terminal or without, any other command, a request
with more after it or a second line, SFTP and scp, `-W`, `-L` to a unix socket that every user may
open, `-R` and `-D`. A shared connection doesn't let another command in either. The `xargs -0 -r rm
-rf --` that Horda sends to VMs is refused as well. The user's own login on the box is as before.

**All five requests work,** `start` and `shutdown` as far as the stand-in goes. `run` passes on the
status, 20 MB of binary stdin unchanged, a command of two lines, and a terminal with its size, its
changes of size and Ctrl+C.

**Quick enough,** without a real network in between, which would add its round trips:

| | Today | Gateway |
|---|---|---|
| code-server's page until its files show, a new browser, three times | 3.7-5.0 s | 3.8-4.0 s |
| the same, loaded again | 2.9-3.8 s | 2.9-3.5 s |
| one more connection to a port | 4 ms | 50-60 ms |
| `run … true`, connections up | 50 ms | 95 ms |
| 100 MB out of the VM | 163 MB/s | 126 MB/s |
| a key's echo in a terminal | 21 ms | 21 ms |

The page had at most 6 connections open at once.

**What it showed about the design:**

- **ssh's own master is enough,** so no service of ours for now. It outlives the request and the
  login that made it, and ends when idle for as long as `ControlPersist` says.
- **The first request has to make it under a lock, the others wait.** With `ControlMaster=auto`, 20
  first requests at once got in each other's way, and some failed. With the lock all 20 worked.
- **ssh needs the VM's address each time,** also with a master: beyond the VM's `MaxSessions` it
  connects by itself. So the network is checked at each request, not only at the first.
- **Files needs no sixth request:** `sftp -D` works over a `run` that starts whichever of Fedora's
  and Ubuntu's `sftp-server` is there.
- **Horda listens itself for a page,** with one `port` for each connection. ssh's own forwarding to
  a socket that the gateway makes would also reach libvirt's socket, which `horda` may use.
- When the VM's network went away, a request took 19 s to fail, and the next one after worked.

### On Fedora, with a real libvirt

The same day, on `bin/vms`' `gateway` (`design/testing.md`): Fedora 45 with SELinux enforcing, and
two VMs inside it. `gateway/setup` puts the program there, which now has the check of the network,
`boxes.parse_network` as it is.

- **SELinux has nothing against it:** no denial in the audit log, and no rule or label of ours.
- **The main refusals are the same,** and `start` and `shutdown` work on real VMs.
- **The check holds against a real attack.** With its filter on, `android` couldn't take `flow`'s
  address. With the filter taken away it did: four of five logins from the box to that address
  landed on `android`. The gateway refused `flow` all the while and named `android`, and worked
  again once the filter was back.
- **The number of `virsh` is what costs.** With one for each question a request took 0.6-0.7 s, with
  two in all 0.25-0.5 s, each start of `virsh` being some 50 ms there. The VMs run two levels deep, so
  these don't compare with the table above.
- **The state comes first:** a VM that is off has no port on the bridge, so the check alone said that
  another VM could pose as it.
- A VM that still boots is `No route to host` or a timeout of ssh's 5 s, then the gateway's line.

Not tried: a real network between Horda and the box, days of use, a box with many VMs, where each
filtered port adds to the check, and the switch that lets a VM through whose network isn't clean.

## Open questions

- `Q_sessions`: the box's limit is raised in the `Match` block, but the VM's own `MaxSessions`, 10,
  now counts every `run` of every tab, as they share one connection. Beyond it ssh connects by
  itself and prints `Session open refused by peer`, which must not reach a terminal. A `port`
  doesn't count.
- `Q_errors`: how does Horda tell the gateway's own refusal, such as a VM that is off, from a
  command that failed in the VM? In the trial both are a line on stderr and a status, 1 for a
  refusal.
- `Q_key`: does Horda make its key itself, in its state folder, for the checkout and the Flatpak
  alike? Leaning to yes: then it needs neither the user's agent nor `~/.ssh`, and there is one way.
- `Q_box_key`: ssh has to know the box's key, and Horda never accepts one by itself. The setup could
  print it, for the user to paste into Horda as they add the box. That would spare `known_hosts`.
- `Q_ssh_config`: without `~/.ssh/config`, how does a box behind a jump host get added?

## Next

1. `gateway/`, with its setup and its tests.
2. Horda over it: the commands leave `boxes.py`, and `localhost` takes the place of `virsh` here.
3. The README's setup, and the Flatpak without the agent and `~/.ssh`.
4. Its own repository.

## For v2

- A unix socket for this computer's own VMs: systemd starts the same program for each connection,
  with the user's home hidden from it. No sshd is needed then.
- Which VMs a key may open, and more than one user.
- The gateway remembers each VM's key, by UUID. Where the network is clean, a new key replaces the
  old one; where it isn't, a changed one is refused. Nobody is asked, and `horda` has a `~/.ssh` of
  its own to keep them in, which `D_vm_keys` had against it.

## Why not

- **A daemon over HTTPS:** it would do the same five things, but the login, the certificates, the
  terminals and many streams at once would be ours to write, on the network and with a right as good
  as root's. sshd has them all. It would be worth it for a Horda in a plain browser or on a phone.
- **A gateway that only connects,** with Horda's own login to each VM inside: it holds Horda to a
  few commands just as well, but leaves a key of every computer in every VM.
- **Cockpit:** a login there is a whole session, with a terminal and files, so it holds nothing
  back.
- **Flatpak's `org.freedesktop.Flatpak`,** which starts programs on the host: any program, so no
  sandbox is left.
