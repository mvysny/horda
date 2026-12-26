# herdr-core keeps the terminals, and a phone reaches them

The owner's hunch, 2026-12-24: let herdr-core keep the terminals alive in the VMs in place of tmux,
and get "Horda Mobile" for free from Herdr Mobile, with the security of the owner's post,
https://mvysny.github.io/the-world-has-changed/: such software runs in a VM, a sandbox, "or under
heavily restricted single-purpose user *only*".

What herdr-core and a forwarded port do was tried on 2026-12-26, in throwaway VMs, and is in
`R_herdr_core` and `R_port_to_vm`. **Not tried: a real phone, and Claude Code itself.**

## Decided (owner, 2026-12-26)

- **herdr-core runs in the VMs alone,** and the phone reaches each VM's by a port of the host's that
  goes to that VM's sshd. No herdr-core on the host: the hub, below, is what is left if that fails.
- **Horda supports both, tmux and herdr-core,** by one switch for all of Horda, never a mix. tmux is
  for users who don't care, or run neither Herdr nor Orca, so it is the default.
- **The user ends all terminals before the switch is flipped.** Horda lists only the kind that it is
  set to: what was left behind runs on in its VM, unseen, and is there again after flipping back.
- **It is built without trying a real phone first:** Herdr Mobile talks to each VM's herdr-core
  directly, the port only passes it on, and that herdr-core has the terminals itself. What the phone
  then shows wrong is a bug of the app's, below, and changes nothing that Horda does.
- **The switch is greyed out in the preferences while a terminal tab is open,** lazygit's and Claude
  Code's too, and says to close them first.
- **Lingering is the manual's to tell, not Horda's:** the page on installing herdr-core has it as a
  step. Horda neither asks for it nor speaks of it yet.
- **The phone's port is Horda's to open, later** (the owner, after the first tries): in a PR of its own,
  `design/ideas/phone-access.md`. The manual has the port of the host's own, for whoever wants the
  phone in without Horda running. No change to the Gateway either way.
- **Ctrl+^ is the key that detaches, and Horda drops it,** typed or pasted, so nothing ever detaches by a
  key: herdr-core needs one, and in Horda it is of no use.
- **The pointer is no hand over a path while text is selected,** the price of `Q_rows`, below.
- **`hc` 0.1.23 may be downloaded for the tests,** into throwaway VMs and in CI.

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
- **The host is out of the phone's reach.** The phone has no login there, and the host passes on
  ciphertext; the phone knows each VM by the VM's own key. It opens the whole VM, not its terminals
  alone, and that is what a VM is for.
- **It works, with a stand-in for the phone** that sends what herdr#6514 recorded of the real one:
  through a host with SELinux and `clean-traffic`, two VMs at two ports, with their terminals, their
  statuses and what was typed.
- **What it costs:** the phone's key in every VM, which the owner was wary of on 2026-12-24; and each
  sshd is open to whatever the tailnet's rules let through, so with keys only. The VM needs an
  address that stays.
- **The Gateway needs no change,** if the host's admin sets the port up: by `tailscale serve`, or by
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
- **Lingering has to be on in each VM,** else closing Horda ends every terminal soon after: the host
  holds its connection to a VM for five minutes, and then the last login is gone. The manual says so.
- **A bell rung while nobody is attached is lost,** unlike tmux's (`D_bell`). A status isn't: it is
  there at the attach, and says more.
- **A VM without `hc`** is told as one without tmux is: a banner in the tab.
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

- **Never as the host's user `horda`,** which is as good as root there: herdr-core's API is a shell.
  As a user of its own, outside of `libvirt`, it is one more Client of the Gateway, but a shell on the
  host all the same, to be shut in by systemd or podman; or in a VM of its own.
- A hub that was taken over has all that its key opens: every VM of the host.
- A hole in `hc`, which joins the VMs, would be the one way from a bad VM to the others. The ports
  have no such place.

## Where the code stands on tmux

Read on 2026-12-26, not tried. `horda/shell.py` makes every command, so most of the switch is a second
set of the same functions there, or in a file beside it, and one place that picks.

- **Made and found by:** `create`, `attach`, `running`, `end`, `pane_folder`, `LIST_COMMAND` with
  `parse_sessions`. `whereabouts` and the following of a shell's folder need only that `HORDA_TAB` is in
  the environment of what the terminal runs.
- **Names:** `_target` lets through Horda's own names and tmux's `$3`. herdr-core's ids need a check as
  strict, and the invariant on names in `AGENTS.md` a word on them.
- **The tab's group** is a tmux option, base64 for its spaces; a label of `hc`'s has rules of its own.
- **A program in place of the shell,** lazygit or Claude Code, stays in sight if it failed: tmux's
  `remain-on-exit failed`.
- **Who calls them:** `horda/ui/terminal_tab.py` with its exit statuses and its words on tmux,
  `horda/worktrees.py` (`losses_command`, `remove_command`), `horda/ui/files_tab.py`, and
  `horda/ui/vm_row.py`, which lists a VM's sessions once, before it first asks for its folders. A flip
  has to list those of every running VM anew.
- **What Horda reads out of the output takes tmux for granted:** `StatusReader` says `outdated` when
  tmux never asks about OSC 7501, and the window then tells the user to upgrade tmux; `ModeReader` and
  `horda/ui/terminal_input.py` send Escape in a way that is for tmux alone (`R_tmux_escape`).
- **The mouse:** selecting with a drag, a double click and a triple click, and the middle button's
  paste, are tmux's keys in `horda/tmux.conf` while no program takes the mouse. With `hc` they are the
  widget's.
- **The preference** is one more like `horda/first_tab.py`: kept in the state file, and a value that this
  Horda doesn't know is tmux.

## In this order

1. **Scrolling back, `Q_rows`,** in a throwaway VM with the real `hc`: the riskiest part, so before
   anything is built on it. If no way keeps the paths and the rectangle, ask the owner.
2. **How the tests get an `hc`, `Q_test_hc`,** and then its commands, with tests of the real one.
3. **The terminal's tab on it:** attach, connect again, end, titles, statuses, the bell, lazygit, Claude
   Code, worktrees, Files, opening a path.
4. **The switch,** in the state file and the preferences.
5. **The manual:** `docs/herdr.md`, below.
6. **Graduate this file:** a `D_` entry, `D_terminal_tmux` and `D_bell` rewritten where they are no longer
   true, the invariant and the module map in `AGENTS.md`, `design/testing.md`; then delete it.

Done is: with the switch at tmux, nothing changed, and all of today's tests pass as they are; with it at
herdr-core, whatever works in a terminal today works, but for what this file says is lost.

## The manual's page, `docs/herdr.md`

Marked as from the version that brings it, `pyproject.toml`'s. It has:

- what herdr-core gives over tmux, and that whoever needs neither it nor the phone stays with tmux;
- installing `hc` in a VM, at a version named, with its SHA-256 checked; then lingering, and what is
  lost without it; then the switch, all terminals closed first;
- the phone: an address of the VM's that stays, its sshd with keys only, the phone's key in the VM's
  `~/.ssh/authorized_keys`, and a port of the host's for each VM, by `systemd-socket-proxyd`, with
  the two booleans on SELinux, or by `tailscale serve`, which `R_port_to_vm` has not seen work;
- that the fingerprint the phone shows is the VM's, not the host's, how to print it in the VM to
  compare, and that a VM installed anew has another;
- what a lost phone means: it opens all of each VM that has its key, until the key is taken out there;
- that the phone and Horda share a terminal's size, and the app's bugs, above. **Nobody has tried a real
  phone:** the page says so, until the owner has.

`docs/index.md` and `docs/vms.md` get a line that links to it.

## The open questions, answered on 2026-12-26

Tried with the real `hc` 0.1.23 in a VM; how is in `R_herdr_core` and `R_qtermwidget`. Nothing is built yet.

- `Q_rows`: **yes, the cells can be read with a history,** a line at a time through qtermwidget's
  selection, more surely than today, as a line that wrapped is no question any more. So the paths and
  the rectangle work, scrolled back too, and the widget keeps its history all the time. One thing is
  lost: while running text is selected, the pointer is no hand over a path, as reading would let go of
  the selection. A press outside of it lets go of it anyway, so the Shift+click works.
  - Before each attach, `CSI H CSI J CSI 3 J` from the VM empties the history, in the same stream as
    what follows. CAN becomes `ESC \`, and the paint's two `CSI 2 J` become `CSI J`, else each attach
    leaves two screens of blank lines in the history.
- `Q_detach_key`: **yes,** by an `XDG_CONFIG_HOME` of that attach's own, a folder that goes with it. Some
  Ctrl chord always detaches, though: Ctrl+^ is what the fewest programs use, but vim does.
- `Q_test_hc`: **yes,** an `XDG_RUNTIME_DIR` of its own keeps `hc` from systemd, also as root in CI's
  container, and each stand-in VM gets a core of its own by three folders.
- `Q_mark`: **yes,** by `env HORDA_TAB=…` before the program, and by a label, which the whole list has,
  though `hc ls` doesn't show it.
- Asking a VM for its list starts a core there, so the listing looks for the core's socket first.
