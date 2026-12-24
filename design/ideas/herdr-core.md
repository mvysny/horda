# herdr-core keeps the terminals, and a phone reaches them

The owner's hunch, 2026-12-24: let herdr-core keep the terminals alive in the VMs in place of tmux,
run one more that joins them all beside the Gateway, and get "Horda Mobile" for free from Herdr
Mobile, with the security of the owner's post, https://mvysny.github.io/the-world-has-changed/:
such software runs in a VM, a sandbox, "or under heavily restricted single-purpose user *only*".

Read, not run: everything here is from docs, source and issues of 2026-12-24, herdr-core at b7a5ad1
(0.1.23), herdr-app at 3178841. Nothing was installed. Paused there, to be thought through without a
rush (owner, 2026-12-24).

## In short

- They are three ideas, and each can be had without the others: herdr-core in place of tmux, one
  core that joins the VMs' cores (the hub), and a client on the phone.
- **Why at all (owner): a standard piece grows by itself.** Others write clients for herdr-core,
  and Horda gets them without writing any; Hirte, below, is one already. Nobody writes one for
  Horda's tmux sessions.
- **The phone is the prize, tmux's lines are not:** about 1 % of Horda would go.
- **The hub must not run as the box's user `horda`,** as its API is a shell. As a user of its own,
  shut in, it is one more Client of the Gateway, which, by the source, needs no change for it.
- **Herdr Mobile can't use a hub today** (the bugs below). A door for each VM might do without one.
- First step: the experiment at the end, which changes nothing in Horda.

## What may be lost, and what may not

One user owns the box, all its VMs and every device with a key, and guards those devices (owner,
2026-12-24). So a lost phone or laptop decides nothing here, and a key that opens only some VMs can
wait. What counts is software that the user trusted and shouldn't have: nobody can read all of it any
more, now that agents rewrite a program in a day, so a client is trusted a little and shut in.

| | A bad client, or a bad `hc` | A bad VM |
|---|---|---|
| the user's computer, with photos and the like | never | never |
| the box | never | never |
| the other VMs | may be lost: the client reaches them all, and choosing a solid one is the user's part | not, but for a hole in `hc`, which joins them |
| what a VM's logins open, such as a repository | as much as the VM holds | as much as the VM holds |

The last line is not Horda's to keep. Open sources can't leak, but **the account of a developer who
publishes them is precious** (owner, 2026-12-24): whoever has it can change them for everybody who
uses them. So a VM holds no login that may push or release, as the owner's post has it, or at most
one that can only open a pull request.

An established project means no harm; a stolen account or a poisoned update of it is the likelier
way in. So `hc` stays at a version that the user picked, and a new one waits a couple of weeks, as
others often notice by then. That is what open source still gives: others may look, also where the
user doesn't.

## What herdr-core is

`hc`, Apache-2.0, in Rust: a server for each user that keeps programs in terminals, draws nothing,
and is reached at a Unix socket, or through `ssh web herdr-core connect` over stdin and stdout. It is
what the Herdr desktop app stands on, and not the Herdr of `R_herdr`, a TUI with a server of its own.

- JSON-RPC, described by a schema in its repository; terminals are streams of the program's own
  bytes. "Preview", 0.x, but a test of theirs fails on any change that would break a client.
- **Statuses are OSC 7501 alone:** it stores what the program says and never reads the screen, just
  as `D_program_status` has it.
- `hc machine add` joins another machine's core: its terminals are in the same list, as `web/t3`,
  and calls for them are passed on. The way there is ssh, or any command given with `--via`.
- **A client needs no other API for them.** `terminal.attach web/t3` is as `t3`, and their news comes
  in the same `events.subscribe`; only another core is told of a core's own terminals alone, against
  echoes (`here_only` in `events.rs`). What a client does have to ask each machine for is the layout:
  the spaces and tabs are a document on every machine, `doc.get` with `on`, in the desktop app's own
  format, which isn't promised to stay (herdr-app#43).
- **No port forwarding over ssh.** Its `stream.open` does TCP, but only between members of a "Herdr
  Network", its own mesh over iroh with relays at herdr.dev. So code-server, the apps' pages and
  Files stay with Horda and the Gateway's `port` and `run`, as the owner thought.

## 1. herdr-core in place of tmux

### What Horda would gain

- **Statuses on every distribution.** tmux passes OSC 7501 on only from 3.9, which neither Ubuntu
  26.04 and 26.10 nor Fedora 45 has. This is the best reason.
- News instead of questions: `events.subscribe` tells of terminals made and ended, of titles,
  statuses, and the program in front with its folder.
- Labels for a tab's group in place of `@horda_group`, and no key table to keep tmux's keys away.
- `--keep`: after a restart of the VM, a new shell in the same folder, with the last screen above it.
- The same terminals are there for the Herdr desktop app, `hc attach` in any terminal, and a phone.

### How many lines it saves

Horda has 17,200 lines in `horda/`. What is tmux's own is `horda/shell.py`, 310 lines with its doc
comments, `horda/tmux.conf`, 27, and a few dozen in `terminal_tab.py`, `window.py` and `vm_row.py`.
But a terminal still has to be made in the right folder, listed, attached to, asked what runs in it,
and ended, only with other commands. An estimate: **150 to 250 lines fewer, and about as many in the
tests.** Connecting again, the banners, the two drawings, links, paths and themes all stay. Keeping
the terminal alive is not what costs Horda its lines; showing it is.

Keeping both, tmux and herdr-core, would add lines instead.

### What it costs

- **Scrolling back becomes Horda's.** tmux keeps what scrolled off and the wheel asks tmux;
  herdr-core passes the raw bytes and expects the terminal to keep them (`hc attach --history N`
  only fills it at the start). qtermwidget can, its history is merely off; Horda's own drawing has
  none and would need one, or go. So would selecting past the screen's edge.
- **It is in no distribution.** tmux is an apt or dnf away; `hc` is a `curl | sh`, or a binary whose
  SHA-256 comes from the same server, without a signature of its own (their `docs/security.md`). In
  a VM the harm ends at the VM, which is what the VM is for, but it is a new thing to install and
  update in each, every week or two: 0.1.10 to 0.1.23 took from 2026-10-23 to 2026-12-01.
- Sessions made by hand in tmux would get no tab.
- Ctrl+\ detaches in `hc attach`, and never reaches the program. The key is a setting in the VM; or
  Horda speaks the framed protocol itself, which is more lines again.
- "Nothing of Horda's is installed in a VM" still holds: `hc` would be the user's tool, as tmux is.

## 2. The hub: one core that joins the VMs' cores

herdr-core has no rights to give out: "Anyone who can connect to its API can run commands, read and
change files" as its user, on its own machine as on every one it joined. A `ForceCommand` that allows
`herdr-core connect` alone holds nothing back, as `terminal.run` is one of the calls that go through
it. So the question is whose shell the phone gets, and where:

- **As the user `horda` on the box: no.** `horda` is in the group `libvirt`, as good as root, since
  it may give a VM any of the host's disks; and it owns the box's key, which every VM lets in. That
  is bearable only because the Gateway is all that a login as `horda` can run, with its five
  requests (`D_script_of_sshd`, `D_forced_user`, both the Gateway's). herdr-core beside it, for the
  same user, would be a way around that wall: a bug in a closed app, a bad update of `hc` or
  a VM that finds a hole in it would have the box, and with it every VM.
- **As another user on the box, without `libvirt`:** much better, and what the post allows. Its key
  for the Gateway opens the VMs, as the hub's does anywhere. What is left is a shell on the box,
  one hole in the kernel or in a setuid program away from root, and a big, young program that reads
  on the box what the VMs send, where the Gateway only passes it on. systemd could take most of the
  rest of the box away from it.
- **In a VM of its own:** the same, but the shell is in a VM that holds nothing. It costs some memory
  and one more system to keep up to date.
- A filter before the core's socket, which lets through only calls for joined terminals, would do
  for any of the three. It would be ours to write and to keep in step with their API.

**A user of its own on the box** (owner, 2026-12-24), which the Gateway's `setup` could make beside
`horda`, if asked to; that is a change in the Gateway's repository. Making the user is the small part.
"The box: never" also asks that what the core starts is shut in (`Q_hub_shut_in`), that a login as
this user runs `herdr-core connect` whatever the client asked for, and that it can't start a core
outside of its sandbox, as `hc` does by itself when none runs. The experiment may still use a VM, as
that needs none of this.

Either way the hub is a Client of the Gateway, as Horda on a laptop is, with a key of its own in the
box's list:

```
phone ──ssh──▶ hub: herdr-core ──ssh, Gateway's `run <uuid>`──▶ VM `web`: herdr-core
laptop, Horda ──────────────ssh, Gateway─────────────────────────▶ VM `web`: the same terminals
```

On the hub, once for each VM:

```
hc machine add --name web --via 'ssh horda@tower run 6f1c…'
```

`--via` gets a line for a shell as its last argument, `sh -c '… herdr-core connect'`, which is what
`run` takes. The Gateway's first line, `{"ok": true}`, should do no harm: the core skips every line
until the reply to its `hello` (`dial` in their `machines.rs`). So the Gateway should need no change.

- **Can a VM reach the others through the hub?** By the source, hardly: the hub dials, never the VM,
  and over that line a VM may only send to, read, get and wait for those terminals on the hub that
  started one in this VM (`CALLS_BACK`, `from_machine` in `remote.rs`). So nobody starts agents from
  a terminal on the hub.
- **What a hub that was taken over can do:** all that its key may, which is every VM of the box, on
  and off too. `waiting/gateway-several-users.md` would narrow that.
- The Herdr Network stays unused: no login, no invitation, no relay.
- **Horda doesn't go through the hub.** It reaches each VM's core by the Gateway as today: one hop
  less, and no terminal is lost with the hub. The hub is for those who can't speak to the Gateway.

## 3. The phone

### Herdr Mobile's bugs that are in the way

- **herdr-app#1702, open, "Mobile: machines the host's herdr-core reaches over a custom command
  (distrobox, `--via`) don't appear": the one the owner meant.** The phone shows the terminals of
  the core that it logs in to, and not those of the machines joined to it with `--via`, though that
  core lists them and the desktop app shows them. For another machine the phone wants an ssh login
  of its own. The API isn't why: by #6514's recording the phone subscribes to everything, so the hub
  should send it `web/t3` too. Two guesses at a closed app: it leaves out what has a machine in its
  address, so as not to show twice what it also reaches itself; or it doesn't ask for the layout of
  the joined machines. Either would be mended in the app alone. Three people have it. Nothing says
  that a fix is planned: the label "bug" is the reporter's own, nobody is assigned, and no
  maintainer has answered.
- **herdr-app#870, open: no jump hosts (`ProxyJump`),** so it can't get to a VM behind the box by
  itself either. #1133, the same for iOS, was closed in its favour by a maintainer.
- herdr-app#886, open: iOS refuses a second user at an address it has. A maintainer, 2026-11-12:
  "it'll be in the next update".
- herdr#6514, open: on Android a machine shows as offline though the core answered well. **The
  reporter's sshd has a forced command, which is what the door below needs.**
- herdr-app#1223, open: **the phone apps are closed source,** unlike the core and the desktop app,
  and nobody has said why. All the more reason that a phone's key opens nothing but terminals.

### Without a hub: a door for each VM

#1702 asks for one ssh login per machine, so give it one. An sshd, on the hub's VM or as a feature
of the Gateway's, has a user or a port for each VM, and a `ForceCommand` that hands the phone's
command to the Gateway's `run <uuid>` and drops the first line of the answer. The phone sees `web`
as a machine of its own and ends up in that VM, never on the box. It waits for no bug but, on iOS,
perhaps #886. As the phone may send any command, the door opens the whole VM, not its terminals
alone, and that is what a VM is for.

### Other clients for the same core

- **Hirte**, for the iPhone, Apache-2.0, in Swift: over ssh, with the key in the Secure Enclave. Its
  source knows addresses such as `machine/t7`, so it may show a hub's VMs already. Small: 10 stars,
  last pushed 2026-11-10. Open, so what is missing for a hub could be sent to it, as it can't be to
  Herdr Mobile.
- **Ovis**, MIT, a web app with apps for Android and the iPhone: runs beside the core, a chat for
  Claude Code, approvals with a tap, push. It has accounts, a relay and usage counts, the last on
  by default; it does without the first two. Much to trust, so on the hub if anywhere.
- **The Herdr desktop app** shows machines joined with `--via`, as #1702 says, so it could reach the
  VMs through the Gateway with a key in the box's list, and no hub.
- **A web app of Horda's own,** a page on the hub with xterm.js: the most work, the login and the
  notifications above all, and only if none of these will do. The API makes it smaller than it would
  be over tmux.

## Open

- `Q_scrollback`: is qtermwidget's own history good enough with raw bytes, and does Horda's own
  drawing get one, or go? This decides whether part 1 saves anything.
- `Q_trust`: who reads `hc`'s updates, and is a build from its source, pinned by its commit, bearable
  in each VM? It needs Rust and Zig 0.16.
- `Q_hub_or_doors`: doors work around #1702, a hub waits for it. Hirte may make the hub useful first.
  The owner, 2026-12-24: no rush, so rather wait for clients that talk to the hub alone, which passes
  all on to the VMs' cores. The core does that already, and the desktop app uses it; only the phone
  is missing. VMs on a bridge to the LAN, for the phone to reach directly: hardly, as each would be
  one more machine of the LAN, with the phone's key to hand out to every one.
- `Q_hub_shut_in`: how is the hub's user on the box shut in, so that a shell of its own is worth
  nothing there? A service that systemd ties down, or a container of rootless podman with nothing of
  the box's in it but the key for the Gateway.
- `Q_hub_install`: where does `hc` on the box come from, which version, and who updates it? The setup
  downloads nothing today.
- `Q_door_place`: in the Gateway, which would then know of phones, or on a VM of its own, which
  keeps the Gateway as it is?
- `Q_phone_network`: how the phone gets to the box or the hub at all, from outside: a VPN, or a port
  open to the world.
- `Q_bell`: does a bell rung while nobody is attached still reach the tab, as with tmux?
- `Q_both`: tmux is in every distribution, so is `hc` in place of it, or a choice for each VM, which
  costs lines instead of saving them?

## The experiment, before any code

On `tests/vms/vms`' VMs, which hold nothing private, with the phone as the only new device:

1. herdr-core in two VMs, and a third VM as the hub, joined with `--via` through the Gateway as
   above. Does it connect, and connect again after a VM's restart?
2. Claude Code in an `hc` terminal: does its status show in `hc ls` on the hub?
3. A door for one VM, and Herdr Mobile on it: does #6514 strike? Then Hirte on the hub.
4. `hc attach` in a Horda terminal, by hand: scrolling, lazygit, links, the bell.

If 3 works, the phone is there without a line of Horda's, tmux can stay, and part 1 is a question of
its own: worth it for the statuses, unless tmux 3.9 reaches the distributions first.
