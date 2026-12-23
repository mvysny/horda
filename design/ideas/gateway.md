# The Gateway: a script on each box

Horda becomes two programs, always called by these names here:

- **the Client** is the app with the window, on the user's computer;
- **the Gateway** is a small script on each box, all that the Client reaches there. It does five
  things and nothing else, and it, not the Client, logs in to the VMs.

```
today:   Horda ──login──> box
         Horda ──login to each VM, through the box──> VM

then:    Client ──ssh as horda, the Client's key──> sshd on the box
                                                     └─ Gateway: checks the request, does it, exits
                                                          ├─ virsh: report, start, shutdown
                                                          └─ ssh to the VM, the box's key: run, port
```

The Gateway is built, reviewed and in a repository of its own, mvysny/horda-gateway, which is the
submodule `gateway/` here. It owns the protocol (`gateway/design/protocol.md`), what a box needs and
its setup and settings (`gateway/README.md`), and why the Gateway is as it is
(`gateway/design/decisions.md`). This file has the Client's side and the plan (owner, 2026-12-23).

## Why

- **Our own bugs are the threat,** more than a Client taken over by a page or a terminal (owner).
  Horda logs in to a box as the user, who may do anything there, and it sends `rm -rf` to VMs
  (`horda/copying.py`). Sent to the box by mistake, the Gateway refuses it.
- **Keys become simple.** The Client has one key, and each VM accepts one, its box's. A new computer
  is one line on each box and nothing in the VMs. Fewer keys in fewer places are fewer that slip to
  where they shouldn't be.
- **It splits the problem.** The Gateway changes rarely and with care; the Client can take on more
  for the user's comfort.

## Decided (owner, 2026-12-23)

- **Every box needs the Gateway.** One way to reach a box, so none that is seldom used and rots.
- **Over ssh, not HTTPS:** see "Why not".
- **A user `horda` on the box,** not the user's own login.
- **This computer is a box like any other,** over ssh to `localhost`. A unix socket is for v2.
- **One user.** All VMs of a box are the user's own, and a key that the box accepts opens every one.
- **The box may read the traffic to its VMs:** it has their disks and memory anyway.
- **Any port of a VM's own localhost may be asked for,** with no list of allowed ones.
- **Safe first, quick later,** where the two pull apart.
- **JSON between the programs, TOML for what a person writes.**
- **The box's admin decides about VMs whose network isn't clean,** in the Gateway's config, not the
  Client.
- **The Client asks the user to accept a box's key,** and keeps it itself: see "Adding a box".
- **The Client makes its own key,** at its first start, in its state folder, from the checkout and in
  the Flatpak alike. So it needs neither the user's agent nor `~/.ssh`, and the Flatpak shares
  neither. The key has no passphrase, so whoever reads that folder has the VMs: it is the user's
  alone, mode 600, and a line taken out of each box's list ends it.
- **The Flatpak keeps `~/Downloads`,** for Files.
- **A box is a host and a port, no jump host.** Tailscale is the way to one that is far away.
- **A repository of its own:** see "Where it lives".
- **The Client runs in two ways, both supported:** from its checkout in a development VM, where an
  agent drives it to see a change work, and as a Flatpak for use (`flatpak.md`).

## On the box

- **The Client always logs in as `horda`,** given in one place (`gateway.Keys.ask`), and a box is not
  added as `user@tower`.
- **A Client's key goes into the box's list for the Gateway only,** never into the user's own
  `authorized_keys`, where it would open the user's account. So the setup writes the list, not the
  user by hand.
- **The Client never hands out the Gateway or its setup.** It says "tower's Gateway is version 1, this
  needs 2", and the user takes the new one from where it can be read. A Client that was taken over
  could show another script to paste; a hash that the Client checks proves nothing for the same
  reason.

## Adding a box

The user gives a host, and a port if it isn't 22. The Client shows the fingerprint of the key that
it got, beside the words "the setup on the box printed this", and the user says yes or no, or pastes
the printed one, and the Client compares. It keeps the key in its own state, so neither
`~/.ssh/known_hosts` nor `~/.ssh/config` is read. A key that changes later is refused, and the
window says so, with no button that accepts it at once: the user removes the box and adds it again.

## What protects what

| Protected | From | By |
|---|---|---|
| the box | the Client's bugs, or a Client taken over | the Gateway |
| the user's computer | the same, and what VMs send | the Flatpak |
| VMs from each other | one posing as another | the Gateway's check of the network |
| what is in the VMs | the Client's bugs | the Client's own care alone |

So "whatever comes from a VM is untrusted" stays an invariant of the Client's, and so does care with
what it deletes in one. The Client's key opens every VM of its boxes.

**A Client in a development VM has a key of its own, and no real box accepts it:** an agent drives
it, and on a real box it would open every VM. It gets `bin/vms`' `gateway` (`design/testing.md`).

## Where it lives

- **In a repository of its own,** so that an agent at work on the Client can't change it in passing,
  and the user reads each of its diffs.
- **Pinned by a git submodule,** `gateway/`: a commit's hash, which git checks, and an update is a line
  in a diff that leads to the Gateway's own. The Client itself needs nothing of it, only its tests. The
  price is `git submodule update --init` in each new checkout and worktree, and `--force` to remove
  such a worktree. Why not a copy of the files here: it is a second home, which may be edited. Why not
  a script that fetches a commit into a cache: it does what a submodule does, in code of ours. The
  owner hasn't confirmed this choice.
- **The Client knows which versions of the protocol it speaks,** and its tests run against the real
  Gateway.
- An older Gateway should go on working with something missing in the window, not fail. Between
  2026-12-14 and 2026-12-18 `REPORT_COMMAND` changed twice, both times for a CPU meter.

## Quick enough (2026-12-23)

The trial, without a real network in between, which would add its round trips. The Client listens
itself for a page, with one `port` for each connection:

| | Before | Gateway |
|---|---|---|
| code-server's page until its files show, a new browser, three times | 3.7-5.0 s | 3.8-4.0 s |
| the same, loaded again | 2.9-3.8 s | 2.9-3.5 s |
| one more connection to a port | 4 ms | 50-60 ms |
| `run … true`, connections up | 50 ms | 95 ms |
| 100 MB out of the VM | 163 MB/s | 126 MB/s |
| a key's echo in a terminal | 21 ms | 21 ms |

Not tried: a real network between the Client and the box, days of use, and a box with many VMs, where
each filtered port adds to the check.

## The plan (owner, 2026-12-23)

The Client's port is the test of whether the protocol has all it needs, so it comes before any review
or split.

1. **The Client moves onto the Gateway,** all of it, tried on `bin/vms`' `gateway`. On the branch
   `gateway-client`: the Client then needs the Gateway on every box, and the owner's own gets it last,
   so on master their everyday Horda would stop. In steps, each of which works on the testbed:
   1. the Client's own key, and adding a box with its fingerprint: done;
   2. the boxes and their VMs, start and shutdown: done;
   3. what runs in a VM: the search, terminals, Files, worktrees: done;
   4. ports: code-server and the apps' pages: done. A program of the Client's listens for them
      (`horda/listen.py`), and a page stays over a connection that drops for up to 30 seconds;
   5. the old ways go: `virsh` here, the agent and `~/.ssh`, the preferences' switch for a network
      that isn't clean: done. A VM of this computer keeps its colour, its port and its place in Recent
      once `localhost` is added;
   6. the README's setup, and what the Flatpak shares.

   Horda's own tests, which have stand-ins for boxes, move to the real Gateway script along the way.
   The Gateway is then **feature complete.**
2. **An agent reviews the Gateway here** and tries to break it on the testbed: done. What it found is
   the second commit of the new repository.
3. **The Gateway gets its own repository,** on GitHub: done, private until the owner opens it. CI here
   can't fetch the submodule before that, so it comes before this branch is pushed. **The owner reads
   the Gateway there in full:** open.
   A testbed of the Gateway's own, with a dummy Client that is easier to drive than Horda, is the
   owner's idea for that repository (2026-12-23). Its `bin/client` is that Client; the box is still
   `bin/vms`' `gateway` here.
4. **The owner puts it on their own box,** and the branch is merged. The Gateway is **stable** only
   once it has run there for a while: a real network, many VMs and long use may still ask for a
   change.

## For v2

- A unix socket for this computer's own VMs: systemd starts the same script for each connection,
  with the user's home hidden from it. No sshd is needed then.
- Which VMs a key may open, and more than one user.
- The Gateway remembers each VM's key, by UUID. Where the network is clean, a new key replaces the
  old one; where it isn't, a changed one is refused. Nobody is asked, and `horda` has a `~/.ssh` of
  its own to keep them in, which `D_vm_keys` had against it.

## Why not

- **A daemon over HTTPS:** it would do the same five things, but the login, the certificates, the
  terminals and many streams at once would be ours to write, on the network and with a right as good
  as root's. sshd has them all. It would be worth it for a Client in a plain browser or on a phone.
- **A Gateway that only connects,** with the Client's own login to each VM inside: it holds the
  Client to a few commands just as well, but leaves a key of every computer in every VM.
- **Cockpit:** a login there is a whole session, with a terminal and files, so it holds nothing
  back.
- **Flatpak's `org.freedesktop.Flatpak`,** which starts programs on the host: any program, so no
  sandbox is left.
