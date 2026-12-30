# Horda as a Flatpak

How Horda is installed (owner, 2026-12-25): one package with Qt, Qt WebEngine and the rest inside, on
any distribution, and a Horda that reaches less of the client machine. The checkout is for
developing it, which `DEVELOPING.md` is about. 0.1 came out on 2026-12-26. What is left is
what "Left to do" lists; then this file graduates.

## Decided (owner, 2026-12-22)

- **VMs on the client machine cost the isolation, and that is accepted.** Whoever controls the
  system's libvirt is as good as root there, as a VM can be given any of the host's disks. No way of
  packaging changes that. With hosts reached over ssh alone, the isolation is real.
- **A build is acceptable where the manifest names its sources by hash:** Horda is open source, and
  the user can check out the commit that the manifest names and read it. What that proves and what
  it doesn't is under "What the hash proves".
- **Horda then ships Chromium's fixes itself,** as Orca does with Electron's, and
  `electron-app.md` would too. That is accepted; what differs is under "Chromium is ours to ship".
- **Handed out by ourselves, to begin with,** not on Flathub: as one file on each of GitHub's
  releases. So no rule of Flathub's keeps an agent from writing the manifest; see "Where to hand it
  out".

## What it would give

- **Less within reach of a page that breaks out.** Chromium's browser side, its network service and
  the GPU's work run in Horda's own process (`R_qt_webengine_sandbox`). A page that gets there has
  all of the user's files today; in a Flatpak, only what the manifest shares. It still has Horda's
  connections, so the hosts and the VMs are no safer than before.
- **Ubuntu gets a page engine with fixes:** Flathub's Qt WebEngine is 6.11.3, with Chrome's up to
  2026-10-15, where 26.04's own stops at 2026-01-20 (`R_qt_webengine_updates`).
- **No AppArmor profile to set up on Ubuntu:** verified. Flatpak's own bubblewrap makes the
  namespaces, not Horda.
- **One install for every distribution,** where a checkout needs a list of packages for each.

## What the sandbox can hold

- **Files:** Horda's state, cache and the pages' profile go into the app's own folder,
  `~/.var/app/<id>/`, as Flatpak points the XDG folders there. Files, the tab, needs a real folder
  of the user's to copy to and from: `~/Downloads`, to read and to write (owner, 2026-12-23). The user
  can add others with `flatpak override`. In the home folder, which looks empty, the pane says which
  folders the Flatpak sees (`horda.flatpak.hides`).
- **ssh:** OpenSSH's client is in the freedesktop runtime. Nothing of `~/.ssh` and no agent, as Horda
  has a key of its own and keeps the hosts' keys itself, both in the app's own folder
  (`D_own_key`).
- **Network:** all or nothing. Flatpak has no "localhost only", and ssh has to reach the hosts, so
  Horda gets the network. Horda could keep its *pages* to the port of their own code-server; that
  would hold a page that behaves, not an engine that was taken over, and doesn't need a Flatpak.
- **The screen:** Wayland alone, without X11 as a fallback (owner, 2026-12-23), as X11 lets a program
  watch the other X11 windows and type into them. In a session on X11 Horda doesn't start.
- **D-Bus:** notifications on the session bus, logind's `PrepareForSleep` on the system bus. Links
  go through the desktop's portal.
- **Nothing that KDE's runtime adds** (owner, 2026-12-26): `kdeglobals` and three names on the session
  bus, for KDE's look and its menu bar, which `flatpak build-finish` copies into every app on it.
  `--no-inherit-permissions` refuses them, and any that the runtime adds later. The smoke test passed
  without them on Fedora, on a headless GNOME; not tried on KDE.

## The page's sandbox

Inside a Flatpak a program can't make user namespaces, so Chromium as Qt ships it has seccomp's
filters alone there, as on Ubuntu without the profile. Flathub's `io.qt.qtwebengine.BaseApp` patches
Chromium to start its zygote through Flatpak's portal, in a sandbox without the app's files;
`io.qt.PySide.BaseApp` is PySide6 on top of it. Another PySide app, Amberfader, does it so.

What a page's process then has, in Horda's own code tab, the same on both VMs, as `/proc` says:

| | In the Flatpak | From a checkout, where the sandbox is whole |
|---|---|---|
| Files | the runtime and the app, an empty home, no `~/.ssh` | an empty folder |
| Processes | a PID namespace of its own | the same |
| Seccomp | Chromium's filters, on top of Flatpak's | Chromium's |
| Network | **the host's namespace** | one of its own |
| User namespace | Horda's, with no capabilities in it | one of its own |

- **The network is a gap in Flathub's patch, not in Flatpak.** `flatpak-spawn --sandbox` keeps the
  app's network, and only with `--no-network` is there a namespace of its own; the patch never sets
  that flag of the portal's `Spawn`. With the flag added, by a shim preloaded in the trial (flags
  100 became 108), the page had a network namespace with `lo` alone, and still loaded, on both VMs.
- **`chrome://sandbox` doesn't show it:** it says "Network namespaces: Yes" and "You are adequately
  sandboxed", as the patch sets that by hand for any Flatpak. Horda's own look into `/proc` found
  it, and its toast says so.
- **Chromium's filters still keep the page off the network:** `socket(AF_INET)`, called in the
  page's process with gdb, gave EPERM, and in the zygote, which lacks those filters, a socket. So
  what is missing is the second barrier, behind which a page without its filters would be.
- The shared user namespace comes with the portal's way of showing the page's PID to the app
  (likely, not looked up).

The place for the flag is Flathub's patch. It is reported there since 2026-12-26,
github.com/flathub/io.qt.qtwebengine.BaseApp/issues/415, and Horda's own report is
github.com/mvysny/horda/issues/32, with a script that shows the gap without Horda. KDE's runtime,
which has Qt WebEngine from Qt 6.12 on in place of the BaseApp, has the same patch without the flag
(branch `qt6.12` at a13736a, read, not tried). The patch comes from Flathub's Chromium browser,
`org.chromium.Chromium`, which has the gap too: seen in its 159.0.8154.112 on 2026-12-28, and the
flag, added by a shim, closed it there as well; reported the same day,
github.com/flathub/org.chromium.Chromium/issues/658. Both patches have the flag since 2026-12-30;
what Horda does once Flathub has built it is in `waiting/page-network-namespace.md`. Until then, the
Flatpak's page has one barrier fewer than from a checkout on Fedora, or on Ubuntu with the profile,
and more of them than on Ubuntu without it. A shim of ours, or a Chromium built by us, would be too
much to keep up.

## VMs on the client machine

The client machine is the host `localhost`, over ssh (owner, 2026-12-23), so nothing of libvirt is in
the bundle. An ordinary login there would bypass the sandbox altogether, so it goes through the
Gateway, which does five things and no more: `tests/gateway/README.md`. Neither `~/.ssh` nor the agent is
shared, as Horda has a key of its own.

## What the hash proves

- A release is a tag, which names a commit: Horda, and the manifest beside it, which names every
  other source by a hash. Anybody can read exactly that, and an update is a diff.
- It doesn't prove that the package was built from it: that is the builder's word, unless the user
  builds it too. For Horda's own part there is a check without a build: its Python is installed as
  source, so the installed files can be compared with the commit's. Qt, qtermwidget and fzf are
  binaries there, as they are from Fedora, but with another builder to trust.
- **An update can run before it is read,** as a software centre may install it by itself.
  `flatpak mask` holds an app's updates back. The one file on a release doesn't update by itself.
- Building it from the checkout keeps today's order, read and then run.
- The promise "Reviewable before it runs" and `D_reviewable` allow such a build (owner, 2026-12-23).
  The Flatpak is then the way to use Horda, and the checkout the way to develop it, in a VM; both
  stay supported. The pure Python packages, jeepney
  and PyYAML, come from their release archives by hash, against "nothing from PyPI" in letter if not
  in spirit. fzf is built from its source, with each of its Go modules by hash.

## Chromium is ours to ship

A BaseApp is copied in when Horda is built, so a fix reaches the user only after Qt's release or its
branch, the update of Flathub's `io.qt.qtwebengine.BaseApp` and a new build of Horda. PySide's
BaseApp, which Horda is built on, has a copy of that one too, but of the day it was built: on
2026-12-25 it was still that of 2026-11-02, without the fixes that Flathub had published on
2026-12-22. So `build.sh` lays the newest engine over it, the manifest's `page-engine`; both are Qt
6.11.3, and the same files. Orca and any Electron app have the same duty, but not
the same supply: Electron releases every few days and is a few majors behind Chrome
(`electron-app.md`); Qt's patch releases were 18 to 104 days apart in 2026. After Qt, Flathub's Qt
WebEngine took:

| Qt WebEngine | Qt | Flathub's BaseApp | Fedora 44 |
|---|---|---|---|
| 6.11.2 | 2026-08-18 | 28 days | 15 days |
| 6.11.3 | 2026-10-26 | 6 days | 47 days |

It has no 6.140, which Fedora 45 has, but on 2026-12-22 it took over the fixes of Qt's Chromium 140
branch, among them CVE-2026-125350, which Google says is exploited in the wild (its pull request
414). The engine doesn't say so of itself: with these fixes and without, it names Chromium
140.0.7339.264 and fixes up to Chrome 155.0.8059.85. To see which one a package has, compare the
hash of its `libQt6WebEngineCore.so.6` with the BaseApp's, as was done on 2026-12-25: `build.sh`'s
had Flathub's of 2026-12-22, and a page loaded in it, in the sandbox that "The page's sandbox" has.

The owner looks every two weeks whether Horda or anything in the bundle has something newer, and
makes a release if so (owner, 2026-12-23), so no job watches the BaseApps. `flatpak/newer.py` says
what is newer. `build.sh` updates the BaseApps and builds Horda anew, also when nothing of Horda's
changed; the other versions are pinned in the manifest and in `fzf-modules.json`, and are
raised there by hand. That adds up to two
weeks to the table above.

## Where to hand it out

- **Flathub** has rules on AI since 2026-05, as they stand on 2026-12-22: AI-written code has to be
  disclosed, with which parts and how much, and the reviewers decide; the manifest must hold nothing
  that AI wrote or helped to write; and no agent may open the pull request or write in it. Horda is
  mostly written by agents, so it may be refused, and **the owner would have to write the manifest
  by hand**.
- **A repository of our own,** such as on GitHub Pages: no such rules, and signed with a key of
  ours, but the user adds it by hand, and software centres don't list it. The runtime still comes
  from Flathub.
- **What GitHub allows** (its docs, 2026-12-23): a release's files may be up to 2 GiB each, with no
  limit on a release's size or on the bandwidth, and its docs name releases as the way to hand out
  large binaries. A Pages site may be 1 GB, with a soft limit of 100 GB of traffic a month, some 500
  downloads of the 193 MB. As a Flatpak repository, the trial's build is 301 MB, its largest file
  88 MB. Either way, use far beyond others' may be throttled.
- **The one file on a release** is the simplest: nothing to run and no repository to add. It doesn't
  update by itself, so the user reads the diff first, but has to look for a newer one.
- **Built from the checkout** by the user: nothing to host, but no easier than the packages.

Decided: the one file on a release at first (owner, 2026-12-25), and a repository of our own only if
looking for new releases by hand proves too much. Should Horda go to Flathub later, the owner writes
that manifest by hand, from the needs listed here and not from the one that an agent wrote.

## What changes in Horda

- `horda/sandbox.py`: done. In a Flatpak it asks for files, PIDs, a network and filters of the
  page's own; the filters by their number, as `Seccomp: 2` is there without them. The network alone
  is a known gap, said once a run, as it is the same for every page and the user can't change it
  there; anything more is said at every tab, as from a checkout. The user namespace isn't asked for:
  it is always shared there, and the page's process has no rights in it.
- `horda/unique.py`: nothing. All starts of a Flatpak share their runtime folder, and a second start
  ended at once, with 0 (Flatpak 1.16.6).
- `horda/desktop_entry.py`: done. The package brings the entry and the icon, so none is written, and
  the app id is the package's, `io.github.mvysny.Horda` (`horda/flatpak.py`).
- The bundle: qtermwidget, fzf, jeepney and PyYAML; Python, OpenSSH and Qt are there.
- Terminals run ssh alone, so nothing needs a shell on the client machine, and the permission to
  start programs there, `org.freedesktop.Flatpak`, stays out: it would undo the sandbox.

## The experiment (2026-12-22)

Horda at 6db3ae0, unchanged, as a Flatpak on `io.qt.PySide.BaseApp` 6.11, built on Ubuntu 26.04 and
run there and on Fedora 45 with SELinux enforcing, in VMs, on a headless weston.
The VM played the host, with a stand-in for `virsh`, and, at its own address through the host, the
VM; code-server was the tests' stand-in. Its manifest has since grown into
`flatpak/io.github.mvysny.Horda.yml`.

1. **Does a page have its whole sandbox? All but the network namespace,** see "The page's sandbox".
2. **Does ssh do with `config`, `known_hosts` and the agent? Yes:** the host, the VM through it, the
   search, a code tab and a terminal, with the key in the agent alone. The two files are read-only
   there, and nothing else of `~/.ssh` is seen.
3. **Does qtermwidget load from the bundle? Yes,** 2.5.0 through ctypes, unpatched, and it draws a
   terminal. **Whether the GPU draws a page is open:** the VMs have none.

- Nothing was written outside `~/.var/app/<id>/` in a start of Horda alone, which wrote its desktop
  entry there.
- Sizes, of the package for the desktop below: one file of 193 MB, 926 MB installed, most of it the
  BaseApp, and the KDE runtime's 1.1 GB once.
- The build took under 8 minutes in the VM, once the SDK, 3.2 GB, was there: only qtermwidget is
  compiled.

Not tried: a real code-server, a real `virsh`, the GPU, a notification, a wake, a link through the
portal, Files.

The rule was that the idea is off if a page has no sandbox of its own there. It has one, less a
barrier that one flag upstream would bring.

## Left to do

On the owner's desktop the Flatpak passed its trial (owner, 2026-12-25): the GPU draws the pages, and
links and notifications work. What is left:

- **A wake from a suspend** wasn't tried: do the connections come back at once?
- **The missing flag** for the page's network: `waiting/page-network-namespace.md`.

Not to do:

- **"Mesa: The provided filesystem timestamp for the cache is bogus!"** on stderr is harmless: Flatpak
  dates every file of a runtime to 1970, which Mesa refuses as its driver's date, so it keeps no
  compiled shaders on disk and compiles them anew at each start. Nothing of Horda's to fix.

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
- GitHub's limits: docs.github.com, "About releases", "About large files on GitHub", "GitHub Pages
  limits" and "Acceptable Use Policies", 9.
- Flathub's rules: docs.flathub.org/docs/for-app-authors/requirements, "Generative AI policy".
