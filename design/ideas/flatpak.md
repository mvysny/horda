# Horda as a Flatpak

A second way to install Horda, beside the checkout: one package with Qt, Qt WebEngine and the rest
inside, on any distribution, and a Horda that reaches less of the computer it runs on. Nothing is
built yet: what follows is from docs, manifests and Horda's code, 2026-12-22, but for what says
otherwise.

## Decided (owner, 2026-12-22)

- **VMs on this computer cost the isolation, and that is accepted.** Whoever controls the system's
  libvirt is as good as root there, as a VM can be given any of the host's disks. No way of
  packaging changes that. With boxes reached over ssh alone, the isolation is real.
- **A build is acceptable where the manifest names its sources by hash:** Horda is open source, and
  the user can check out the commit that the manifest names and read it. What that proves and what
  it doesn't is under "What the hash proves".
- **Horda then ships Chromium's fixes itself,** as Orca does with Electron's, and
  `electron-app.md` would too. That is accepted; what differs is under "Chromium is ours to ship".

## What it would give

- **Less within reach of a page that breaks out.** Chromium's browser side, its network service and
  the GPU's work run in Horda's own process (`R_qt_webengine_sandbox`). A page that gets there has
  all of the user's files today; in a Flatpak, only what the manifest shares. It still has Horda's
  connections, so the boxes and the VMs are no safer than before.
- **Ubuntu gets a page engine with fixes:** Flathub's Qt WebEngine is 6.11.3, with Chrome's up to
  2026-10-15, where 26.04's own stops at 2026-01-20 (`R_qt_webengine_updates`).
- **No AppArmor profile to set up on Ubuntu:** to verify. Flatpak's own bubblewrap makes the
  namespaces, not Horda.
- **One install for every distribution,** where the README has a list of packages for each.

## What the sandbox can hold

- **Files:** Horda's state, cache and the pages' profile go into the app's own folder,
  `~/.var/app/<id>/`, as Flatpak points the XDG folders there. Files, the tab, needs a real folder
  of the user's to copy to and from, such as `~/Downloads`: `Q_files`.
- **ssh:** OpenSSH's client is in the freedesktop runtime. Not all of `~/.ssh`, as virt-manager's
  Flatpak shares it, but `config` and `known_hosts`, read-only, and the agent's socket: a Horda
  that was taken over could use the keys while it runs, not carry them off. It asks that the keys
  are in the agent. Horda never writes `known_hosts`: a box's key is accepted by hand, in a terminal
  outside the Flatpak (`D_vm_keys`). To look out for:
  - a config that `Include`s other files, or whose `ProxyCommand`, `IdentityAgent` or `Match exec`
    names something outside the sandbox;
  - a single file is shared as it was at the start: one replaced by a rename, as `ssh-keygen -R`
    does, may stay the old one until Horda starts again.
- **Network:** all or nothing. Flatpak has no "localhost only", and ssh has to reach the boxes, so
  Horda gets the network. Horda could keep its *pages* to the port of their own code-server; that
  would hold a page that behaves, not an engine that was taken over, and doesn't need a Flatpak.
- **D-Bus:** notifications on the session bus, logind's `PrepareForSleep` on the system bus. Links
  go through the desktop's portal.

## The page's sandbox

Inside a Flatpak a program can't make user namespaces, so Chromium as Qt ships it has seccomp's
filters alone there, as on Ubuntu without the profile. Flathub's `io.qt.qtwebengine.BaseApp` patches
Chromium to start its zygote through Flatpak's portal, in a sandbox without the app's permissions,
so without its network and files; `io.qt.PySide.BaseApp` is PySide6 on top of it. Another PySide
app, Amberfader, reports that this works, with 6.11.2, and what it had to change:

- `QTWEBENGINEPROCESS_PATH` has to name the BaseApp's `QtWebEngineProcess`, as Python is the browser
  process.
- The zygote isn't a child of the app.
- Every process has Flatpak's own seccomp filter, so `Seccomp: 2` alone proves nothing; a page's
  process has more `Seccomp_filters` than the app's. `horda/sandbox.py` checks for `Seccomp: 2`, so
  it would pass a page that has no filters of its own.

## VMs on this computer

Horda runs `virsh` here through `sh`, so the bundle needs libvirt's client, built from source, and
the socket in `/run/libvirt`, as virt-manager's Flatpak has both. Without `virsh`, `boxes.has_virsh`
leaves this computer out, and boxes over ssh work as ever.

`Q_local_vms`: shared by default, or only once the user allows it with `flatpak override`? By
default, the most common setup works at once, and the Flatpak isolates nobody. Leaning to the
override: the README can then say what it costs, at the moment it is paid.

## What the hash proves

- The manifest pins Horda by its commit, and every other source by a hash. Anybody can read exactly
  that, and an update of the manifest is a diff.
- It doesn't prove that the package was built from it: that is the builder's word, unless the user
  builds it too. For Horda's own part there is a check without a build: its Python is installed as
  source, so the installed files can be compared with the commit's. Qt, qtermwidget and fzf are
  binaries, as they are from Fedora, but with another builder to trust.
- **An update can run before it is read,** as a software centre may install it by itself.
  `flatpak mask` holds an app's updates back, and the README would have to say so.
- Building it from the checkout keeps today's order, read and then run, and is how the first
  experiment goes anyway.
- The promise "Reviewable before it runs" says "from its checkout, on Fedora's packages alone, with
  no build step". It would have to say that this is the main way, and what the Flatpak keeps of it;
  `D_reviewable` too. The pure Python packages, pyte, wcwidth and jeepney, and PyYAML would come
  from their release archives by hash, against "nothing from PyPI" in letter if not in spirit.

## Chromium is ours to ship

A BaseApp is copied in when Horda is built, so a fix reaches the user only after Qt's release, both
BaseApps' updates and a new build of Horda. Orca and any Electron app have the same duty, but not
the same supply: Electron releases every few days and is a few majors behind Chrome
(`electron-app.md`); Qt's patch releases were 18 to 104 days apart in 2026. After Qt, Flathub's Qt
WebEngine took:

| Qt WebEngine | Qt | Flathub's BaseApp | Fedora 44 |
|---|---|---|---|
| 6.11.2 | 2026-08-18 | 28 days | 15 days |
| 6.11.3 | 2026-10-26 | 6 days | 47 days |

On 2026-12-22 it had no 6.140 yet, which Fedora 45 has. Two pull requests with fixes were open: one
syncs to Qt's Chromium 140 branch, and one brings back a fix for CVE-2026-125350, which Google says
is exploited in the wild. So Fedora's packages are ahead today, and Flathub's far ahead of Ubuntu's.
The README's advice to choose Fedora stays.

`Q_rebuilds`: what tells that a BaseApp moved, and builds Horda anew? A scheduled CI job could;
nobody looking for weeks is what would hurt.

## Where to hand it out

- **Flathub** has rules on AI since 2026-05, as they stand on 2026-12-22: AI-written code has to be
  disclosed, with which parts and how much, and the reviewers decide; the manifest must hold nothing
  that AI wrote or helped to write; and no agent may open the pull request or write in it. Horda is
  mostly written by agents, so it may be refused, and **the owner would have to write the manifest
  by hand**. This file therefore says what the manifest needs, and holds no draft of one.
- **A repository of our own,** such as on GitHub Pages: no such rules, and signed with a key of
  ours, but the user adds it by hand, and software centres don't list it. The runtime still comes
  from Flathub.
- **Built from the checkout** by the user: nothing to host, but no easier than the packages.

`Q_hand_out`: which one? It decides who may write the manifest, so it comes before the first one
that is meant to last; an experiment's is thrown away.

## What changes in Horda

- `horda/sandbox.py`: tell a page's own filters from Flatpak's, and see that its namespaces are its
  own.
- `horda/unique.py`: its socket and lock lie in the runtime folder, which each start of a Flatpak
  has for itself; what they share is `app/<id>` below it. Else a second start is a second Horda.
- `horda/desktop_entry.py`: writes nothing; the package brings the entry and the icon. The app id is
  then a real one, such as `io.github.mvysny.Horda`, not `local.Horda`.
- `ssh.advice_for_box` and its like: the commands they give are for a terminal outside the sandbox,
  which they are already; a key that isn't in the agent needs a word of its own.
- The bundle: qtermwidget, fzf, pyte, wcwidth, jeepney and PyYAML; Python, OpenSSH and Qt are there.
- Terminals run ssh alone, so nothing needs a shell on the host, and the permission to start
  programs there, `org.freedesktop.Flatpak`, stays out: it would undo the sandbox.

## First step: an experiment, thrown away afterwards

Built with `flatpak-builder` from the checkout, in a VM of `bin/vms`, on Fedora and on Ubuntu, with
boxes over ssh only, on `io.qt.PySide.BaseApp` 6.11. It answers:

1. Does a code tab's page have namespaces of its own and its own seccomp filters, on Ubuntu without
   an AppArmor profile too?
2. Does ssh reach a box, and a VM through it, with only `config`, `known_hosts` and the agent?
3. Does a page draw with the GPU, and does qtermwidget load from the bundle through ctypes?

If 1 fails, the idea is off: the page's sandbox is worth more than the one around Horda. If 2 fails,
the question is whether sharing `~/.ssh` whole, keys and all, is still worth it.

## Open questions

- `Q_local_vms`, `Q_rebuilds`, `Q_hand_out`: above.
- `Q_files`: which folders does Files get? `~/Downloads` alone is the narrowest that is of use; the
  user can add others with `flatpak override`. The pane has to say why the home looks empty.
- `Q_x11`: Wayland alone, or X11 as a fallback, which lets a program watch the other X11 windows?

## Sources (2026-12-22)

- Permissions: docs.flatpak.org, "Sandbox Permissions Reference" and the command reference's
  `--sandbox`.
- The sandbox patch: github.com/flathub/io.qt.qtwebengine.BaseApp, branch 6.11,
  `patches/chromium-flatpak-add-initial-sandbox-support.patch`. Its updates: pull requests 407, 409,
  413 and 414; PySide's: 45 and 47 in flathub/io.qt.PySide.BaseApp.
- Amberfader's spike: github.com/L-K-M/Amberfader, pull request 40, its author's report.
- virt-manager's manifest: github.com/flathub/org.virt_manager.virt-manager.
- OpenSSH in the runtime: gitlab.com/freedesktop-sdk/freedesktop-sdk, `elements/platform.bst`,
  master.
- Flathub's rules: docs.flathub.org/docs/for-app-authors/requirements, "Generative AI policy".
