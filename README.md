<img src="horda/ui/icon.svg" alt="Horda's icon: a horde of agents, each peeking out of a crate of its own" width="128">

# Horda

Horda is for programming in safe environments, above all with AI coding agents: code, build tools
and agents stay inside virtual machines, so a rogue build script or a misled agent can't reach the
rest of your computer. It opens your projects as tabs of one window, whichever VM they live in. A
tab shows a VM's code-server, a terminal or the VM's files, and every connection into a VM is ssh.
Horda owns the window, the list of projects and the connections; ssh, code-server and tmux do the
rest.

**Today** it shows your VMs and how busy the machines are that run them, starts a VM and shuts it
down, finds a folder in any running VM as you type, and opens it in that VM's code-server, in a
tab; a terminal in the same VM and folder goes next to it, in a tmux session that outlives a lost
connection and the window, and is a tab again when Horda starts. The folders you opened last come
first, also those in a VM that is off.

The window is Qt 6, and code-server's pages are drawn by Qt WebEngine, which is Chromium, the engine
VS Code is made for. The terminals are drawn by qtermwidget, LXQt's terminal widget, or, if you
turn it off in the preferences or it isn't there, by Horda's own, with pyte. The preferences pick
their font, and their colours among alacritty-theme's themes.

## Why yet another agentic IDE?

Horda isn't one. It has no editor, no agent chat and no diff viewer: the IDE is the code-server in
each VM, with the extensions installed there, the agents run in tmux there, and Horda puts them side
by side in one window. What it adds is what is around them: the VMs of all your boxes in one list,
buttons that start and shut down each one, a search for a folder in all of them at once, and a host
that none of them can reach. It is Python that runs from its checkout, with nothing built, so that
you, or an agent of yours, can read what runs before you run it.

Nor does it manage VMs. You create them, with whatever tool you like; Horda starts them, shuts them
down, and installs nothing of its own in them.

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

Linux on the boxes and in the VMs, and on your computer too, but for a trial of macOS there
([On a Mac](#on-a-mac)). There is no support for Windows.

**Your computer,** the host, where Horda runs: GNOME, Python 3.11 or newer, `ssh` and `fzf`; or a
Mac. No development tools and no agents; those live in the VMs.

**Each box,** which is a machine that has VMs. Your computer is one too if it has some: the box
`localhost`. A box needs:

- [Horda's Gateway](https://github.com/mvysny/horda-gateway), a script that is all that Horda
  reaches there. Its README says what it needs, how to set it up and who then has access;
- a network where no VM can pose as another. On libvirt's default one, a VM with root can take
  another VM's address, and with it that VM's tabs, so the Gateway refuses the VMs there and says
  why. Put libvirt's `clean-traffic` filter with a fixed IP on every VM of the network, as
  [virtui](https://github.com/mvysny/virtui)'s health check does, or allow such VMs in the Gateway's
  settings on the box. The filter lets only IPv4 and ARP through: no IPv6, and containers or nested
  VMs bridged inside the VM with MACs of their own lose their network. A VM keeps the address the
  filter gives it; another one set inside it is dropped. A VM bridged to your LAN is never safe from
  the LAN's other machines this way, and has to be allowed;
- virtui, running. It gives each VM the memory it needs and takes back what it doesn't; Horda starts
  and shuts down VMs, and leaves their memory to virtui.

**To add a box,** type its hostname at the bottom of Boxes, with a port after a colon if its sshd
isn't at 22, such as `localhost:8500` for the end of a tunnel. Horda shows the command that sets the
Gateway up there, with Horda's key in it, and the fingerprint of the key that the box answers with:
compare that with the one that the setup printed, or paste the printed one and Horda compares. From
then on Horda refuses a machine there that has another key. If you installed the box anew, forget it
and add it again.

Horda logs in with a key of its own. It reads neither `~/.ssh` nor ssh's agent, so what
`~/.ssh/config` says of a box, such as a jump host, doesn't count.

**Each VM:**

- an ssh server that lets its box in: put the key that the Gateway's setup printed into your user's
  `~/.ssh/authorized_keys` there. Only the box has to reach the VM. The VM's own key isn't checked,
  so a VM installed anew connects once it has the box's key again,
- [code-server](https://github.com/coder/code-server), running as a service of the user that the
  box logs in as, with the settings below,
- `tmux`, which every terminal runs in; from 3.9 on, the tabs show what an agent does,
- `curl`, which tells code-server to open a file whose path you click in a terminal; most systems
  have it,
- if you want their tabs, [lazygit](https://github.com/jesseduffield/lazygit) and
  [Claude Code](https://claude.com/claude-code), where the login shell finds them; and `git`, for
  the worktrees.

A VM doesn't need fzf: it only lists its folders, and Horda searches the lists of all VMs at once.

**code-server's settings** are in `~/.config/code-server/config.yaml` in the VM, which code-server
writes as it first starts. Horda reads the address and the password there and logs you in. Change
only the port, from 8080 to another such as 5000: many web apps want 8080 too, and whichever comes
second doesn't start. Then restart code-server, which ends what runs in its own terminals, but not
in Horda's:

```
sudo systemctl restart code-server@$USER
```

Leave the rest as code-server wrote it:

- `127.0.0.1`: no other VM and nothing on your network reaches code-server. Horda does, as the
  box's ssh ends inside the VM.
- `auth: password`: other users of your computer can reach the forwarded port too.
- `password`: a random one, so another in each VM but a clone. A VM that was taken over knows its
  own, and the same one could let it into the others: the forwarded ports of all VMs meet on your
  computer, where the page of one VM can send a password to the login page of another.
- `cert: false`: ssh encrypts already, and Horda refuses any other value.

A toast says so if the port is 8080, or if other machines may reach the address.

How many VMs, and what goes into which, is up to you: one per customer, per kind of work, or per
project. The less a VM holds, the less an accident in it can cost.

## Install

On your computer, from your distribution's own packages. On Fedora:

```
sudo dnf install python3-pyside6 qt6-qtwayland python3-pyyaml python3-pyte python3-jeepney qtermwidget openssh-clients fzf
```

On Ubuntu 26.04:

```
sudo apt install python3-pyside6.qtwebenginewidgets qt6-wayland qt6-svg-plugins python3-yaml python3-pyte python3-jeepney libqtermwidget6-2 openssh-client fzf
```

Choose Fedora if you can, and keep it up to date. A code tab's page is the VM's to write, and Qt
WebEngine's Chromium draws it on your computer, so Chromium's security fixes are part of what keeps
the VM out. Fedora brings them, in 2026 one to four and a half months after Chrome. Ubuntu doesn't:
its Qt WebEngine is in `universe`, and 26.04's hasn't changed since February, so it has none of
Chrome's fixes since 2026-01-20. A newer Ubuntu comes with a newer one and then keeps it as it is,
and no PPA has a newer one for 26.04. Horda runs on Ubuntu, and its tests pass there, but there
your computer is less out of a VM's reach.

Get a checkout of this repository. On Ubuntu, let Horda give its pages Chromium's whole sandbox:
Ubuntu's AppArmor refuses a program the user namespaces that the sandbox is made of, unless a
profile lets it, and without them a page that the VM wrote sees your files and your network as
Horda does, should it get past the rest. From the checkout:

```
sudo tee /etc/apparmor.d/horda >/dev/null <<EOF
abi <abi/4.0>,
include <tunables/global>
profile horda "$PWD/bin/horda" flags=(unconfined) {
  userns,
}
EOF
sudo apparmor_parser -r /etc/apparmor.d/horda
```

The profile confines nothing; it only lets the checkout's `bin/horda` make the namespaces, as
Ubuntu's own profile does for Chrome. It holds only when Horda starts as `bin/horda`, as below and
from GNOME, not as `python3 bin/horda`.

Start it:

```
bin/horda
```

At every start, Horda writes `~/.local/share/applications/local.Horda.desktop`, the desktop entry
through which GNOME shows Horda's icon. With it, Horda is also in GNOME's app grid, and can be pinned
to the dash. If you move the checkout, start `bin/horda` from its new place once, and on Ubuntu
make the profile again from there.

A line in the terminal that begins with `js:` is a warning or an error from a code tab's page, as a
browser's console shows them, and not from Horda. This one is nothing to worry about:

```
js: An iframe which has both allow-scripts and allow-same-origin for its sandbox attribute can escape its sandboxing.
```

It is about how code-server shows an extension's panel, such as Claude Code's chat: the panel isn't
closed off from the rest of code-server's page. Both are the same VM's, and the sandbox that keeps
the page away from your computer is another one, Chromium's own. Horda passes these lines on just
as the page wrote them, so what they say is the VM's word.

There is no config file. Horda remembers the boxes you add, the port on your computer and the
colour it gave each VM, how far the pages are zoomed, the terminals' theme and font, the folder of
this computer that Files showed last, and the folders you opened last, in
`~/.local/state/horda/state.json`. Beside it are Horda's own key, `id_ed25519`, and the keys of the
boxes that you accepted, `known_boxes`. Horda's key has no passphrase, so whoever reads that folder
gets into all of your VMs. To end that, take the key out of each box's list, as the Gateway's README
says. Which user a VM is logged in to is up to the Gateway's settings on its box.

### On a Mac

A trial, for now. Horda runs on macOS and reaches your Linux boxes and their VMs over ssh, as it
does from Linux; the boxes and the VMs need what they need above. Your Mac can't be a box
itself. At every push, CI checks on a Mac that Horda starts, that a terminal's program runs, that
the window opens and that a page is drawn (`tests_mac/`). Horda works on a Mac: its owner
has opened projects of a box in code-server and in terminals there, on macOS 27.3 in a VM. Some
of it isn't there yet:

- **Keys are a Mac's, and new:** ⌘ takes Alt's place, see [Keys](#keys), but ⌃Tab doesn't change
  the tabs, even when the preferences say it should. Option keeps typing
  characters and moving by a word. A terminal takes ⌘C for Ctrl+C, as Qt hands Horda ⌘ as
  Control, and the Control key with a letter not as a shell knows it.
- **The window draws its own frame:** dragging its edge doesn't resize it, and it has no traffic
  lights and no full screen.
- **A bell shows no notification,** a connection that died while the Mac slept is noticed only
  after ssh's 15 seconds, and the Dock calls Horda Python, with Python's icon.
- **Horda doesn't check that a page has Chromium's whole sandbox,** as it does on Linux; Qt's docs
  say that macOS's own sandbox holds a page's process there too.
- **The terminals are always Horda's own:** Homebrew has no qtermwidget.

What comes next is in [design/ideas/macos-host.md](design/ideas/macos-host.md).

Install [Homebrew](https://brew.sh), then PySide from it, which brings Qt, Qt WebEngine and the
Python that PySide is built for, and fzf. macOS has ssh already.

```
brew install pyside fzf
```

Keep them up to date with `brew upgrade`, for Chromium's security fixes, as on Linux: Homebrew had
Qt WebEngine 6.140.1 within five days of its release.

Homebrew has neither pyte nor PyYAML, so those two come from PyPI, which Horda doesn't use
elsewhere: no packager stands between their authors and you, as Fedora's do. Get a checkout of this
repository, and in it make a venv on PySide's Python, which `brew info pyside` names among its
dependencies, `python@3.15` in December 2026. The venv sees Homebrew's PySide:

```
"$(brew --prefix python@3.15)/bin/python3.15" -m venv --system-site-packages .venv
.venv/bin/pip install pyte==0.8.2 pyyaml==6.0.5
```

Start Horda from Terminal, which gives it Homebrew's `PATH` and with it fzf, and through the venv's
Python: `bin/horda` alone would run macOS's own, which has no PySide.

```
.venv/bin/python bin/horda
```

Should `brew upgrade` move PySide to a newer Python, make the venv anew on that one.

## Use

- **Type** to find a folder in any running VM. It matches the way fzf's Alt+C does: `wshop` finds
  `work/shop`, also through a link to a folder. The recent folders that match come first, under
  Recent, those in a running VM before those in one that is off. The other matches follow, projects
  first: folders with `.git` or a build tool's file, such as `pom.xml`, `build.gradle` or
  `pyproject.toml`. The folders inside a project are left out, and so are hidden folders and
  `node_modules`. Click a match to open it, or use the keys below.
- **Projects and Boxes**, the two parts of the first tab, side by side; in a window narrower than
  about 1100 pixels, Boxes is below Projects. Projects has the search, and the matches show there;
  Boxes has the boxes and their VMs.
- **Recent:** the last 20 folders you opened, under the search, newest first. A folder in a VM that
  is off opens all the same: its tab starts the VM, says that it boots, and shows code-server, or
  the terminal, once the VM answers. A folder that is gone, or whose VM or box is, is left out. Its `×`, or Delete,
  takes a folder off the list at once; it is back the next time you open it.
- **What a project opens with** is its IDE, or a terminal or Claude Code alone if the preferences
  say so, for when you want to chat right away, or an IDE that starts compiling is in the way. A
  worktree opens with the same. A project that has tabs already shows its first one.
- **Preferences**, the button at the bottom of Projects, or Alt+T and then `,`: what a project opens
  with; whether Ctrl+Tab changes the tabs in place of Alt with the arrows; whether a bell shows a
  desktop notification, and a critical one; and whether Chromium draws code-server's pages with the
  GPU, from Horda's next start, should a page glitch or the GPU's memory fill up. Escape closes them.
- **A link** in code-server opens in your normal browser, also one in an extension's panel, such as
  Claude Code's chat. A link to an app that runs in the VM, such as the `localhost:8080` that a web
  app opens as it starts, opens there too, at a port of Horda's that leads to the app: between
  10000 and 19999, the same one each time, and open to the other users of your computer, as with
  `ssh -L`. A folder that code-server opens in a new window, such as a worktree's, opens in a tab of
  its own group. A download is refused: copy the
  file with Files.
- **A web address in a terminal** opens in your normal browser with Shift and a click, as in
  Alacritty: with Shift held, the one under the pointer is underlined and the pointer becomes a
  hand. Only `http` and `https`; a full stop or a bracket after it stays out. One at the VM's
  `localhost`, such as the `http://localhost:5173/` that a web app's server prints, opens at a port
  of Horda's that leads to the app, as a link from code-server does. Shift and a drag still select.
- **A link that a program puts behind its text,** such as Claude Code's `PR #11`, is underlined
  under the pointer without Shift. A click on it opens nothing yet: a popup spells its address
  out, and its Open button opens it. An address with anything funny in it, such as a user name
  before its host or characters that turn text around, opens not at all; the popup says why. With
  Shift, a link whose text is its very address opens at once.
- **A file's path in a terminal,** such as that of a picture Claude Code made, opens in the IDE tab
  of the terminal's group with Shift and a click, and Horda shows that tab. The path starts at `/`
  or `~/`, and the file can be anywhere in the VM; or it is relative, such as `src/app.py` or
  `README.md`, to the folder that the terminal is in now or to the project's. With `:42` after it,
  the editor goes to that line.
- **A rectangle in a terminal** is selected with Ctrl+Shift and a drag, as Ctrl and a drag do in
  GNOME Terminal and Alacritty. What it copies leaves out the indent that its lines share, the
  spaces at their ends and the blank lines above and below them, so that indented code copies as
  it was written.
- **A VM's state** is the icon in front of it: a green ▶ while it runs, a grey ■ while it is off,
  and its name dimmed, a grey ⏸ while it is paused or shutting down.
- **Start** a VM with the Start in its row. Its folders can be found as soon as it answers.
- **A terminal in a VM's home folder,** for looking after the VM, such as updating it: Terminal in
  its row, which also starts a VM that is off: the terminal says that it boots, and is there once
  the VM answers. It opens in the VM's own group, after the projects.
- **Shut a VM down** with Shut down: its system is asked to shut down, as by its power button,
  and a spinner turns until the VM is off. A VM that ignores the
  request goes on running; Shut down asks again.
- **A colour** per VM is the band around each group of its tabs, and the group whose tab is
  shown has its band a little deeper in it, so a glance says in which VM a tab is and which
  project is shown. In Projects, each folder names its VM on a pill of that colour. A new
  VM gets the colour that the fewest others have; the dot in front of its name changes it or takes
  it away.
- **The title bar fades** while another window has the focus, as other apps' do on GNOME.
- **Add a box** at the bottom of Boxes. Forget, in the `⋮` menu next to a box, only makes
  Horda forget it and its key: the box still lets Horda in, until you take Horda's key out of its
  list.
- **The tabs** are in the title bar, after Horda's name, in groups: a folder's, its label first,
  such as `shop`; then its code-server, `IDE`, and its terminals, each with the title its program
  set, such as `✳ Claude Code`; lazygit's shows a branch, and Claude Code's an asterisk. A new tab
  comes right after the one you opened it from. A terminal stays in the group it was opened in,
  wherever its shell goes. The groups come in the
  order you opened them, and a worktree's right after its project's, labelled with both names. Each
  VM's own terminals, in its home folder, come last, in a group with the VM's name. The first nine
  tabs after Projects show the digit that Alt takes to them, as `1:`. The tooltip names the VM and
  the whole folder. The groups wrap onto more rows when they don't fit, so every tab stays in sight;
  the window's buttons stay beside the first row. A click on a group's label shows its first tab,
  and again its next.
- **Once Horda starts again,** every terminal in a running VM has its tab again, and the projects
  they were opened in their `IDE` too, which loads once you look at it. A project that had only its
  `IDE` open is in Recent.
- **Close a tab** with its `×`, with Ctrl+Alt+W, or click it with the middle button; a whole
  group with Close Project in the action menu. The tab before it in its project is shown then, or
  the one after it if it was the first; another project's only once its own has no tab left.
- **A bell** on a terminal's tab, after its title, says that a program there rang the terminal's
  bell, as Claude Code does when it waits for you, once it is told to: put
  `"preferredNotifChannel": "terminal_bell"` into the VM's `~/.claude/settings.json`, or pick it in
  Claude Code's `/config`. The bell stays until you look at the tab: until it is shown while
  Horda's window has the focus. One rung while Horda was closed shows once it starts again; one
  rung early in a suspend is lost. While another app has the focus, a desktop notification tells of
  it too, one for each tab, titled as the tab is; they go once Horda has the focus again,
  and a click on one shows its tab. GNOME holds a notification back while a full-screen app, such
  as a video, is in front, until it leaves full screen; the preferences can make it a critical one,
  which GNOME shows over the video, and through Do Not Disturb.
- **Working, waiting or done:** an icon after a terminal's title says what its program says it
  does, as Claude Code, OpenCode and Codex do with the Program Status Protocol, OSC 7501; its
  tooltip says it too, and what for. Done stays until you look at the tab, as the bell does. This
  needs tmux 3.9 or later in the VM, which passes it on; with an older one, a toast says so once.
- **lazygit and Claude Code** open from the action menu, with G and C, in the folder of the tab you
  are in, each in a tab of its own, another with each C; the VM's login shell has to find them, as
  `~/.local/bin` is for Ubuntu's. Claude Code starts as it is, with the VM's own settings, and a
  terminal where you start it by hand gets its icon too, with tmux 3.9.
- **A git worktree,** so that an agent works on a branch of its own, beside you or another agent:
  Open Worktree, W in the action menu, lists those of the project you are in. Type a name, or a
  part of it: Enter opens the first match in a group of its own, as a project, or makes a new
  worktree if none matches, from the commit that your tab's folder is at; with Down you get to the
  new one also past a match. From there, C, T, G and F open in the worktree.
  They are where Claude Code has its own, in the project's `.claude/worktrees/`, on a branch such as
  `worktree-fix`, so `claude --worktree fix` finds it too, and one that Claude Code made is in the
  list. Put `.claude/worktrees/` into the project's `.gitignore`, or git shows them as untracked.
- **Delete Worktree,** D in the action menu, closes all of a worktree's tabs and deletes it. It asks
  first, and says which files aren't committed, whether all is merged into what the project has
  checked out, and what still runs. Files that git ignores go too. The branch goes if it is merged,
  and else stays: W with the same name takes it up again. Close a worktree's last tab, and Horda
  asks the same by itself; Enter keeps it.
- **Files**, F in the action menu, copies files between this computer and a VM, as Krusader or
  Midnight Commander does: the VM on the left, this computer on the right, in the folder of the tab
  you are in, or in the VM's home folder from its row in Projects. F5 copies to the other pane what
  is marked, or else what the cursor is on, F6 moves it, and F8 deletes it for good, once you said
  yes. F3 shows a file's text; Horda opens no file. The `⇄` turns the right pane to the VM
  too, and the VM then copies by itself. Files dropped on the VM's pane from another app are copied
  there. Links stay behind on the way to or from this computer, and no file from a VM is executable
  here. To copy from one VM to another, copy to this computer first.
- **The action menu**, Alt+T, opens under the tab you are in; a right click on a tab shows that tab
  and opens the menu under it. Its keys open each kind of tab: T a terminal, in the folder of the
  tab you are in, I the code-server of a terminal's project, G lazygit, C Claude Code, F Files and
  W a worktree. It also closes the tab or its project, deletes a worktree, goes to Projects and
  opens the preferences, each with its keys, so it reminds you of them. What the tab can't do is
  greyed out. In the menu, the last of an action's keys alone does it, with Alt held or without, so
  Alt+T twice opens a terminal, and so do Enter on a line and a click; closing the tab takes all of
  Ctrl+Alt+W, as W alone is the worktree. Any other key of Horda's closes the menu and does what it
  does elsewhere. Escape closes it.

### Keys

| Keys | Where | What they do |
|---|---|---|
| Alt+1 to Alt+9 | any tab | show the tab that shows the digit, the first to the ninth after Projects |
| Alt+0, Alt+Home | any tab | show Projects, with the focus in its search |
| Alt+Left, Alt+Right | any tab | show the tab before or after, up to the first or the last; Ctrl+Shift+Tab and Ctrl+Tab if the preferences say so |
| Ctrl+Alt+W | a folder | closes the tab, as its `×` does |
| Ctrl+= or Ctrl++, Ctrl+- | any tab | zoom every code-server page in or out, as a browser does; Projects stays as it is |
| Ctrl+0 | any tab | zooms the pages back to 100 % |
| letters | Projects | go into the search, also while a button has the focus |
| Enter | the search | opens the first match, once all running VMs have answered |
| Tab, then Up and Down | the search | go to the matches, or to the recent folders, and through them; Enter opens one |
| Delete | a recent folder | takes it off Recent, as its `×` does |
| Alt+T, then T | a folder or a VM in Projects | opens a terminal in that folder, or in the VM's home folder, in its group |
| Alt+T, then I or C | a folder in Projects | opens its code-server, or Claude Code in it, and nothing else of it |
| Escape | Projects | empties the search and goes back to the recent folders |
| Tab, Enter, Backspace | Files | go to the other pane, into the folder or to the file's text, and to the folder above |
| Insert, Space, Shift+Up, Shift+Down | Files | mark the file, or take the mark away, and go on; Ctrl+A marks all, and Escape none |
| F2, F3, F5, F6, F7, F8 | Files | rename, view, copy, move, make a folder, delete |
| Alt+., Ctrl+R | Files | hide or show the hidden files; list both folders again |
| Alt+T | any tab | opens the action menu under the tab: what can be done there, each with its key, such as T for a terminal and I for code-server |

Horda takes these keys and no others. Every other key goes to the page in the tab, so Ctrl+Tab,
which flips back to the editor used before, Ctrl+Page Up, Ctrl+Page Down and Ctrl+W belong to
code-server, and so does Shift+Alt with the arrows, which shrinks and expands its selection.
Neither gets the ones above. The preferences can give Ctrl+Tab to changing the tabs, in place of
Alt with the arrows, which then go to the page. Alt+0 to Alt+9 and Ctrl+0 go by the
key's place on the keyboard, not by what it types: on a French or Czech keyboard they need no
Shift. Ctrl+= and Ctrl+- go by what the key types, with Shift or without.

On a Mac, Horda's own keys are a Mac's, as Safari's and Terminal's are; the others are as above,
with ⌘ for Ctrl:

| | Linux | Mac |
|---|---|---|
| The tab of a digit, Projects | Alt+1 to Alt+9, Alt+0 or Alt+Home | ⌘1 to ⌘9, ⌘0 |
| The tab before or after | Alt+Left, Alt+Right | ⌘⇧[, ⌘⇧] |
| The same, if the preferences say so | Ctrl+Shift+Tab, Ctrl+Tab | ⌃⇧Tab, ⌃Tab: not yet |
| The action menu | Alt+T | ⌥⌘T |
| Close the tab | Ctrl+Alt+W | ⌥⌘W |
| Zoom back to 100 % | Ctrl+0 | ⌘- or ⌘= up to it, as ⌘0 is Projects |

The digits and the brackets go by the key's place there too, so on a German keyboard, where Option
types `[`, ⌘⇧ and the key beside P still show the tab before.

**Read an update before you run it,** or have an agent read it. Horda runs on the host and can
reach every VM, so it is the one program an attacker in a VM would like to change: `git fetch`,
then `git log -p HEAD..origin/master`, then `git merge`.

## Develop

On Fedora Workstation 45 or later, or Ubuntu 26.04, with the packages of "Install" and these:

```
sudo dnf install python3-pytest python3-mypy ruff python3-gobject mutter dbus-daemon openssh-server tmux fish curl
sudo apt install python3-pytest mypy python3-gi mutter dbus-daemon openssh-server tmux fish curl
```

Then, the first line once in each checkout, as the tests run the real Gateway:

```
git submodule update --init
tests/check
```

`tests/check` runs the tests, the type checker, the linter and the doc checks; CI runs the same, on
Fedora and on Ubuntu. Ubuntu has no ruff, so there it skips the linter, which CI's Fedora runs. The
tests need no VM, no `virsh` and no screen: they open the real window on a headless GNOME compositor
and press real keys. Some log in with the real ssh, to an sshd that they start for themselves, with
keys of its own; it listens on this computer only. They leave your own tmux alone: their servers
have folders of their own.

To see Horda at work on a computer without a screen, such as a VM:

```
tests/testbed type=shop wait="web on tower" press=Enter wait=Outline shot=/tmp/editor.png
```

It takes this computer for the VM `web`, with your own folders and the code-server that runs here,
and saves a picture. `tests/testbed --help` has the other steps.

## License

MIT, see `LICENSE`. The terminal themes in `horda/alacritty-themes/` are alacritty-theme's, under
the Apache License 2.0 in the `LICENSE` beside them.
