<img src="horda/ui/icon.svg" alt="Horda's icon: a horde of agents, each peeking out of a crate of its own" width="128">

# Horda

Horda opens your projects as tabs of one window, whichever virtual machine they live in. It is for
working with AI coding agents safely: code, build tools and agents stay inside the VMs, so a rogue
build script or a misled agent can't reach the rest of your computer. Horda owns the window, the
list of projects and the connections; ssh, code-server and tmux do the rest.

**Today** it shows your VMs and how busy the machines are that run them, starts a VM and shuts it
down, finds a folder in any running VM as you type, and opens it in that VM's code-server, in a
tab; a terminal in the same VM and folder goes next to it, in a tmux session that outlives a lost
connection and the window, and is a tab again when Horda starts. The folders you opened last come
first, also those in a VM that is off.

## Why yet another agentic IDE?

Horda isn't one. It has no editor, no agent chat and no diff viewer: the IDE is the code-server in
each VM, with the extensions installed there, the agents run in tmux there, and Horda puts them side
by side in one window. What it adds is what is around them: the VMs of all your boxes in one list,
buttons that start and shut down each one, a search for a folder in all of them at once, and a host
that none of them can reach. It is a small Python program, so that you can read it before you run
it.

Other tools do a part of this:

- **Agent apps,** such as Orca, AgentMux and agent-session-manager-desktop, show your projects on
  other machines over ssh and keep the agents running there. The smaller two start no VM and run the
  agents as you, with nothing between them and the rest of the machine. Orca is a whole IDE that
  installs a server of its own on every machine it reaches, and can start a sandbox per worktree at a
  cloud provider or in Docker. Their editors are their own, not VS Code.
- **Sandboxes for agents,** such as vmforai and sadbox, keep each project in a VM of its own, which
  they make on your computer; sadbox also decides what the VM may reach on the network. vmforai
  works in a terminal and sadbox in a browser tab, and neither has VS Code.
- **VS Code with Remote - SSH** gives you VS Code itself on another machine, but its window runs on
  your computer, and Microsoft's own note says that "a compromised remote could use the VS Code
  Remote connection to execute code on your local machine". DevPod connects the IDE on your computer
  to a workspace elsewhere too, and so does Coder Desktop, which needs a Coder server and has no
  Linux version.

What each of them does, and where its docs say so, is in [design/research.md](design/research.md),
from `R_vscode_remote_ssh` on, as the docs stood on 2026-12-14.

## The setup it expects

Linux everywhere: there is no support for macOS or Windows.

**Your computer,** the host, where Horda runs: GNOME, Python 3.11 or newer, `ssh` and `fzf`. No
development tools and no agents; those live in the VMs.

**ssh has to know every box already.** Horda never accepts a box's key by itself. When ssh refuses
one, Horda shows the command that connects there in a terminal, where you can compare the key and
accept it, once. A VM's key isn't checked: Horda takes whatever key a VM shows, and nothing is
accepted or kept, so a VM installed anew just connects.

On libvirt's default network, though, a VM with root can take another VM's address, and with it
that VM's tabs. If that matters to you, put libvirt's `clean-traffic` filter with a fixed IP on every
VM of the box's network, as [virtui](https://github.com/mvysny/virtui)'s health check does, and turn
on "Connect only to VMs that no other VM can pose as" in Horda's preferences. Horda then refuses a
VM where any VM on its network lacks the filter, and says which. The filter lets only IPv4 and
ARP through: no IPv6, and containers or nested VMs bridged inside the VM with MACs of their own lose
their network. A VM keeps the address the filter gives it; another one set inside it is dropped. A
VM bridged to your LAN is never safe from the LAN's other machines this way.

**Each box,** which is a machine that has VMs. Your computer is one if it has `virsh`; any other is
added in Horda by its hostname. A box needs:

- an ssh server that lets you in without asking for a password, unless the box is your computer,
- `virsh`, allowed to manage the VMs without a password: usually that means being in the group
  `libvirt`. Horda shows what `virsh list --all` shows. If your VMs are missing there, put
  `uri_default = "qemu:///system"` into `~/.config/libvirt/libvirt.conf` on the box,
- [virtui](https://github.com/mvysny/virtui), running. It gives each VM the memory it needs and takes
  back what it doesn't; Horda starts and shuts down VMs, and leaves their memory to virtui.

**Each VM:**

- an ssh server that lets you in from your computer with a key, without asking for a password. Horda
  connects through the VM's box, so only the box has to reach the VM,
- [code-server](https://github.com/coder/code-server), running as a service of the user that ssh logs
  in as. Horda reads its address and its password from `~/.config/code-server/config.yaml` and logs
  you in. Keep `auth: password`: other users of your computer can reach the forwarded port too. Keep
  `cert: false`, as ssh encrypts already,
- tmux, which keeps each terminal's shell, and the agent in it, running while Horda is away,
- if you want it, [lazygit](https://github.com/jesseduffield/lazygit), where your login shell finds
  it, as in `~/.local/bin`.

A VM doesn't need fzf: it only lists its folders, and Horda searches the lists of all VMs at once.

How many VMs, and what goes into which, is up to you: one per customer, per kind of work, or per
project. The less a VM holds, the less an accident in it can cost.

## Install

On your computer, from your distribution's own packages. On Fedora:

```
sudo dnf install python3-gobject gtk4 libadwaita webkitgtk6.0 vte291-gtk4 python3-pyyaml openssh-clients fzf
```

On Ubuntu 26.04:

```
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0 gir1.2-vte-3.91 python3-yaml openssh-client fzf libglib2.0-bin
```

Get a checkout of this repository and start it:

```
bin/horda
```

At every start, Horda writes `~/.local/share/applications/local.Horda.desktop`, the desktop entry
through which GNOME shows Horda's icon. With it, Horda is also in GNOME's app grid, and can be pinned
to the dash. If you move the checkout, start `bin/horda` from its new place once.

There is no config file. Horda remembers the boxes you add, the port on your computer and the
colour it gave each VM, how far the pages are zoomed, the terminals' theme and font, and the
folders you opened last, in `~/.local/state/horda/state.json`. What ssh should know about a box or a VM goes
into `~/.ssh/config`, where a VM goes by its name in `virsh`; Horda leaves out its port
forwards, `RemoteCommand` and `RequestTTY`. If your user is called differently in the VM `web`, for
example:

```
Host web
    User dev
```

## Use

- **Type** to find a folder in any running VM. It matches the way fzf's Alt+C does: `wshop` finds
  `work/shop`, also through a link to a folder. The recent folders that match come first, under
  Recent, also those in a VM that is off. The other matches follow, projects first: folders with
  `.git` or a build tool's file, such as `pom.xml`, `build.gradle` or `pyproject.toml`. The folders
  inside a project are left out, and so are hidden folders and `node_modules`. Click a match to
  open it, or use the keys below.
- **Recent:** the last 20 folders you opened, above the boxes, newest first. A folder in a VM that
  is off opens all the same: its tab starts the VM, says that it boots, and shows code-server once
  the VM answers. A folder that is gone, or whose VM or box is, is left out. Its `×`, or Delete,
  takes a folder off the list at once; it is back the next time you open it.
- **A terminal** opens with Alt+T, right after the tab you are in, logged in to the same VM, in the
  folder that tab shows; from a terminal, where its shell is now. Its title names the folder it
  started in. It is a tmux session in the VM, which goes on when the connection is lost, when your
  computer sleeps and when Horda ends; the tab connects again by itself. The wheel and Shift+Page
  Up scroll back through what it showed, Shift+Page Down on, unless a program in it, such as an
  editor, has a screen of its own. tmux's own keys are off in it, also those of your tmux config,
  so no window or pane opens that no tab shows; your config's options, such as the history's length,
  still hold. It closes when its shell ends. Closing it ends the session, and asks first if
  something other than the shell still runs in it. Alt+I in it shows code-server again on the
  folder it started in, right after it if its tab was closed.
- **lazygit** opens with Alt+A and then G, right after the tab you are in, in the folder where a
  terminal would open; it has no key of its own. It runs in a tmux session as a terminal's shell
  does, without a shell around it, so `q` closes its tab. If it fails as it starts, its tab stays
  and shows what it said. What it copies stays in the VM, and a link it opens goes nowhere: neither
  reaches your computer.
- **Every tmux session** in a running VM has a tab once Horda starts, also one you started by hand.
- **Preferences**, the button at the bottom of Projects, or Alt+A and then `,`, set how the
  terminals look, with a few lines to try it on. The font is any monospace one on your computer, at
  any size, from GTK's font dialog; until you pick one, it is the one GNOME gives terminals. The
  colours are the 180 themes of [alacritty-theme](https://github.com/alacritty/alacritty-theme),
  each with a swatch, and a search. Every terminal takes what you choose at once, a theme also with
  the arrow keys, so you can look through them. Until you pick one, it is Catppuccin Latte. Their
  Advanced page can have WebKit draw code-server's pages without the GPU, from Horda's next start,
  should a page glitch or the GPU's memory fill up. Enter or Escape closes the preferences.
- **A link** in code-server opens in your normal browser, also one in an extension's panel, such as
  Claude Code's chat. A link to an app that runs in the VM, such as the `localhost:8080` that a web
  app opens as it starts, opens there too, at a port of Horda's that leads to the app: between
  10000 and 19999, the same one each time, and open to the other users of your computer, as with
  `ssh -L`. A folder that code-server opens in a new window, such as a worktree's, opens in a tab
  right after. A download is refused: use `scp`.
- **A VM's state** is the icon in front of it: a green ▶ while it runs, a grey ■ while it is off,
  and its name dimmed, a grey ⏸ while it is paused or shutting down.
- **Start** a VM with the Start in its row. Its folders can be found as soon as it answers.
- **Shut a VM down** with Shut down: its system is asked to shut down, as by its power button,
  and a spinner turns until the VM is off. Its tmux sessions end with it. A VM that ignores the
  request goes on running; Shut down asks again.
- **A colour** per VM tints its tabs, and a line of it marks the tab that is shown, so a glance
  says in which VM a tab is. In Projects, each folder names its VM on a pill of that colour. A new
  VM gets the colour that the fewest others have; the dot in front of its name changes it or takes
  it away.
- **Add a box** at the bottom of the list. The `−` next to a box only makes Horda forget it.
- **The tabs** are in the title bar, after Horda's name, each titled with its folder's own name,
  such as `shop`; a terminal's has a terminal's icon in front, and lazygit's a branch. The tooltip
  names the VM and the whole folder. They wrap onto more rows when they don't fit, so every one
  stays in sight; the window's buttons stay beside the first row.
- **Move a tab** by dragging it onto another one, or with the keys below. Projects stays first.
- **Close a tab** with its `×`, with Ctrl+Alt+W, or click it with the middle button.
- **The action menu**, Alt+A, opens under the tab you are in; a right click on a tab shows that tab
  and opens the menu under it. It has a new terminal, code-server for a
  terminal's folder, lazygit, closing the tab, Projects and the preferences, each with its keys, so
  it reminds you of them. What the tab can't do is greyed out. In the menu, the last of those keys
  alone does it too, such as T for Alt+T, and so do Enter on a line and a click; any other key of
  Horda's closes the menu and does what it does elsewhere. Escape or Alt+A closes it.

### Keys

| Keys | Where | What they do |
|---|---|---|
| Alt+1 to Alt+9 | any tab | show the first to the ninth tab after Projects |
| Alt+0, Alt+Home | any tab | show Projects, with the focus in its search |
| Alt+Page Up, Alt+Page Down | any tab | show the tab before or after, up to the first or the last |
| Shift+Alt+Page Up, Shift+Alt+Page Down | a folder or a terminal | move the tab one place back or on; never before Projects |
| Ctrl+Alt+W | a folder or a terminal | closes the tab, as its `×` does |
| Ctrl+= or Ctrl++, Ctrl+- | any tab | zoom every code-server page and terminal in or out, as a browser does; Projects stays as it is |
| Ctrl+0 | any tab | zooms the pages and terminals back to 100 % |
| letters | Projects | go into the search, also while a button has the focus |
| Enter | the search | opens the first match, once all running VMs have answered |
| Tab, then Up and Down | the search | go to the matches, or to the recent folders, and through them; Enter opens one |
| Delete | a recent folder above the boxes | takes it off Recent, as its `×` does |
| Escape | Projects | empties the search and goes back to the boxes |
| Alt+T | a folder or a terminal | opens a terminal in the same VM and folder, right after the tab |
| Alt+I | a terminal | shows code-server on the folder the terminal started in |
| Alt+A | any tab | opens the action menu under the tab: what can be done there, each with its keys |
| Ctrl+Shift+C, Ctrl+Shift+V | a terminal | copy and paste |

Horda takes these keys and no others. Every other key goes to the page or the terminal in the tab,
so Ctrl+Tab, Ctrl+Page Up, Ctrl+Page Down and Ctrl+W belong to code-server or the shell, and so do
Alt with the arrows, a word back and on in a shell, and Shift+Alt with them, which shrink and
expand code-server's selection. Neither gets the ones above. Alt+0 to Alt+9 and Ctrl+0 go by the
key's place on the keyboard, not by what it types: on a French or Czech keyboard they need no
Shift. Ctrl+= and Ctrl+- go by what the key types, with Shift or without.

**Read an update before you run it.** Horda runs on the host and can reach every VM, so it is the one
program an attacker in a VM would like to change: `git fetch`, then
`git log -p HEAD..origin/master`, then `git merge`.

## Develop

```
sudo dnf install python3-pytest python3-mypy ruff mutter dbus-daemon openssh-server
bin/check
```

`bin/check` runs the tests, the type checker, the linter and the doc checks; CI runs the same. The
tests need no VM, no `virsh` and no screen: they open the real window on a headless GNOME compositor
and press real keys. Some log in with the real ssh, to an sshd that they start for themselves, with
keys of its own; it listens on this computer only.

To see Horda at work on a computer without a screen, such as a VM:

```
bin/testbed type=shop wait="web on tower" press=Enter wait=Outline shot=/tmp/editor.png
```

It takes this computer for the VM `web`, with your own folders and the code-server that runs here,
and saves a picture. `bin/testbed --help` has the other steps.

## License

MIT, see `LICENSE`. The terminal themes in `horda/alacritty-themes/` are alacritty-theme's, under
the Apache License 2.0 in the `LICENSE` beside them.
