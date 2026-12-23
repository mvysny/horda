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

Tried on 2026-12-23, see "The trial". The Gateway is built, in `gateway/`, and the Client moves onto
it, see "The plan". It began as a box that holds Horda to
a few commands, and became the Gateway in talking it over (owner, 2026-12-23).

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
- **JSON between the programs, TOML for what a person writes.** See "The protocol", "The config".
- **The box's admin decides about VMs whose network isn't clean,** in the Gateway's config, not the
  Client.
- **The Client asks the user to accept a box's key,** and keeps it itself: see "Adding a box".
- **The Client makes its own key,** at its first start, in its state folder, from the checkout and in
  the Flatpak alike. So it needs neither the user's agent nor `~/.ssh`, and the Flatpak shares
  neither. The key has no passphrase, so whoever reads that folder has the VMs: it is the user's
  alone, mode 600, and a line taken out of each box's list ends it.
- **The Gateway logs a little for now:** each start, shutdown and refusal, to the system's journal,
  and never the text of a `run`, which may hold a secret. It grows as the need shows.
- **The Gateway shares its connections to a VM,** 8 sessions on each: see "Many at once".
- **The Flatpak keeps `~/Downloads`,** for Files.
- **A box is a host and a port, no jump host.** Tailscale is the way to one that is far away.
- **A repository of its own, later.** It starts in this one, in `gateway/`: see "Where it lives".
- **The Client runs in two ways, both supported:** from its checkout in a development VM, where an
  agent drives it to see a change work, and as a Flatpak for use (`flatpak.md`).

## The protocol

The request is ssh's command. What the Gateway itself says is JSON, one object to a line, on stdout:

| Request | On stdout |
|---|---|
| `report` | an object every two seconds, until the Client hangs up |
| `start <uuid>` | one object; a VM that runs already is no error |
| `shutdown <uuid>` | one object, once the VM is asked, not once it is off; one that is off is no error |
| `run <uuid> <command>` | one object, then what the command prints |
| `port <uuid> <port>` | one object, then the bytes of that port of the VM's own localhost |

```
{"ok": true}
{"error": "NETWORK_NOT_CLEAN", "message": "phone has no clean-traffic filter"}
{"version": 1, "vms": [{"uuid": "…", "name": "web", "state": "running", "cpu_time": 81230000000}],
 "cores": 8, "cpu_busy": 5120, "cpu_total": 90210, "memory_used": …, "memory_total": …, "uptime": …}
```

(The last is one line too.)

- **The exit status is 0 for OK, and anything else for an error,** which has a code, a constant that
  the Client may act on, and a message, for the user to read. A code that the Client doesn't know is
  an error like any other, with its message.
- **The codes:** `BAD_REQUEST`, `NO_SUCH_VM`, `VM_NOT_RUNNING`, `NETWORK_NOT_CLEAN`,
  `VM_UNREACHABLE`, which may still be booting, so the Client tries again, `VM_REFUSED_LOGIN`,
  `TOO_MANY`, `LIBVIRT_ERROR`, `CONFIG_ERROR` and `INTERNAL_ERROR`.
- **The first line of `run` and `port` is always the Gateway's,** so a VM can't pass its own output
  off as an error of the Gateway's. A status or stderr alone couldn't tell: the command may exit
  with any status and print anything. The line comes once the connection to the VM is up, and after
  it the status and stderr are the command's.
- **With a terminal, `run` has no such line,** as the user would see it: an error is its message, as
  plain text.
- **The Client never sees `virsh`'s own output,** so its wording can change without the Client. What
  `boxes.py` reads today moves to the Gateway.
- **Each request has to match one regular expression as a whole,** with `re.fullmatch`. `grep -x`
  checks line by line, so a second line would slip through.
- **No request has an address in it.** The Gateway finds the VM by its UUID.
- **The VM's login shell runs the command of a `run`,** and may be fish, so the Client wraps what
  needs more than a plain command in `sh -c`, as `ssh.in_sh` does today.
- **Files needs no request of its own:** it is a `run` of the VM's `sftp-server`.
- **`port` goes to `localhost`, by that name,** and the VM's sshd tries each address that the VM has
  for it. Where that is `::1` too, as on Fedora, an app may listen there alone.

## The Gateway

- **One Python file,** on the standard library alone, run with `python3 -I`. sshd starts it for each
  request; in between, at most ssh's own connections to the VMs stay.
- **It starts programs from lists of arguments, with no shell on the box.** The command of `run` is
  one argument to the ssh that logs in to the VM. The Gateway doesn't look into it: the VM is where
  the Client may do anything.
- **It names `qemu:///system` itself,** so the README's `uri_default` step goes away. A user's own
  session, such as GNOME Boxes', isn't seen.
- **Which VM answers** (`D_vm_keys`): it checks the network, `boxes.parse_network` as it is today,
  and connects to the filter's IP right after.
- **A VM's key isn't checked,** as today: where the network is clean, only the VM can answer at its
  address. Nobody is asked to accept one.

### The config

`/etc/horda-gateway.toml`, root's, read at each request with Python's own `tomllib`:

```
# The user that the Gateway logs in as in the VMs.
login = "alice"

# Whether to connect to a VM that another VM could pose as. False when left out.
allow_unclean_network = false

[vm.phone]
login = "fedora"
```

A file that is missing, broken or has a key that the Gateway doesn't know refuses every request with
`CONFIG_ERROR`: a mistyped setting mustn't pass for its default. False is stricter than Horda today,
which connects unless its preferences say otherwise, so the README has to say so.

## On the box

```
Match User horda
  ForceCommand /usr/local/bin/horda-gateway
  AuthorizedKeysFile /etc/ssh/horda_authorized_keys
  PasswordAuthentication no
  DisableForwarding yes
```

- **It ties down the account, not a key,** so whichever key gets in, the Gateway is what runs. With
  `command=` before one key of the user's own `authorized_keys`, one wrong option of ssh's would
  offer another key and get a shell, and nobody would notice.
- **The Client always logs in as `horda`,** given in one place (`ssh._to_box`), and a box is no
  longer added as `user@tower`.
- **The script, its config, sshd's file and the list of keys are root's,** so the Gateway can't
  change them.
- **The list has the public key of each computer that runs a Client,** a line each. The private ones
  never leave those computers. A Client's key goes into that list only, never into the user's own
  `authorized_keys`, where it would open the user's account. So the setup writes the list, not the
  user by hand.
- `horda` has to be in the group `libvirt`, which is as good as root. So the script is the wall; the
  user of its own keeps smaller mistakes from the user's files and from `sudo`.
- **Tailscale's own ssh server has to be off on the box** (`tailscale set --ssh=false`). Where it is
  on, it takes port 22 of the Tailscale address, and neither sshd's file nor the list of keys counts
  there (tailscale.com/docs/features/tailscale-ssh, 2026-12-23), so nothing would hold `horda` to
  the Gateway. The setup should look, and refuse.

**The setup** is a short script in the checkout, run once with `sudo`, with the Client's public key
and the login in the VMs as its arguments. It makes the user, the box's key for its VMs, the config
and sshd's file. It prints the public key that the VMs have to accept, and the fingerprint of the
box's own key.

**The Client never hands out the Gateway or its setup.** It says "tower's Gateway is version 1, this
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

- **In `gateway/`, for now,** with tests of its own, and it imports nothing of `horda/`. The
  protocol will change often until it works, and one commit then changes both sides.
- **In a repository of its own from the first version that is installed for real.** An agent at work
  on the Client then can't change it in passing, and the user reads each of its diffs.
- **That repository owns the protocol,** with the version that `report` says. The Client knows which
  ones it speaks, and its tests run against a real Gateway.
- An older Gateway should go on working with something missing in the window, not fail. Between
  2026-12-14 and 2026-12-18 `REPORT_COMMAND` changed twice, both times for a CPU meter.

## The trial (2026-12-23)

With a trial program, which `gateway/` has replaced, first on the Ubuntu 26.04 VM
of `bin/vms` as the box (OpenSSH 10.2p1), with a stand-in for `virsh`, and the Fedora 45 VM behind
it, with a real code-server 4.151.0. It works, and the page is as quick as today.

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
- **The Client listens itself for a page,** with one `port` for each connection. ssh's own
  forwarding to a socket that the Gateway makes would also reach libvirt's socket, which `horda` may
  use.
- When the VM's network went away, a request took 19 s to fail, and the next one after worked.

### On Fedora, with a real libvirt

The same day, on `bin/vms`' `gateway` (`design/testing.md`): Fedora 45 with SELinux enforcing, and
two VMs inside it. The trial program now had the check of the network,
`boxes.parse_network` as it is.

- **SELinux has nothing against it:** no denial in the audit log, and no rule or label of ours.
- **The main refusals are the same,** and `start` and `shutdown` work on real VMs.
- **The check holds against a real attack.** With its filter on, `android` couldn't take `flow`'s
  address. With the filter taken away it did: four of five logins from the box to that address
  landed on `android`. The Gateway refused `flow` all the while and named `android`, and worked
  again once the filter was back.
- **The number of `virsh` is what costs.** With one for each question a request took 0.6-0.7 s, with
  two in all 0.25-0.5 s, each start of `virsh` being some 50 ms there. The VMs run two levels deep,
  so these don't compare with the table above.
- **The state comes first:** a VM that is off has no port on the bridge, so the check alone said
  that another VM could pose as it.
- A VM that still boots is `No route to host` or a timeout of ssh's 5 s, then the Gateway's line.

### Many at once

Also there, with 25 terminals opened at once, as a Client that brings its tabs back. A VM's sshd
takes 10 sessions on a connection (`MaxSessions`) and drops some logins beyond 10 at once
(`MaxStartups`):

| | Up | One alone |
|---|---|---|
| a login for each terminal | 20 of 25 | 0.7-0.8 s |
| shared connections, another one before one is full | 25 of 25 | 0.4 s |

- **So the Gateway shares connections, 8 sessions on each,** and makes the next one when all are
  full. A place is a lock on a file that the request holds, so it is free again however the request
  ends. ssh closes what it inherits, so the Gateway stays beside it rather than becoming it.
- **The Gateway has to notice when the Client hangs up.** A command without a terminal that prints
  nothing went on for as long as it liked, and held its place. The Gateway now waits for either end,
  the command's or its own stdout's.
- What runs in the VM may go on then, as with any ssh, and seems to count against that connection
  until it ends (likely, not looked into): ssh then logs in by itself.

### What `gateway/` showed there

The Gateway proper, put on the same box by its own `setup`, does all of the above again.

- **OpenSSH 10.5 prints `sshd -T`'s keywords as in its manual, 10.2 in lower case.** `setup` asks
  sshd whether its rule holds for `horda`, before there is such a user, and takes it back if not.
- **`virsh -q` ends no line after its own `echo`,** so the Gateway does without `-q`.
- **A port where nothing listens** gets the Gateway's `{"ok": true}`, as the VM was reached, and then
  ssh's `Session open refused by peer` and the status 255.
- **A Client whose key the box doesn't take is shut out for a while,** by sshd's penalties
  (`PerSourcePenalties`), and so is the user's own ssh from that computer. So the Client mustn't
  try again by itself after a refused login.
- `run … true` took 0.32-0.45 s, and 25 terminals at once were up within 6-7 s, all of them.

Not tried: a real network between the Client and the box, days of use, a box with many VMs, where
each filtered port adds to the check, and the switch that lets a VM through whose network isn't
clean.

## The plan (owner, 2026-12-23)

The Client's port is the test of whether the protocol has all it needs, so it comes before any review
or split.

1. **The Client moves onto the Gateway,** all of it, tried on `bin/vms`' `gateway`. On the branch
   `gateway-client`: the Client then needs the Gateway on every box, and the owner's own gets it last,
   so on master their everyday Horda would stop. In steps, each of which works on the testbed:
   1. the Client's own key, and adding a box with its fingerprint: done;
   2. the boxes and their VMs, start and shutdown: done, but for this computer's own, which goes on
      with `virsh` until step 5;
   3. what runs in a VM: the search, terminals, Files, worktrees: done;
   4. ports: code-server and the apps' pages: done. A program of the Client's listens for them
      (`horda/listen.py`), and a page stays over a connection that drops for up to 30 seconds;
   5. the old ways go: `virsh` here, the agent and `~/.ssh`, the preferences' switch for a network
      that isn't clean;
   6. the README's setup, and what the Flatpak shares.

   Horda's own tests, which have stand-ins for boxes, move to the real Gateway script along the way.
   The Gateway is then **feature complete.**
2. **An agent reviews the Gateway here,** a fresh one, not the one that wrote it: it gets the code and
   the promises, not the writer's conclusions, and tries to break it on the testbed too. What it finds
   is fixed and tried there again.
3. **The Gateway gets its own repository,** on GitHub, and the owner reviews it there in full. The
   Client's tests then need a Gateway of a known version: how it is pinned is decided then.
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
