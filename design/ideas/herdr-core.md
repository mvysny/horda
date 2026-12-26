# herdr-core keeps the terminals, and a phone reaches them

The owner's hunch, 2026-12-24: let herdr-core keep the terminals alive in the VMs in place of tmux,
and get "Horda Mobile" for free from Herdr Mobile, with the security of the owner's post,
https://mvysny.github.io/the-world-has-changed/: such software runs in a VM, a sandbox, "or under
heavily restricted single-purpose user *only*".

What herdr-core and a forwarded port do was tried on 2026-12-26, in throwaway VMs, and is in
`R_herdr_core` and `R_port_to_vm`. **Not tried: a real phone, and Claude Code itself.**

## Decided (owner, 2026-12-26)

- **herdr-core runs in the VMs alone,** and the phone reaches each VM's by a port of the box's that
  goes to that VM's sshd. No herdr-core on the box: the hub, below, is what is left if that fails.
- **Horda supports both, tmux and herdr-core,** by one switch for all of Horda, never a mix. tmux is
  for users who don't care, or run neither Herdr nor Orca, so it is the default.
- **The user ends all terminals before the switch is flipped.** Horda lists only the kind that it is
  set to: what was left behind runs on in its VM, unseen, and is there again after flipping back.
- **It is built without trying a real phone first:** Herdr Mobile talks to each VM's herdr-core
  directly, the port only passes it on, and that herdr-core has the terminals itself. What the phone
  then shows wrong is a bug of the app's, below, and changes nothing that Horda does.

## Why

- **A standard piece grows by itself (owner).** Others write clients for herdr-core, and Horda gets
  them without writing any. Nobody writes one for Horda's tmux sessions.
- **The phone sees only what herdr-core keeps,** so the phone needs the switch: an agent in tmux
  isn't there.
- **Statuses on every distribution.** tmux passes OSC 7501 on only from 3.9, which neither Ubuntu
  26.04 and 26.10 nor Fedora 45 has.
- News instead of questions: titles, statuses, the program in front and its folder come as events.

It saves no lines. What is tmux's own is `horda/shell.py` and `horda/tmux.conf`; with both kept,
herdr-core's part comes on top.

## The way in for a phone: a port for each VM

```
phone ──tailnet──▶ tower:2201 ──TCP──▶ web:22 ──▶ herdr-core connect, in web
```

- **herdr-core has no port to forward.** The phone logs in with ssh and runs `herdr-core connect`, so
  what is forwarded is the VM's sshd. That also goes around herdr-app#1702, that the phone doesn't
  show machines joined with `--via`: each VM is a machine of its own.
- **The box is out of the phone's reach.** The phone has no login there, and the box passes on
  ciphertext; the phone knows each VM by the VM's own key. It opens the whole VM, not its terminals
  alone, and that is what a VM is for.
- **It works, with a stand-in for the phone** that sends what herdr#6514 recorded of the real one:
  through a box with SELinux and `clean-traffic`, two VMs at two ports, with their terminals, their
  statuses and what was typed.
- **What it costs:** the phone's key in every VM, which the owner was wary of on 2026-12-24; and each
  sshd is open to whatever the tailnet's rules let through, so with keys only. The VM needs an
  address that stays.
- **The Gateway needs no change,** if the box's admin sets the port up: by `tailscale serve`, or by
  systemd, which on SELinux takes two booleans (`R_port_to_vm`).

### Herdr Mobile's bugs that may be in the way

- **herdr#6514, open: on Android a machine shows as offline though the core answered well.** The
  reporter's sshd has a forced command, which this way doesn't need, but nothing says that this is
  why.
- **herdr-app#886, open: iOS refuses a second user at an address it has.** Perhaps a second port too,
  and then a second VM. A maintainer, 2026-11-12: "it'll be in the next update".
- For it: on herdr-app#1702 somebody has a container of theirs on Android over Tailscale, at a second
  sshd on port 2222 (2026-12-25).
- herdr-app#1223, open: **the phone apps are closed source.** All the more reason that a phone's key
  opens nothing but VMs. **Hirte**, for the iPhone, is Apache-2.0, small, and another client.

## What Horda has to do for the switch

A terminal is made, listed, attached to, asked what runs in it, and ended by commands that
`horda/shell.py` makes; herdr-core's are others with the same jobs: `hc run --bg --cwd … --label`,
`hc ls --json`, `hc attach --history`, `hc kill`. The group of tabs is a label. In Horda's own widget,
lazygit, the title, the status and the bell of an attached terminal worked at once. What doesn't come
by itself:

- **Scrolling back becomes Horda's,** the most work. qtermwidget keeps the lines once its history is
  on, but:
  - Horda drops the wheel where no program takes the mouse, as tmux always did; it and
    Shift+Page Up have to scroll the widget.
  - **The path under the pointer and the copy of a rectangle stop working:** both read the screen's
    cells with `rows`, which knows them only while there is no history.
  - Each new connection prints the history again: after one, every line was there twice. The widget's
    has to be emptied first.
  - The first byte of a paint, CAN, is drawn as `▒` and ends up as the history's first line.
- **Lingering has to be on in each VM,** else closing Horda ends every terminal soon after: the box
  holds its connection to a VM for five minutes, and then the last login is gone. Horda has to say so
  before it makes the first terminal, not after one is lost.
- **A bell rung while nobody is attached is lost,** unlike tmux's (`D_bell`). A status isn't: it is
  there at the attach, and says more.
- **A VM without `hc`** is told as one without tmux is.
- **The phone and Horda share a terminal's size:** while the phone shows one, it is small in Horda.
  tmux does the same with two clients.

**Installing `hc` is the user's,** as with tmux: "Nothing of Horda's is installed in a VM" still
holds. It is in no distribution, so it is one more download to trust and to update, in each VM. Nobody
can read all the software they run any more; a stolen account or a poisoned update is the likelier way
in. So it stays at a version that the user picked, and a new one waits a couple of weeks.

## What is left if the ports fail: a hub

One herdr-core more, which joins the VMs' cores with `--via` through the Gateway's `run`, so that a
client logs in once and sees all. **It works with the Gateway as it is** (`R_herdr_core`), but Herdr
Mobile doesn't show joined machines (#1702: three people have it, no maintainer has answered; the
core does send them, so the app alone is why).

- **Never as the box's user `horda`,** which is as good as root there: herdr-core's API is a shell.
  As a user of its own, outside of `libvirt`, it is one more Client of the Gateway, but a shell on the
  box all the same, to be shut in by systemd or podman; or in a VM of its own.
- A hub that was taken over has all that its key opens: every VM of the box.
- A hole in `hc`, which joins the VMs, would be the one way from a bad VM to the others. The ports
  have no such place.

## Open

- `Q_flip`: does Horda refuse the switch while a terminal is open, or only say what the user should do?
- `Q_rows`: can the cells be read with a history, or does the widget get its history only while the
  user scrolls back?
- `Q_lingering`: does Horda only say that it is off, with the command, or offer to run it in a
  terminal, as it takes sudo's password?
- `Q_door_setup`: do the ports stay something that the manual tells, or does the Gateway's `setup` make
  them, and `authorize-vms` hand out the phone's key?
