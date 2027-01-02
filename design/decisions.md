# Decisions

Why this project is the way it is and not otherwise — FAQ-shaped: each entry is a question and
its current answer. Rewrite the answer when it changes; delete the entry when nobody asks any
more. An entry is earned by what it would cost to reverse — half the code base — or by research
the next person would otherwise redo (cited as its `R_`). Not an entry: windows → panels
"because that's the trend", this red over that red, `get_foo` over `is_foo?`, the testing library,
the CI host, a version bump — a comment at the site of the choice, or nothing; nothing about
`design/` itself. Cite by slug, `D_<slug>`, never by position; `grep '^## D_' design/decisions.md`
is the index. An entry is as long as its question needs: every road not taken keeps all of its
losing reasons. When you have written an entry, re-read it against the one above for consistency,
and open the doc comments it touches and delete what they already say.

---

## D_purpose — What is Horda for, and what decides whether a feature belongs in it?

Horda is for programming in safe environments, the owner's call, 2026-12-18. "Programming" says what
it offers, and "safe environments" what it is made of. The environments are VMs, closed off from the
client machine, so Horda has to get a page, a terminal and a file out of one. ssh does all three,
with its port forwarding and SFTP: the simplest way in, and one kind of connection to check.

A feature has to pass two questions. Does programming in a VM need it? And can a program in the VM
do it already? Then a tab shows that program, and Horda stops there: code-server is the editor,
Claude Code the agent's chat, lazygit and code-server the diffs. What is left for Horda is what no
program in one VM can do: what spans VMs or the client machine, such as the list of hosts, the search
and Files (`D_files_tab`), and what its own tabs stand on, such as a project's worktrees: git makes
those, but a worktree is a group of tabs (`D_tab_groups`).

Why not programming with AI agents as the purpose: they are why the safety matters most, as they run
commands that nobody read first, but a build script from a dependency does that too; and that
purpose wouldn't explain the VMs, and would ask for a chat of Horda's own. Why not the purpose
alone, without the second question: programming needs an editor and a debugger too, and Horda would
become the IDE that the VM has already.

Why not manage the VMs as well: the user creates them, and creating, copying, migrating and
clustering them is the work of other tools, such as virt-manager. Horda starts a VM because nobody
can program in one that is off, and shuts it down again. Why nothing of Horda's in a VM, no daemon
and no helper: it would have to be installed, updated and trusted in each one, where a command over
ssh does the same.

## D_own_launcher — Why a launcher of our own rather than an agent app, an IDE on the client machine, a sandbox for agents or a browser window per VM?

Whatever connects to every VM at once is the one place where a taken-over VM could reach the others
or the client machine, so what runs there has to be reviewable (`D_reviewable`), and the less of it
stands between the VMs and the client machine, the better. Tabs over ssh are little code, and the
hard parts exist already: code-server is the IDE, tmux keeps agents alive, ssh connects. The IDE
stays in the VM, and the client machine only shows its page.

Why not an agent app such as Orca (`R_orca`): it brings a chat, diffs and an editor of its own,
where Horda shows the programs that the VM has (`D_purpose`), it releases daily, it puts a server of
its own on every machine it reaches and takes a machine's key the first time it sees it, and its docs
don't say what a taken-over VM could do through it. Inside a VM, as a program that a tab shows, it
is welcome: `D_orca`. Why not one of the smaller apps that keep agents in tmux over ssh, AgentMux
(`R_agentmux`) or agent-session-manager-desktop (`R_agent_session_manager`): neither starts a VM,
and their editors are their own, not VS Code, so the VM would need code-server anyway and something
else would have to start it; the second also installs a helper of its own on the machine.

Why not an IDE on the client machine that reaches into the VM, VS Code with Remote - SSH: Microsoft
itself warns that a compromised remote could run code on the local machine through it
(`R_vscode_remote_ssh`), which is what Horda exists to prevent, and neither the extension nor its
server is open source. DevPod (`R_devpod`) hands its workspaces to such an IDE on the client machine
too. Coder Desktop (`R_coder_desktop`) needs a Coder server, and has no Linux version.

Why not a sandbox for agents, vmforai (`R_vmforai`) or sadbox (`R_sadbox`): each runs its VMs on
the computer it runs on, where Horda's are lasting places to work on several hosts; neither has VS
Code; vmforai is a terminal app, and sadbox lives in a browser tab, which has the browser's problem
below.

Why not a browser window per VM: the browser keeps shortcuts such as Ctrl+W for itself unless an
extension takes them back, and something else would still have to start the VM, forward the port and
find the project, so the launcher would be needed anyway.

## D_reviewable — Why must Horda be reviewable before it runs, rather than small?

Horda is the one program on the client machine that reaches every VM, so it is what an attacker in a
VM would most like to change, and an update is the way a change would come in. So what runs has to be
what can be reviewed: Horda's Python, installed as its source, and each update a diff,
`git log -p`, that the user can read before running it, or have an agent read. An agent reads a
codebase of any size, much larger than a person would, so the review doesn't need Horda to stay
small. The owner's call, 2026-12-20: Horda's mission is a solid environment for programming with agents, open source, and features come before
smallness.

Why not stay small enough for a person to read in an evening: that suits a program made for
teaching, which Horda isn't. When this was decided it was about 15,500 lines, with 11,800 more of
tests and scripts, since a window of tabs, terminals, Files and worktrees takes that, and holding it
back would cost features that `D_purpose` asks for. Why not rule out any build step, as Horda did
until 2026-12-23: it kept Horda from being a Flatpak, which holds a Horda with a bug, or one that
was taken over, away from the user's files. A build is fine where it names every source by its
hash: Horda's own part can still be compared with the commit, and the rest is binaries, as it is
from the distribution. Why not drop the review along with the
smallness: an update could then hide anything, in a dependency fetched at install or in a build
whose output nobody reads, on the one machine that reaches every VM.

What it rules out: dependencies from PyPI or npm, whose updates come as lock files of packages that
nobody reviews, where the distribution's packages come vetted and kept up to date by the
distribution; and a build whose sources nobody can name. The Flatpak takes jeepney and PyYAML from
PyPI all the same, as there is no distribution's package there: two archives of plain Python, each
named by its hash, with no pip and nothing that they pull in.
What it keeps: the less code stands between the VMs and the client
machine, the better (`D_own_launcher`), as a measure of what a VM can reach, not of what a person can
read.

## D_release_trust — Why are releases immutable on GitHub, but neither signed with PGP nor built and attested by GitHub Actions?

GitHub itself is trusted, as it has the source too. What is feared is a stolen account or token of
the owner's. Immutable releases, on since 2026-12-26, keep such a thief from replacing what is out:
neither a release's file nor its tag can change, and GitHub signs the file's hash, which
`gh release verify-asset` checks. It costs one setting and no key. It doesn't cover 0.1, which was
out before, nor keep the thief from publishing a new release.

Why not PGP: a signature with a key kept off GitHub would catch that new release too, but only for
a user who had the key from before and checks. Against that stands a key to guard, back up and
revoke. It is worth it with a Flatpak repository of our own, where Flatpak checks by itself.

Why not a build in GitHub Actions with an attestation (owner, 2026-12-26): a thief with the account
pushes a poisoned commit and runs the release, and the attestation is then genuine. What it would
add is that the poison has to be in a public commit, where `D_reviewable`'s reader can find it, and
that the owner's computer is no longer trusted to build what the tag says. Until then nothing but
building it oneself ties the file to the source.

## D_python — Why Python rather than TypeScript on Electron, JavaScript, Vala, Kotlin or Ruby?

The program is mostly glue between ssh, the VMs and its window, so a high-level language fits, and
the client machine should need nothing beyond its distribution's packages. PySide6 is Qt's own
binding, with Qt WebEngine and type stubs; Fedora packages it (`R_qt_webengine`), and a
script needs no build step, so what runs on the client machine is what was read.
Python was chosen while Horda was on GTK, and held through the move to Qt (`D_qt_webengine`).

Why not C++, Qt's own language, or Vala, made for GTK: each needs a compiler, development packages
and a build before it runs, and one mistake can crash the whole app. Why not JavaScript (GJS):
packaged and well supported for GTK, but types would need TypeScript and with it a build step. Why
not Ruby: Fedora packages no Qt binding for it, and only one maintainer's gems have Qt
WebEngine (`R_qt_webengine`); its GTK binding was little used with WebKit, and crashed on a failed
page load (`R_webkit_bindings`).

Why not Kotlin, on the JVM with QtJambi: it has what the owner misses in Python, null safety and a
compiler's types, and a prototype worked, with the same Qt WebEngine and qtermwidget as now
(`R_qtjambi`). But Horda would end up maintaining QtJambi. A single contributor makes it, Fedora has
no package of it, and its published files don't load with Fedora's Qt, so Horda would build it for
each new minor version of Qt, and mend it if that contributor stops. PySide is Qt's own. Besides, it
is a complete rewrite for the same product, heavier and slower to start, with a JVM on the client
machine and a build's jars in place of the source that was read (`D_reviewable`). The owner's call,
2026-12-30: worth another look only if Python starts to hurt badly and Electron, the other rewrite,
fails too.

Why not Electron, in TypeScript: it is the rewrite to look at first, but Python has been solid, and
nothing Horda lacks today is worth a rewrite of 18,000 lines and most of the 16,000 of tests and
scripts. It would give a newer Chromium with fixes far more often, a thicker wall around the page,
as the network service and the GPU's work leave the process that holds the connections, and
xterm.js, VS Code's own terminal, in a sandboxed process too (`R_electron`). Against that,
Fedora has no package of it, so Horda would take it from npm, which `D_reviewable` rules out
today, and a bad package there runs past every sandbox; Horda would ship each of Chromium's fixes
itself, as its Flatpak does already, but every few days; and its main process is Node with full
rights, so one wrong setting hands a VM the client machine. Half of what spoke for it was a Mac,
which is gone (`D_linux_alone`). The owner's call, 2026-12-30: rejected, to be opened again if
Python starts to hurt.

If it is, the owner agreed on its shape on 2026-12-20: types throughout, as `mypy --strict` checks
now, in TypeScript or in JavaScript with JSDoc types, not Kotlin/JS, whose declarations wrap the same
npm packages and whose build adds more; few packages, pinned, each update a diff that is read:
`electron`, `@xterm/xterm` with two addons and `node-pty` in what runs, `typescript`, Biome and
Playwright to build and check, and no bundler. It was to be handed out as a git checkout, but that
was before the Flatpak, and nobody has looked at Electron in one. The tests could stay in Python, as
they press real keys in any window, where Playwright's are Chromium's own events; but most of them
import Horda's modules.

Why not Tauri, Wails or JCEF, looked at on 2026-12-20: on Linux, Tauri and Wails draw the page with
WebKitGTK, which `D_qt_webengine` gave up. JCEF, Chromium for the JVM, either copies every frame or
puts a native view over Swing, which Swing's popups can't overlap, and its Chromium lags behind
Fedora's Qt WebEngine.

## D_qt_webengine — Why Qt 6 and Qt WebEngine rather than GTK 4 and WebKitGTK?

Code-server's page is what Horda shows most of the day, so the engine that draws it weighs more
than the toolkit around it. WebKitGTK drew it worse on every count the owner watched. With the GPU,
TTM's pool grew by gigabytes in a few hours, the page stuttered and a long Claude Code chat grew
slower, and a click on a link in Claude Code's view scrolled the view instead of opening the link
(`R_webkit_gpu`, `R_gpu_memory`). Without the GPU all three went, but the processor drew every
page. With it or without, the "…" menus of the side bar's sections were cut off, VS Code's CSS
meeting what WebKit lacks, and scroll bars showed up where there should be none
(`R_webkit_code_server`). Qt WebEngine is Chromium, the engine that VS Code is made for and runs in
every day, as Electron. In it, drawn with the GPU, code-server's pages are quicker than WebKitGTK's
were with the GPU or without, the GPU's memory stays small, the menus show whole and the stray
scroll bars are gone (`R_qt_webengine`). The owner's call, 2026-12-17: the page engine is the heart
of Horda, and Qt's is better on every count.

What it costs. A Qt view can't sit in a GTK window (`R_qt_webengine`), so the whole window is Qt:
the tabs, Alt+T's menu, Projects, the preferences and the terminals. VTE, GTK's alone, gave
way to qtermwidget (`D_qtermwidget`). GLib and Gio stayed for the rest, as
Qt's event loop on Linux is GLib's, until Qt took their place too (`D_qt_not_glib`). Python stays,
as Fedora packages PySide6 with Qt WebEngine (`R_qt_webengine`, `D_python`). Qt has
traps of its own, which AGENTS.md's invariants keep: an event filter for the whole app crashes
PySide, and a window's first web view gives it another `QWindow` (`R_qt_webengine`).

The cost that weighs most: the page engine is where a VM's code runs on the client machine, as
code-server's page is the VM's to write. Chromium runs a page in a process of its own, in its
sandbox, as WebKitGTK ran it in bubblewrap (`R_webkit_sandbox`); what the page talks to, Chromium's
browser side with its network service and the GPU's work, runs in Horda's own process
(`R_qt_webengine_sandbox`). Where a system refuses Horda's process the sandbox's namespaces, between
a page and the user's files and network stand seccomp's filters alone, as for a checkout on Ubuntu.
As that is easy to miss, Horda looks into the process of each code tab's page, and a
toast says what it lacks of the sandbox, at every tab that opens so, rather than once a run: what it
says is what keeps the first promise. It looks in `/proc` rather than at Chromium's own
`chrome://sandbox`, a page whose English could change with any Chromium. But Qt WebEngine's
Chromium is older than Chromium's own, 140 in Fedora 45 (`R_qt_webengine`),
and has only the security fixes that Qt brings back to it (`R_qt_webengine_updates`). On Fedora
they come, late: Qt puts Chrome's fixes of the last days or weeks into a release every few weeks to
three months, and Fedora brings that release in days to seven weeks, so in 2026 a fix reached Fedora
one to four and a half months after Chrome's. WebKitGTK's fixes reached Fedora about a week after
WebKitGTK released them; how long WebKitGTK trails Apple isn't known. So the
move costs the first promise months of holes that Chrome has closed.

What Horda does about the old engine: the Flatpak, which is how Horda is installed, brings one of
its own, the same on every distribution (`D_flatpak_engine`); a checkout runs on Fedora alone,
whose fixes come (`D_fedora_alone`). Why not say in the window how old the engine is, as the toast does
for the sandbox: Horda would need today's Chrome, which only Google can tell, or a table of dates kept
up to date by hand.

Why not WebKitGTK without the GPU, which cured its memory and its stutter: the processor draws every
page, and the menus and the scroll bars stay. Why not wait for WebKit: the CSS that VS Code's menus
need has waited behind a switch, off by default, since 2022 (`R_webkit_code_server`), and VS Code,
tried least in WebKit, would bring the next gap. Why not a switch between the two engines: as they
can't share a window, it would be two Hordas, each to review, test and keep alike, with twice the
code between the VMs and the client machine (`D_own_launcher`).

## D_qt_not_glib — Why do Qt and jeepney do what GLib and Gio did?

Horda had PySide6 for the window and PyGObject's GLib and Gio for the rest: running programs, the
ptys, timers, D-Bus and the user's folders. That worked only because Qt's event loop on Linux is
GLib's (`R_qt_webengine`); on a Mac, which Horda was to run on then (`D_linux_alone`), it is
Cocoa's. The owner's call, 2026-12-20: Qt does it all. One binding and one loop, and types, which
PyGObject has none of. GLib's library stays in the process, as Qt links it; what went is PyGObject
and the `gio` command. The gate passes with `QT_NO_GLIB=1`, under which Qt runs a loop
of its own (`R_qt_webengine`).

What took each one's place, and why that rather than another:

- **Programs:** `QProcess`. A program's stdin comes from a file in the runtime folder, as it came
  from one in memory: through a pipe, a program that ends without reading it all makes the writing
  fail, and what it said about why may be lost. Qt opens the file before `start()` returns, so the
  file goes right after (`R_qt_process`). Why not `subprocess` with notifiers of Horda's own: it
  would have to reap its children itself, beside Qt's own reaping.
- **The ptys:** `QSocketNotifier`s, whose read fires on the hang-up too, and a program's end
  through a pidfd (`R_pty`). Why not a SIGCHLD handler: where there is no pidfd, Qt reaps its
  own children with one, which Python's would take over. Why not `QProcess` for a pty's
  program: it can't make the pty the program's controlling terminal, so `posix_spawnp` stays.
- **One Horda for each user:** a `QLocalServer` in the runtime folder, which only the user may
  enter; a bare name would put the socket in `/tmp`, for every user. A bus name was taken at once
  or not at all, a socket isn't: a lock, from the look for a first start until it listens, keeps
  two that start together from both staying, and the first start takes over a socket that a crash
  left. Qt listens only once the application is there, after the look for a first start; the lock
  covers what lies between.
- **Links:** `QDesktopServices.openUrl`, which hands the browser a token for the focus, so a
  browser already running comes to the front, where after `gio open` it stayed behind. What it
  costs: Qt never learns whether the address opened, only whether it found a program to open it
  with, so a link that didn't open says no more why (`R_qt_open_url`).
- **The Trash:** none. `gio trash` went, and Files deletes for good on the client machine too
  (`D_files_tab`).
- **Folders:** `QStandardPaths`, which gives GLib's folders, the state file's above all
  (`R_qt_standard_paths`).
- **D-Bus:** jeepney, joined to Qt's loop by `horda.dbus`. Why not QtDBus: PySide6's sends every
  number as a signed one, which the notification server refuses (`R_pyside_dbus`). Why not `busctl` through `process`: the server
  tells of a click to the connection that sent the notification, which `busctl` ends at once. A
  wake is still logind's `PrepareForSleep`, the owner's call: exact and at once, where a clock that
  jumped would be a guess.
- **The terminals' font:** GNOME's monospace font isn't Qt's to give (`R_qt_fonts`), and the owner
  decided that Horda doesn't look for it: until the user picks one in the preferences, it is
  `FALLBACK_FONT`. Why not the portal or `gsettings`: a desktop's setting is one more thing to
  read, Linux's alone, for a choice that the preferences make once.

The tests' D-Bus partners, the notification server, logind and mutter's RemoteDesktop, speak
jeepney too, so the tests need no GLib loop. PyGObject stays for one test alone, as a development
package: it reads Horda's desktop entry as GIO does, the strongest check there is.

## D_linux_alone — Why does Horda run on Linux alone, and no longer on a Mac?

Until 2026-12-23 a Mac could be the client machine too, as a trial: it had a class of its own beside
Linux's, keys of its own, tests and a CI job. Horda is now to run held in a sandbox, as the Flatpak
of `D_flatpak`, so that a Horda with a bug, or one that was taken over, doesn't reach
the user's files; and a Mac has no Flatpak. The Mac's part would only have slowed that work down. The
owner's call, 2026-12-23.

On 2026-12-30 the owner rejected it, to be opened again only if Flatpak, or a sandbox as good, comes
to macOS. Besides the sandbox, a Mac would need packages from PyPI, a terminal widget of its own, as
Homebrew has no qtermwidget, and its own window frame, keys, app bundle and CI. Who sits at a Mac
has Herdr's desktop app, and on an iPhone or iPad Herdr Mobile, for the terminals that herdr-core
keeps (`D_herdr_core`); not for code-server, Files, worktrees or starting a VM. The desktop app
should reach the VMs through horda-herdr as Herdr Mobile does, but nobody has tried it.

What was found out about a Mac's keys stays: `R_mac_keys` and `R_code_server_keys`. The rest is in
git: the code last in f1d7dea, and the idea file, with the keys chosen and why, the blockers and the
packages, in 3524832, `design/ideas/waiting/macos-client.md`.

Why not leave the class for each system in place, in case the Mac comes back: with one system it
chooses nothing, and every call through it is one more step to read. Git has it.

## D_fedora_alone — Why is Horda developed on Fedora alone, when it runs on Ubuntu too?

Who uses Horda has the Flatpak, on Ubuntu as anywhere, with its own Python, Qt, Chromium and
qtermwidget. So a distribution's libraries matter only to a checkout, and that runs on Fedora
Workstation 45 or later, fully updated. Two sets of libraries are left, Fedora's and the Flatpak's, and
CI tests both (`design/testing.md`). The owner's call, 2026-12-30.

Until then Horda was developed on Ubuntu 26.04 as well. Its Qt 6.10, Chromium 134 and qtermwidget 2.3.0
were the oldest that Horda had to know, with code around what they lack, and since 2026-12-25 CI had
tested none of them. Pages were less shut in there, too: Ubuntu leaves Qt WebEngine as a release came
with it, without Chrome's later fixes (`R_qt_webengine_updates`), and AppArmor keeps half of the
sandbox from a checkout without a profile of its own (`R_qt_webengine_sandbox`).

What stays is Ubuntu on the hosts, in the VMs and under the Flatpak: CI installs that on a real Ubuntu,
with its kernel and its AppArmor. Why not leave in what Horda did for the older libraries: code that no
test runs breaks unseen. With a qtermwidget that lacks something, no terminal opens, and Horda says
why.

## D_flatpak — Why is Horda installed as a Flatpak, and why may it reach there what it does?

A Horda with a bug, or one that a page took over, then reaches less of the client machine.
Chromium's browser side, its network service and the GPU's work run in Horda's own process
(`R_qt_webengine_sandbox`), so a page that gets that far has all of the user's files from a checkout,
and in a Flatpak only what the manifest shares. It still has Horda's connections: the hosts and the
VMs are no safer for it. Besides, one package serves every distribution, with a page engine whose
fixes come on Ubuntu too (`D_flatpak_engine`), and Ubuntu needs no AppArmor profile, as Flatpak makes
the namespaces and not Horda. The owner's call, 2026-12-22; 0.1 came out so on 2026-12-26. The checkout
is for developing Horda. What a page's process has there is in `R_flatpak_page_sandbox`: what it
has from a checkout on Fedora, but Horda's user namespace, in which it has no rights. That is Flathub's
patch to Chromium, and what it lacks is Flathub's to add, as the network namespace was until
2026-12-30. Why not a shim of ours for it, or a Chromium that we build: too much to keep up.

What it may reach is what Horda uses, and why not more or less of it:

- **Files:** `~/Downloads` alone, for Files to copy to and from. Why not the home folder: it is what
  the sandbox is there to keep. The user adds a folder with `flatpak override`, and Files says in the
  home folder, which looks empty, which ones it sees.
- **ssh:** nothing of `~/.ssh` and no agent, as Horda has a key of its own (`D_own_key`).
- **Network:** all of it, as Flatpak has nothing between all and none, and ssh has to reach the hosts.
  Why not have Horda keep its pages to the port of their own code-server: that holds a page that
  behaves, not an engine that was taken over, and it doesn't need a Flatpak.
- **The screen:** Wayland, without X11 as a fallback, since X11 lets a program watch the other X11
  windows and type into them. The price: in a session on X11 Horda doesn't start.
- **D-Bus:** notifications, and logind for the wake from a suspend. Links go through the desktop's
  portal, which every Flatpak may ask.
- **Nothing that KDE's runtime adds** for KDE's look and its menu bar: `--no-inherit-permissions`
  refuses that, with whatever the runtime adds later (`R_flatpak_app`).
- **No programs of the client machine:** the permission for that, `org.freedesktop.Flatpak`, would undo
  the sandbox, and nothing needs it, as Horda's terminals run ssh alone.

VMs on the client machine would undo it too: whoever controls the system's libvirt is as good as root
there. So nothing of libvirt is in the Flatpak, and the client machine is a host as any other, behind
its Gateway (`D_virsh_over_ssh`). The idea file, with the trial of 2026-12-22, is in git, last in
2ee3dcf, `design/ideas/flatpak.md`.

## D_flatpak_engine — Why does Horda ship Chromium's fixes itself, and how do they get into a release?

A Flatpak's base is copied in when it is built, so a fix of Chromium's reaches the user only after Qt's
release or its branch, Flathub's `io.qt.qtwebengine.BaseApp`, a new build of Horda and the user's
install. Every Electron app has the same duty (`R_electron`), though Electron releases every few days
and Qt every few weeks to three months (`R_qt_webengine_updates`). That is accepted, the owner's call,
2026-12-22, for what the Flatpak gives (`D_flatpak`).

The owner looks every two weeks for anything newer in the bundle, with `flatpak/newer.py`, and makes a
release if there is (`RELEASING.md`); that adds up to two weeks. Why not a job that watches: the
owner's call, 2026-12-23. Why does `build.sh` lay Flathub's newest engine over PySide's BaseApp, which
has one: that is a copy of the day PySide's was built, and was seven weeks old on 2026-12-25, without
fixes that Flathub had out for three days (`R_flatpak_engine_updates`).

## D_flatpak_file — Why is the Flatpak one file on GitHub's release, rather than on Flathub or in a repository of our own?

It is the simplest: nothing to run and no repository to add, and GitHub's limits are far away
(`R_flatpak_hosting`). It doesn't update by itself. That suits `D_reviewable`, as an update from a
repository can be installed by a software centre before anybody read it; the price is that the user has
to install each release by hand, once Horda says that it is out (`D_release_check`), and Chromium's fixes
wait for that. The owner's call, 2026-12-25.

Why not Flathub: its rules on AI (`R_flatpak_hosting`). Horda is mostly written by agents, so it may
be refused, and the owner would have to write the manifest by hand, from what `D_flatpak` lists and not
from ours, which an agent wrote. Why not a repository of our own, as on GitHub Pages: a key to guard
(`D_release_trust`), the user still adds it by hand, and software centres don't list it. It comes back
if installing releases by hand proves too much. Why not have the user build it from the checkout:
nothing to host, but it takes flatpak-builder and some 10 GB; who wants to be sure that the file is what
the tag says can do it (`D_release_trust`).

## D_release_check — Why does Horda ask GitHub for its newest release, and only say that it is out?

Chromium's fixes come with Horda's releases alone (`D_flatpak_engine`), and nothing else tells the user
of one (`D_flatpak_file`). So Horda asks at its start and once a day, as it may run for weeks on a computer
that is only suspended, and again within the hour if it failed. A line at the bottom of Projects says that
one is out, and its button opens the release's page. The owner's call, 2026-12-30.

Why no download and no install: an update is read before it runs (`D_reviewable`), and a thief with the
owner's account could publish a release (`D_release_trust`), which a button would install everywhere. The
page that opens is a fixed address, and of GitHub's answer only a version number is taken.

Why on by default, though it is the only connection that Horda makes by itself to anything but the user's
hosts: who doesn't know of a release goes without its fixes. GitHub sees an IP address and that it is
`curl`. The preferences turn it off.

Why only the version counts, not the commit: a version says which is newer, and a commit doesn't. A build
of one's own is `0.4.dev0` once 0.3 is out, so it hears nothing of 0.3, and of 0.4 as soon as that is out.
Why does a checkout not ask: git updates it.

Why `curl` rather than Qt's network classes: where a lookup of a name aborts the program that makes it
(`R_flatpak_getaddrinfo`), that is `curl` and not Horda. KDE's runtime has it. Why the redirect of
`releases/latest` rather than GitHub's API: that allows 60 requests an hour from an address, which a whole
office may share.

## D_virsh_over_ssh — Why does `virsh` run on the host, by its Gateway, rather than Horda use libvirt's own remote access?

A host needs nothing but an ssh server, `virsh`, which it has anyway, and the Gateway, a script
(`tests/gateway/README.md`). One connection per host stays open and brings a report every two seconds,
because the CPU and the memory of the host have to come from its `/proc` in any case. Why not `virsh
-c qemu+ssh://tower/system`: `virsh` would have to be installed where Horda runs too, only to reach a
host that has it, the CPU and memory would still need an ssh of their own, and whoever may use
libvirt's socket is as good as root on the host, where the Gateway does five things. Why is the
client machine no exception, but a host as any other, `localhost`: with one way to a VM
instead of two, none is seldom used and rots, and Horda in a Flatpak needs neither `virsh` nor
libvirt's socket. The price is the Gateway there, and an sshd if it had none.
Why doesn't systemd start the Gateway there for each connection to a unix socket, which would need no sshd: a host's
sshd stays anyway, as its admin comes in by it from elsewhere (the owner's call, 2026-12-30), and so does
a phone, to horda-herdr. It would be that second way, and the terminals, the exit statuses and many
requests over one connection, which ssh gives, would be ours to write.

## D_gateway — Why is what Horda reaches on a host a program apart, in a repository of its own, and what does that cost?

Horda grows, changes daily and sends `rm -rf` to VMs, so on a host it may only ask, and the Gateway,
which is small and changes rarely, decides. The host is so kept from Horda's bugs, and from a Horda
that was taken over. What is in the VMs isn't: Horda's key opens every VM of its hosts, so only
Horda's own care keeps their files. Every host needs the Gateway, as a second way to reach a host
would seldom be used, and rot. Why a script that sshd runs, and not a daemon or Cockpit, is in
`tests/gateway/design/decisions.md`.

It has a repository of its own so that an agent at work on Horda can't change it in passing, and the
user reads each of its diffs. Here it is a git submodule, `tests/gateway`: a commit's hash, which git checks, and an
update is a line in a diff that leads to the Gateway's own. Horda itself needs nothing of it, only
the tests: a few run the real one, and one holds the dummy of all others to it (`design/testing.md`). The price is `git submodule update --init` in each new
checkout and worktree, and `--force` to remove such a worktree. Why not a copy of its files: it is a
second home, which may be edited. Why not a script that fetches a commit into a cache: it does what a
submodule does, in code of ours.

Horda never hands out the Gateway or its setup, nor says where to get a newer one: a Horda that was
taken over could show another script to paste, and a hash that it checks proves nothing for the same
reason. It refuses only another version of the protocol. What an older Gateway doesn't report yet
should be missing in the window, and not fail: the report changed twice within four days of December
2026, both times for a CPU meter.

It costs little that anybody notices, and where safety and speed pull apart, safety comes first (the
owner's call, 2026-12-23). Against Horda's own logins to the VMs, without a real network in between,
code-server's page came as quickly, in some 4 s, and so did a key's echo in a terminal, in 21 ms. One
more connection to a port took 50 to 60 ms instead of 4, a command 95 ms instead of 50, and 100 MB
came out of a VM at 126 MB/s instead of 163 (measured 2026-12-23).

## D_own_key — Why does Horda log in to a host with a key of its own, rather than with the user's, through `~/.ssh/config` and ssh's agent?

A host lets Horda's key in for the Gateway alone, where the user's own key opens their whole account.
With one key of its own, a new computer is one line on each host and nothing in the VMs, and a
Flatpak has to share neither `~/.ssh` nor the agent with Horda. The keys of the hosts that the user
accepted are Horda's too, so nothing that another program writes into `~/.ssh/known_hosts` lets a
host in. The price is that `~/.ssh/config` doesn't count: a host is an address and a port, with no
jump host, and Tailscale is the way to one that is far away. The owner's call, 2026-12-23.

The key has no passphrase, as Horda connects by itself, so whoever reads the file has the VMs. Only
the user can read it, and its line taken out of each host's list ends it.

## D_cpu_meter — Why does a host's CPU meter have a pale bar that is full at one core's worth of work, rather than show the busiest core or a column for each?

A host that is there for its VMs is quiet unless there is work to do: well below 1% of its
processors. One stray process, such as one that a test forgot to kill, is 4% of 24 cores, a sliver
of a bar that shows the share of them all, while the fan spins and the user wonders. The pale bar
says that something runs which shouldn't: 1% of 24 cores fills a quarter of it, and one core's worth
all of it. How much more there is, the solid bar shows. The text counts in cores, as the memory's
does in GiB. The owner's call, 2026-12-18.

Why not how busy the busiest core is: work spread thin, such as a tenth of each of 24 cores, is
2.4 cores' worth, and would fill a tenth of the bar. The heat is roughly the same whichever cores do
the work, and so is the question, what runs there. Why not a column for each core: in a meter this
wide, one core of 24 is a column of 6 pixels, which is what the solid bar shows already; in their
order the columns jump about, as Linux moves a busy thread from core to core; and the text over
them is hard to read. Why not a warning colour: a build that takes every core is what the host is
for.

The next question is where it runs, so each running VM's row says how many cores the VM uses, also
when it is none: a figure that came and went would move the row about. What the VMs don't account
for runs on the host itself. Horda's own asking is 0.04 of a core, a sliver of the pale bar
(`R_virsh_lists`).

## D_booting_vm — When does Horda say that a VM boots, and how often does it ask one meanwhile?

A row says it from when the host reports the VM running after it was off until the VM first answers, 3
minutes at most, and a tab from when it started the VM itself. Why not from when its lease appears:
Ubuntu's cloud image takes one in the initramfs, long before it answers (`R_libvirt_spoofing`). Why
the limit: a VM without the host's key never answers, and nor does one without sshd. Why it isn't
said of a VM that ran already as Horda started, or that restarts from inside: the host's report
doesn't tell those from one that runs for days. The reason stands beneath it all along, as it may be
one that no waiting helps.

Meanwhile the row asks every 5 seconds, where the doubling pauses of any other VM left one that was
up after 46 seconds without its folders until 62. Refused logins 5 seconds apart never bring sshd's
shut-out (`R_sshd_boot`), but the tabs ask too, on schedules of their own. Why no schedule that all
share: sshd counts by the host's address, so other client machines count as well, and only the
Gateway sees all of them. So it spaces the logins, see `D_shared_connections` in
`tests/gateway/design/decisions.md`.

## D_vm_keys — Why does nobody check a VM's key, and why may a host refuse a VM whose network isn't clean?

The host dials the VM's address, and on libvirt's default network any VM with root can take another
VM's address and answer there (`R_libvirt_spoofing`). Checking the VM's key against one that the user
accepted would catch that, but it costs an acceptance per VM, and another after each reinstall, when
the user accepts the new key without checking it on the VM's own screen. So a VM's key is never
checked, and the host's Gateway looks at the network instead.

What that gives up where the network isn't clean: a VM with root, which a cloud image's user and an
agent let run freely have, takes `web`'s address by gratuitous ARP, runs an sshd of its own and gets
`web`'s tab: what is typed there, and `web`'s code-server cookie (`D_code_server_password`). The
attack has to be aimed at Horda. The client machine stays out of reach either way: nothing is
forwarded into a VM, no ssh agent, no port, no X11, so that tab shows what a VM sends, as any tab
does.

Where the network is clean, no VM can pose as another. What clean means, why the Gateway looks at
each request, and why the host's admin and not Horda may allow a VM elsewhere, is in
`tests/gateway/design/decisions.md`. virtui's health check sets the filter up, which helps the admin's own
`ssh 192.168.122.5` on the host too.

The host's key is always checked, against the one that the user accepted as they added the host: when
the connection that the others share connects (`D_shared_connections`), and by each one that
connects by itself. The verdict and the way to the VM come from the host, and are worth what that
check is worth. A changed key is refused, and no button accepts it at once: the user forgets the host
and adds it again.

Why not trust the first key of a VM and refuse a changed one: it catches a VM that turns rogue after
the acceptance, but only until the next reinstall, and it costs the acceptances. Why not an `IP` that
the filter learns, `CTRL_IP_LEARNING=dhcp`: it spares the DHCP reservation, but a learned address
doesn't show in the binding, and the Gateway would dial the lease again. Why not detect the takeover
from the host's ARP table and bridge: that is a sample, not a lock; a VM that knows the check takes
the address after it, and the page's first request carries the cookie before an alarm could. Why not
have the host ask the VM's guest agent for its key: it works on any network with no admin, but
Fedora's SELinux refuses the read (`R_qemu_ga_files`), each boot taints the VM, it takes nine more
`virsh` calls at each connection, and it protects only Horda, not the admin's own ssh. Why not reach
the VM over vsock, by its CID, which only that VM answers: each VM would need a vsock device and an
sshd on it, and the host socat; not tried. A rule against VMs answering DHCP, which `clean-traffic`
lets through, is virtui's call: it only keeps a VM off the network, never puts one in another's
place.

## D_code_server_password — Why does Horda log in with the password from code-server's own settings?

The forwarded port is open to every user of the client machine, so code-server has to ask for
something. Horda can log in to the VM anyway and read `config.yaml`, so the user needn't type or
store the password a second time, and after a change there is nothing to update. Horda keeps it in
memory only and sends it only while its own listener has the port; if another program has it, the
listener says so and the tab too. The page's cookie opens code-server as the password does, so the
page, too, runs only while Horda has the port: once it is lost, the tab ends the page, and loads it
anew and logs in again when the VM is back. Why not
`auth: none`: any user of the client machine could then edit code in the VM. Why not a Unix socket in
place of the port, which only the user could reach, and no browser: the listener could have one, but
a WebKitGTK page reaches its server over TCP only, and answering its requests through a scheme of
Horda's own would leave out the WebSocket that code-server's page needs, and put a server into Horda
(`R_webkit_network`). Why not let code-server's page ask:
it still does if only the password's hash is in the file, but otherwise it is one question per VM and
start for nothing. Why doesn't Horda start code-server: as a service in the VM it outlives the window,
and the VM's owner decides its version and settings.

## D_exposed_code_server — Why does Horda say when other machines may reach a VM's code-server, rather than refuse it or look at what really listens?

The host's ssh ends inside the VM, so code-server needs no address but `127.0.0.1`. On any other,
such as `0.0.0.0`, the other VMs on its network get to its login page, and one that was taken over
may know the password, if the VMs share it. In Horda both look the same, so a toast says it as a code
tab logs in: once a run for each VM, as each has its own `config.yaml` to put right, and until it is
closed. The owner's call, 2026-12-20. Why not refuse such a VM, as its host does where another VM can
pose as it (`D_vm_keys`): there the host's admin decides, and here who reaches the VM is up to its
network and its firewall, which Horda doesn't know. Why not look at what really listens, in
the VM's `/proc/net/tcp`: that would also find a code-server that wasn't restarted since the file
changed, or that got its address on its command line, but it is one more thing of the VM's to read
and to make sense of, where Horda reads `config.yaml` anyway.

## D_code_server_port — Why does Horda say when a VM's code-server has port 8080, rather than leave it or change it?

What code-server writes into its `config.yaml` as it first starts is what Horda wants, a random
password for each VM too, but for the port, 8080: the default of Vaadin, Spring Boot and many others
as well. Whichever comes second doesn't start (`R_code_server_config`). The app says that the port is
taken, but not by what. If code-server is the one that didn't start, a code tab finds the app at its
port, sends it the password and shows what it answers, as nothing tells Horda the two apart. So a
toast says it before that, as a code tab logs in, once a run for each VM and until it is closed. If
other machines may reach that code-server as well (`D_exposed_code_server`), the same toast says
both, as it is one file and one restart, and it has the command for that, to copy into a terminal.
The owner's call, 2026-12-20.

Why not change the file: the VM's owner decides its settings (`D_code_server_password`), and the
restart ends what runs in code-server's own terminals. Why also in a VM that runs no web app: Horda
doesn't know what will run there, and one change ends the toast for good. Why no other port: any may
clash with some app, but 8080 is the one that code-server has unless the user changes it. The change
costs nothing in Horda: the page keeps its layout, as its address has Horda's port for the VM, which
stays.

## D_page_stays — Why does a page stay when the connection drops, through a program of Horda's that listens, rather than end with an ssh that forwards?

The Gateway lets nobody forward (`tests/gateway/sshd.conf`), so each connection to a port is a
request of its own, and something here has to listen and make them. That something needn't end with
any ssh, so a page outlives a lost connection: code-server's waits for its server and goes on where it
was, with what was typed in it, where a new page has to load and log in. The port stays Horda's all
the while, so no other program gets the password (`D_code_server_password`). It ends once the VM was
out of reach for 30 seconds (`tunnel.PATIENCE_SECONDS`), so that the tab says why, and at once if the
Gateway refuses the VM or the VM was started anew, which its boot id tells: another program may
listen at that port then. Why a program of its own (`horda/listen.py`) and not the window: every byte
of a page would go through the main loop, in Python. Why something watches the VM meanwhile: the
listener notices nothing before the page asks for something.

## D_shared_connections — Why do a host's connections go through the one that brings its report, rather than each connecting alone?

A new connection costs a key exchange and a login of 80–130 ms even without a network in between, and
more with one (measured 2026-12-15 on `localhost`), and a new terminal needs two requests. The
connection that brings the host's report, open for as long as the host is watched, is a master with a
control socket of Horda's, and every other request to the host goes through it. The host's key is
checked when the master connects. From the host on, the Gateway shares its connections to a VM among
the requests (`tests/gateway/design/architecture.md`), so Horda holds nothing for a VM.

A client passes `ControlMaster=no`: with no master, or none that listens, ssh connects by itself,
with the client's own options, the host's key check among them, so a request works also while the
master is down (`R_ssh_master`). But not once the host refused Horda's key: a few logins refused in a
row have its sshd shut the client machine out for a while, the user's own ssh too (`R_sshd_boot`), so
only the report comes with the key again, once a minute, and every other request is told why at once
(`gateway.Keys.refused`). A killed ssh leaves its socket behind, and a client says so before it
connects by itself, also into a terminal, so Horda takes the socket away whenever a master ends. A
socket is named by the host, apart for each Horda.

After a suspend a master may be dead, and its clients would wait for it until ssh noticed, 15
seconds and more. So after a wake it has five seconds to say something, the report being due every
two, or it is made anew, and the clients that waited for it connect by themselves. When it ends, so
does everything that goes through it: a terminal connects again by itself, and a page stays
(`D_page_stays`).

The report may end alone, with an error of the Gateway's, as when virsh doesn't answer, or without a
word, as when the host killed it. ssh doesn't tell, as the master lives on for whatever else goes
through it. So Horda goes by the error, or by 45 seconds of silence, and asks for reports anew through
the same master, as a client. Why not make the master anew: that would end every terminal and every
copy on the host, whose connections are fine.

A socket lets any program of the user's ask the Gateway without logging in. That is no more than
Horda's key allows, which has no passphrase and which they could read as well.

Why not make the tmux session and attach to it in one request: ssh's 255 means both "never connected"
and "lost later", so after a failed first try Horda wouldn't know whether the session was made, and
would make a new one after a restart of the VM, or call one that was never made gone
(`D_terminal_tmux`); and with a terminal nothing reaches Horda but through it, whose text is the VM's.

## D_links — Why may a page open a window only within seconds of a key or a click in its tab, and why does a folder of its own code-server open in a tab?

A window that a page opens leaves the VM: its address goes to the normal browser, which has the
user's logins and network, so the page may send one only when the user did something in it, and
only one for each key or click. WebKit has a rule like it, but counts only what the page does while
it handles the key, or in a timer that fires soon after (`R_webkit_new_windows`). A link in an
extension's panel misses that: Claude Code's chat asks its extension, which runs in the VM, and VS
Code opens the link once the answer is back (`R_webkit_code_server`). WebKit refuses, and VS Code
shows a dialog whose Open is a second click. So WebKit hands Horda every `window.open()`, and Horda
counts the keys and clicks itself, as GTK has them before the page, and allows one window for each
within `OPEN_SECONDS`. Why a time at all: a window that no click asked for, such as one an extension
opens as it starts, would otherwise open whenever the user last pressed a key, however long ago;
later, it is refused as before, and VS Code asks. Why not WebKit's word on whether a navigation came
from a click: that is its rule again, wrong in the same way.

An address of the tab's own code-server with a folder in its home is a window that VS Code opens
for that folder, such as a worktree's from Claude Code's chat. It becomes a tab of Horda's, right
after the one it came from, as the normal browser isn't logged in there (`D_code_server_password`).
Horda takes only the folder from the address, not VS Code's other wishes in it, such as files to
open. Only the tab's own code-server: the page of one VM may not open a tab of another, so another
VM's address goes to the browser like any other address, as do code-server's other pages, but for
an app's page that it passes on (`D_app_ports`). A folder outside the home gets no tab, and the tab
says why, as Alt+T and then I do from a terminal: Horda's folders are below the home.

## D_app_ports — Why does an app's page that code-server passes on open at a port forwarded to the app, and at a port of Horda's rather than the app's own?

An app that runs in the VM, such as a web app being written, asks for a browser at
`localhost:<port>`, and VS Code turns that into code-server's `/proxy/<port>/`
(`R_code_server_proxy`). Opened as it is in the normal browser, it asks for code-server's password,
as the cookie stays in Horda (`D_code_server_password`), and after it goes on to code-server's own
page rather than the app's. So Horda forwards the app's port in the VM to a port of the client
machine and opens the app there, in the normal browser, which has the developer tools: the app gets
an address of its own and its whole path, as on the computer it was written for. An address at the
VM's `localhost` that a terminal shows opens the same way (`D_terminal_links`). Why a port of
Horda's, from a range of its own below the VMs' (`FIRST_APP_PORT`), and not the app's: the number
comes from the VM, which could then choose where on the client machine Horda listens, such as on a
port that a program here connects to later, and get what it sends; and the app's own port may be in
use here. The same app's port keeps the same port here, so the browser keeps what the app stored
under its address, unless another program has it. It lasts until the VM's last tab closes, a page's
or a terminal's, or until the VM is lost, as a page's port does (`D_page_stays`); the next link
forwards it again. Every user of the client machine can reach the port, as with the
user's own `ssh -L`; the app decides whom it lets in. Why not let the normal browser log in, with
the password typed or sent by Horda: the browser would keep the cookie, which opens code-server as
the password does, long after Horda has let go of the port. Why not show the app in a tab of
Horda's, which is logged in: under `/proxy/<port>/`, an app that names its paths from the root
breaks, and Horda's tabs have no developer tools.

## D_terminal_escapes — Why may what a VM prints drive a terminal on the client machine, and what of it reaches the window?

A terminal tab is what `ssh web` in GNOME's terminal is: the VM's programs need colours, a cursor
that moves and whole screens of their own, such as an editor's, so what they print goes to
qtermwidget as it is, which draws it (`D_qtermwidget`). What a terminal has a standard way to tell
its surroundings may reach the window: the title that a program sets takes the place of its tab's
title and ends its tooltip (`R_tmux`, `R_terminal_titles`), a bell that it rings marks the tab
(`D_bell`), and so does what it says it does, OSC 7501 (`D_program_status`). Such things only tell;
what would act on the client machine stays off. qtermwidget has no clipboard request, so one to set
or read it (OSC 52) does nothing; it shows no pictures and sends no notifications; an address that
the screen shows opens on the user's Shift+click alone, and a link that a program sets (OSC 8) only
once the user read its address in a popup and clicked again (`D_terminal_links`); and it doesn't
answer a request for the title, `CSI 21 t`, so that a title can't be typed back to the shell as a
command. The folder that a shell reports (OSC 7) isn't used: it would end up in a command, see
`D_terminal_folder`. Nor may a program make the screen any size it likes, which takes the client
machine's memory: Horda makes xterm's window operations, `CSI … t`, nothing before qtermwidget reads
them (`D_qtermwidget`).

The clipboard is no VM's, but what a VM's page put there may be in it: a paste can't end bracketed
paste early, and run what follows as typed (`horda.ui.terminal_input.paste_text`).

A title is the VM's words, as the name of a session made by hand is (`D_terminal_tmux`): shown as
text, without controls or the marks that turn text around, and cut short
(`horda.terminal.plain_title`). A VM can title a tab like another of its own, but not like another
VM's, whose colour it lacks, as with `D_projects`. Horda's own messages go into a banner, never into
the terminal, where an error that quotes the VM would be read as escape sequences. Why not filter
what the VM prints further: a filter has to read it as a terminal does, and it would still pass most
of it on.

## D_qtermwidget — Why does qtermwidget draw the terminals, reached through ctypes, and not Horda itself, in Python?

qtermwidget, LXQt's terminal widget, is a Qt widget, as the window is; the Flatpak brings it, and
Fedora packages it (`R_qtermwidget`). Horda had a terminal of its own beside it, which
read what tmux sends with pyte and painted it, both in Python, until 2026-12-25: `TerminalView`, last
in 762ca2d. Scrolling lazygit's diff quickly, it took a whole core and fell behind, where
qtermwidget took an eighth of one and kept up (`R_qtermwidget`). It stayed for when qtermwidget
isn't there or draws something wrong, but the Flatpak pins qtermwidget by its commit, every feature
of a terminal had to be written twice, and the tests ran in the terminal that nobody used. The
owner's call. Where qtermwidget doesn't load, as in a checkout without its package, there are no
terminals, and a toast and the preferences say why.

Why through ctypes: Fedora packages no Python bindings for it, and the methods Horda
needs are no slots, which Qt would call by name (`R_qtermwidget`). Bindings of Horda's own, made with
sip or shiboken, or a shim in C++, would need a compiler and the libraries' development packages on
every computer that runs Horda from its checkout, and a build before it runs; shiboken's
would have to be built again for every PySide that the distribution ships. ctypes calls the
library's own symbols, which stay as long as its soname, with pointers and numbers alone; the
widget is made by qtermwidget's own factory, so no size of it is needed (`horda.ui.qtermwidget`).
What it costs: each call's arguments come from the header, read by hand, as a symbol says nothing of
`this` (`R_qtermwidget`); and a new soname leaves a checkout without terminals until Horda knows it.

Why the program runs in a pty of Horda's, with qtermwidget's pty in between, rather than
qtermwidget running ssh: the tab keeps what `Program` does for it, the keys typed ahead, the exit
status that says what ended (`D_terminal_tmux`), the hang-up after a suspend; and Horda sees every
byte, so it reads the title itself, never through a C++ method that returns a QString, and lets the
program wait while qtermwidget can't take more, as tmux expects of a slow terminal. Why not
qtermwidget's teletype mode, made for this: it hands the keys to a signal that PySide can't pass on
(`R_qtermwidget`).

Why not a terminal that Chromium draws, xterm.js, as code-server's own terminal is: in a page of
Horda's own, it isn't in Fedora, and a bundle copied in can't be read before it runs; served by ttyd
in each VM, as a web tab like code-server's, every VM would need ttyd and one more forward, and
connecting again (`D_terminal_tmux`) would be built anew around a page.

What the VM prints reaches nothing of the client machine, with what Horda does about qtermwidget: it
acts on nothing outside its widget, and the address of every link or address clicked it hands on to
Horda, which tells the two apart by the hot spot's class (`D_terminal_escapes`,
`D_terminal_links`). But it takes a size for its screen from what a
program prints, any up to 40959 by 40959, which takes gigabytes before it shrinks back
(`R_qtermwidget`): Horda makes xterm's window operations nothing in the bytes it passes on, keeping
each byte, as taking one out would join what is around it into a sequence of its own
(`horda.terminal.WindowOpsFilter`). Horda pastes, as before 2.5.0 qtermwidget's own paste lets the
text end bracketed paste early, and takes no drops, which it would type without the marks. The wheel
reaches it only where the program takes the mouse, as it would type arrows into the shell elsewhere,
and a middle click pastes as Horda does. The modes that these depend on Horda reads from the bytes
too, as no symbol of qtermwidget's gives them (`horda.terminal.ModeReader`).

What it costs all the same: the VM's bytes are parsed in C++, in Horda's own process, as VTE's were
in GTK's Horda and are in GNOME's terminal, with no sandbox around it, as Chromium has around a
page. A memory bug in qtermwidget's parser would let a VM run code in that process, so the promise
leans on code that fewer people use and test than VTE. As Chromium's network service does, which
runs there too (`R_qt_webengine_sandbox`), so a terminal in Python kept C++ from the VM only for who
opened no page. The Flatpak keeps such code from the user's files but `~/Downloads`, not from
Horda's key, and so not from the hosts and the other VMs.

A theme's colours for selected text don't show, as qtermwidget swaps the cell's own two
(`R_qtermwidget`).

## D_block_font — Why do a terminal's block characters come from a font that Horda makes?

Claude Code's mascot, bars and charts are built of block characters, U+2580 to U+259F, which are to
touch. A text font's don't: they are narrower or lower than the cell at some sizes, and at a scale
such as 125 % a cell ends in the middle of a pixel, where two soft edges leave a line. Other
terminals draw these characters themselves; qtermwidget draws them as text, and has no switch for
it (`R_qtermwidget`). So Horda makes a font for the cells' size with these characters alone, a few
rectangles each, that go a little past the cell, and lists it before the user's: Qt takes the blocks
from it and the letters from the user's (`horda.ui.block_font`).

Why not the text font, stretched until its blocks fill the cell: that was tried first. It widened the
letters too, by up to a tenth, did nothing between the rows, and what it left the owner still saw at
125 %. Why not cells of a whole number of the display's pixels: qtermwidget counts in Qt's, which at
125 % would allow only widths of 4, 8 or 12. Why the font is written by hand rather than with
fontTools: it would be one more package, for ten small tables that never change.

## D_terminal_links — Why does a Shift+click open a web address that a terminal shows, found by how it looks, why does a link that a program set spell its address out before it opens, and why does one at the VM's `localhost` open at a port forwarded to it?

Programs in the VM print addresses for the user to open: a pull request's, a page of docs, a login,
a web app being written. A terminal saves copying them out by hand, so Horda's opens one in the
normal browser as Alacritty does (`R_alacritty`): while Shift is held, the pointer is a hand over an
address, which qtermwidget underlines, and a click let go where it was pressed opens it.
Why Shift: tmux takes the mouse in every terminal of Horda's (`D_terminal_tmux`), and Shift takes
it back, for a selection, as in Alacritty; a drag with Shift still selects, also from an address.
Off an address the pointer says what a click does, as Alacritty's: an arrow while it goes to tmux,
an I-beam while Shift is held, where a drag selects. Why not the I-beam all the time: at a shell's
prompt tmux selects on a drag too, but Horda can't tell from outside tmux whether a drag selects
or goes to a program that took the mouse, as lazygit does; the arrow says that the program
decides. Why on the release, and only if the same address is still there: a press may become a
drag, and what opens is what the user saw where they let go. A double click opens it once.

The address is found by how it looks, in the text that the screen shows, so what opens is what the
user read. Only `http` and `https`, as from a page (`D_links`): another scheme goes to whatever
program on the client machine took it, with the VM's words, and `file:` would name a file of the
client machine, not of the VM: so that one opens in the VM, as a path does (`D_open_paths`). The
address goes to the program that opens it as an argument, never through a shell (`R_qt_open_url`).
Why no time limit, as a page has: the click on the very text is the user's, in Horda's own widget,
and a program in the VM can't click.

qtermwidget finds the addresses, and leaves out what text puts around one: a full stop or a comma
after it, quotes, and a bracket at its end, also one that belongs to it. A long one goes on in the
next line where the terminal wrapped it, not where a program did, after a margin of its own
(`R_qtermwidget`).

A program may also put a link behind any text of its own, OSC 8: Claude Code shows a markdown link
as its words alone, `PR #11` (`R_claude_code_links`). Such a link is underlined under the pointer
with no key held, as qtermwidget underlines it, the pointer a hand. Where its text is its very
address, a click on it, with Shift or without, opens it at once: the user read what opens, and a
popup would only say it again. On any other, the click opens nothing yet: a popup spells the address out, its host apart on a line of its own, and
a second click, on the popup's Open button, opens it (`horda.ui.link_popup`). Why not open it at
once, as other terminals do: the text could show one address and the click open another; what opens
is what the user read, in the popup. Why the second click on the popup rather than on the link: a
double click on a word would open what nobody read. So the popup sits below the pointer, not under
it, its button takes no click within the double-click time of its showing, and a double click on a
link asks nothing, but selects a word, as tmux does. The address is plain text there, never markup.
A press on the link still goes to tmux, so a drag from it selects, and the click acts on the
release, on the same link, as a Shift+click on an address does. Escape, a click elsewhere or another
tab closes the popup. What opening at once costs: a click that was only to focus the terminal opens
the link it lands on, though the line and the hand warn of it, and a double click on it opens it,
once, as waiting for a second click would hold up every link. A file's link opens at once with Shift
alone (`D_open_paths`).

Anything funny in the address, and nothing opens: the popup says what is funny and spells nothing
out. Funny is a scheme other than `http` and `https`, but for a file's (`D_open_paths`); a control
character, a bidi control or any other that turns text around or isn't seen; a user name before the
host, as in `https://github.com@evil.example/`, which hides the host; a host beyond ASCII, which may
look like another; an address too long to read (`horda.links.judge`).

tmux passes such a link on only to a terminal that says it has them, so Horda says so for its own
client alone, `tmux -T hyperlinks attach-session`: the server's options stay as they are, and the
user's own terminals on that tmux with them. A tmux before 3.2 refuses `-T` and wouldn't attach at
all, so the attach says it only once `tmux -T hyperlinks -V` ended with 0 (`R_tmux`). qtermwidget
hands on a link's address as an address's, and Horda tells them apart by the hot spot's class
(`R_qtermwidget`). Whether a link's text is its very address, qtermwidget doesn't say: Horda
lays its text out again, cell by cell, as it measures the characters, and where that isn't sure, the
click asks (`horda.ui.qtermwidget.screen_rows`).

An address at `localhost`, a loopback address or `0.0.0.0` is the VM's own, as a web app's server
prints it, or a link's that a program set, and the normal browser would reach the client machine
there. So it opens as an app's page from code-server does (`D_app_ports`), at a port of Horda's
forwarded to the app's: the port, checked to be one, is all of the address that goes into a
command, and the rest follows it, `https` too for an app that speaks TLS. The VM's forwards are held
by its terminals as well as its pages: a terminal often outlives the page it was opened from.

## D_open_paths — Why does a Shift+click on a path in a terminal open the file in the IDE tab, told to code-server through its sockets?

Claude Code names the files it made, above all pictures in its temp folder, as plain text. To see
one, the user copied the path, went to the IDE tab, pressed Ctrl+O and pasted it. Shift and a click
do that now, as on a web address (`D_terminal_links`), and Horda shows the IDE tab of the terminal's
group, which it opens if the group has none. That is Horda's to do (`D_purpose`): code-server opens
the file, but only Horda knows which tab belongs to the terminal. The owner's call, 2026-12-20.

**What counts as a path:** text from the root, in some folder there, or from `~/`, or a relative
one, found by how it looks; a line after it, `:42`, is where the editor goes. Only the VM knows
whether the file is there, so Horda asks it after the click, with the name as base64, and a toast
says if it isn't. That also settles a path that Claude Code wrapped itself, with a margin: Horda
asks for the two lines read as one, and then for the line alone. Why no popup first, as for a link
that a program set: the file opens in the VM that named it, in an editor that the VM shows anyway,
so a misleading one costs nothing. So a link that a program set to a `file:` address opens there
too, with Shift at once, and never reaches a program on the client machine, where it would name
another file.

**From which folder a relative path goes** is a guess, and `horda/links.py:12` is what compilers,
grep and Claude Code print most. So the VM looks in the folder that the terminal's program is in
now, tmux's `pane_current_path`, then in the project's, and in the one that the shell started in,
and the first that has the file wins. Text with a slash counts, and a name with an extension; far
more looks like that than is a file, `and/or` above all, so the pointer is a hand there too while
Shift is held, and a click says that there is no such file. Why not ask the VM first, as the pointer
comes: that is an ssh for every word that it passes. A bare `Makefile` is no path: every word would
be one. That relative paths open at all is the owner's call, 2026-12-22.

qtermwidget looks for addresses, not for paths, so Horda finds them in the text itself, laid out
cell by cell as for the links (`horda.ui.qtermwidget.screen_rows`), and draws the line under one
itself, over what qtermwidget painted, while Shift is held. The hand says only that there is a path;
the line says which text it is, whether `:42` is part of it, and that `and/or` was taken for one. It
is only under the pointer's own line: whether a path goes on in the next one only the VM knows, and
the first word of a sentence there would be underlined too.

**Why through code-server's sockets.** Each of its windows has one that takes the file as JSON,
which is how `code-server <file>` works in a terminal, and code-server says which window shows a
folder (`R_code_server_windows`). `curl` in the VM sends it, over the terminals' connection, with all
names on its stdin. Why not keys sent to the page, Ctrl+O or Ctrl+P and then the path: where the user
gave the key to another command, as IntelliJ's keys do, the path would be typed into whatever has the
focus, such as the file being edited. The owner's call. Why not an extension: nothing of Horda's is
installed in a VM. Why not the page's JavaScript: VS Code's commands are in there, but its module
doesn't give them out. Why not the page's address, which can name a file to open: the page loads
anew, and the window's other editors are gone, an unsaved one among them. Why not `code-server
<file>` itself: it picks the window by the file's own folder, so a picture in `/tmp` opens in
whichever window came last, and it fails on a name with a `#`.

**Why the search for the window is as long as it is** (`horda.opening.find_window`). code-server
names the newest of the windows that show the folder or one above it, so for a worktree inside its
project it may name the project's; and after a resume, when every page comes anew, which is newer is
chance. With no such window it names any. Horda tells these apart by an entry of its own, which it
puts into code-server's list for the length of one `curl`, and looks past a window that hides
another by having that one's entry show nothing for as long. The list is in code-server's memory
alone, and as it was afterwards. Why not go by the tabs that Horda has: a window stays listed for
hours after its page is gone, also from Horda's last run, and the user's own browser may have some.
That is also why a tab that is yet to load looks first which window the folder has, and then waits
for another. What stays: a click within seconds of a page's coming back, as after a resume, may go to
the window before it, and nothing opens; the next click does.

These requests are code-server's own, not documented, and may change with it: then a bar above the
page says what went wrong, and Ctrl+O is still there.

## D_rectangle_copy — Why does a drag with Ctrl and Shift select a rectangle, and why does its copy lose the margins that its lines share?

What a terminal shows often stands in columns: code that an agent printed indented, a table, line
numbers beside a file. A rectangle takes one column without what stands beside it, so a drag with
Ctrl as well as Shift selects one: VTE and Alacritty select a rectangle with Ctrl, and Shift takes
the mouse back from tmux for any selection (`D_terminal_links`). Why not qtermwidget's own keys,
Ctrl+Alt+Shift: nobody would find them, the owner's call, 2026-12-21; and no setting changes them,
while its Ctrl and Shift copy the lines run together as one (`R_qtermwidget`). So Horda adds Alt to
such a press, and qtermwidget draws its own rectangle.

The copy keeps what is within the rectangle and loses its margins: a drag is never exact, so the
left edge lands somewhere in the indent, the right edge past the lines' ends, the top and the bottom
on blank lines. Each line loses the spaces at its end, all lose the indent that every line with
text shares, as Python's `textwrap.dedent` does, and the blank lines at the top and the bottom go.
An indent within stays, and a blank line between paragraphs. A wide character that the left edge
cuts in half is a space, so that the lines' columns stay. Why not qtermwidget's text: it keeps the
spaces at the lines' ends, leaves out a wide character's right half, which would move its line by a
column, and runs a line that wrapped on into the next (`R_qtermwidget`); Horda makes the text from
the cells that the screen shows, `horda.terminal.rectangle_text`. Why only a rectangle: a selection
that runs from line to line starts mid-line, where the user pressed, so its first line's indent is
not the others'.

## D_terminal_tmux — Why is a terminal a tmux session, why does it take only Horda's tmux keys, and why does closing its tab end it?

Unless the user picked herdr-core (`D_herdr_core`), a terminal tab shows a tmux session in its VM, one
session a tab, so the shell and the agent in it outlive the connection: a suspend of the client
machine, a crash of the network, Horda's own end.
Horda makes the session first, without a terminal, and then attaches to it, at first as at every
later connection; that way it knows a session that is gone, after a restart of the VM, from one that
was never made, and says so instead of making another one. Horda's tabs list the sessions, so tmux's
status bar is off; its mouse is on, as the wheel would otherwise not scroll back at all: tmux keeps
what scrolled off, not the terminal, see below, and the wheel scrolls back through it
(`R_tmux_scrolling`).

The session takes only the keys of `horda/tmux.conf`, a key table that it names, without a prefix:
tmux's own keys, and those of the user's config, open windows and panes that no tab shows, and
`switch-client` shows another session in the tab, one that another tab shows already (`R_tmux`).
In the table are the wheel, the mouse's selecting, and Shift+Page Up and Shift+Page Down, which
page back and on as in Alacritty. Every other key goes to the
program in the session. The user's options still hold: the history's length, copy mode's keys, the
colours. Why not `unbind` tmux's keys: they are its server's, so the sessions made by hand would
lose them too. Why not a tmux server of Horda's own, `tmux -L horda -f horda.conf`: it would leave
out the user's options, `tmux ls` in the VM wouldn't list Horda's sessions, and Horda wouldn't find
those made by hand. A session made by hand keeps the table once a tab showed it, also when attached
elsewhere, as it keeps its status bar off. Typing `tmux new-window` in the shell still works: only
the keys are gone.

When Horda starts, every session in every running VM gets a tab, also one made by hand: the owner
reaches the VMs only through Horda, so a session without a tab would run on out of sight. A VM that
is off has none, as they ended with it, so none is started for this. A session that Horda didn't
make is named by its id, which only tmux gives out; its name and its folder are the VM's words, shown
as text. At most 30 a VM: a VM could make Horda unusable with thousands.

The same goes for a session made elsewhere while Horda runs, as on a phone (`D_herdr_core`): Horda lists
them again as its window gets the focus back after more than a second, and as Projects is shown. That
is when the user is back from where they made it. Why not all the time, or herdr-core's events: a
question to each VM every few seconds, or a connection to each that stays, for what happens a few times
a day; and it would be herdr-core's alone. A session gets one tab in a run of Horda's, or until the
user picks another keeper: a list may be older than the closing of a tab, whose session it still has.

Closing the tab ends the session, after asking if something other than its shell still runs in it;
quitting Horda only detaches. Before shutting a VM down, the owner closes its tabs, and sees on the
way what still runs. Why not detach on close: the close button would close nothing, and
sessions would pile up out of sight. A lost connection connects again by itself, at once and then
less and less often, and every terminal connects again at once when the client machine wakes up
(`R_logind_sleep`): ssh takes up to 15 seconds to notice that a connection is dead.

Why one session a tab rather than one session for all, or one per project, with a tmux window a
tab: a session has one current window for all the clients attached to it, so every tab would show
the same terminal; a window whose shell ends leaves its clients showing another window, so its tab
would show another terminal instead of closing; and tmux's own keys would move between the windows
behind the back of Horda's tabs (`R_tmux`). A grouped session for each tab has a current window of its
own, but that is a session a tab again, with a list of windows shared besides.
Why not tmux's control mode (`-CC`), with which iTerm2 shows tmux's windows as tabs of its own: Horda
would read what the VM prints, on the client machine, as a terminal does, which `D_terminal_escapes`
rules out. Why not let the terminal keep what scrolled off, as qtermwidget could, with tmux drawing
on the normal screen (`smcup@:rmcup@`): tmux redraws the screen rather than passing the output on, so
the history gets none of a fast output, and the whole screen once more at every attach
(`R_tmux_scrolling`). So qtermwidget's history is off with tmux.

## D_herdr_core — Why may herdr-core keep the terminals in place of tmux, by one switch for all of Horda, and what does the terminal do itself then?

For the phone (the owner, 2026-12-24): Herdr Mobile shows the terminals that herdr-core keeps, and no
others, and nobody writes such a client for Horda's tmux sessions. A standard piece grows by itself:
others write clients for herdr-core, and Horda gets them for nothing. It also passes on what a
program says it does on every distribution, where tmux does from 3.9 on alone (`D_program_status`).

**tmux is the default,** for whoever needs neither: a distribution packages it, while herdr-core is one
more download to trust, in each VM, signed by nobody (`R_herdr_core`). Installing it is the user's, at
a version that the user picks, as nothing of Horda's is installed in a VM; the manual has the steps,
and that `loginctl enable-linger` is one of them.

**One switch for all of Horda, never a mix,** and it can be turned only while no terminal is open: a tab
belongs to the program that keeps its session, and a list of both would show the user two kinds of
terminals that look alike, only one of which is on the phone. What the other program keeps runs on
unseen, and is there again after switching back.

What `horda/shell.py` says to tmux, `horda/herdr.py` says to herdr-core, by the same names, and
`horda/keeper.py` picks one; the tab knows neither. A terminal is found by a label with Horda's mark
rather than by a name, which is for people: `hc ls` shows it. The scripts go as base64 whole, as they need
quotes to read herdr-core's JSON with `sed`; there is no `jq` to count on. Why not its API, which
tells every change as it comes, instead of asking: Horda would keep a connection to each VM for what
it asks now and then, and a second way of doing all that tmux needs asked.

**The terminal keeps what scrolled off,** as herdr-core passes on what the program prints as it is, and
prints its history first at each attach, which begins with emptying the terminal's own. So qtermwidget's
history is on, the wheel and Shift with the page keys scroll it, as far as they do under tmux, and the
mouse selects without Shift. What is under the pointer and what a rectangle holds is read a line at a
time through qtermwidget's selection, exact however the lines wrapped (`R_qtermwidget`). The price: while
running text is selected, reading would let go of it, so the pointer is no hand over a path then.
Why not a history only while the user scrolls back, in a second terminal: nothing needs it.

**Ctrl+^ never reaches herdr-core:** it takes some Ctrl chord for leaving the terminal, which in Horda is
of no use, as quitting leaves them all. Its default, Ctrl+\, is how a user quits a stuck program;
Ctrl+^ few programs use. The attach reads a config folder of its own for that, so the user's stays as it
is, and Horda drops the key, typed or pasted.

**What is lost:** a bell rung while nobody is attached, which herdr-core keeps nowhere (`D_bell`). And a
program that ends without taking its status back leaves it on its tab until the next one or the next
attach: herdr-core drops it, but tells no terminal.

herdr-core runs in the VMs alone. The phone gets to all of a host's VMs by horda-herdr, a program on the
host that is a Client of the Gateway of its own, as Horda is; why it is so, and not a herdr-core on the
host that joins the VMs', nor a port for each VM, nor a port that Horda opens, is in its repository,
https://github.com/mvysny/horda-herdr, `design/decisions.md`. **Why doesn't Horda reach the VMs through it
as well:** Horda is in each VM through the Gateway already, and needs more there than terminals:
code-server, files, worktrees; and horda-herdr would no longer be optional. The two meet in the VM's
core alone, and in the labels of a terminal that Horda made (`horda/herdr.py`), by which the phone's
spaces are Horda's groups of tabs.

**Lingering is the user's to turn on, and Horda says so** where it is off, once for each VM as it makes a
terminal there: else the terminals end soon after Horda does (`R_herdr_core`), which is what a keeper is
there to prevent. Why doesn't Horda turn it on: it takes root on Fedora, and is a change of the VM.

## D_terminal_folder — Why does a new terminal look in the VM for its folder rather than hear it from the shell?

A terminal opens in the folder that the tab it was opened from shows, and from a terminal where that
terminal's shell is now. From Projects, it opens in the folder of the row that has the focus, or
for a VM's row, and its Terminal button, in the VM's home folder: where the owner looks after the
VM, and where a script there may call its neighbours as `./other`. Each session's shell has a mark of Horda's own in its environment, and the
new terminal's command looks in the VM for the oldest process with that mark, which is the shell, and
goes to its folder (`R_shell_folder`). Where the shell is never leaves the VM, and the command holds
nothing of it. Why not the folder that the shell reports (OSC 7), which Horda could read from what
the shell prints, as it reads the title: fish 4 reports it, but bash only with VTE's script in the
VM, a desktop package, and with `VTE_VERSION`, which ssh doesn't pass on, so Horda would depend on
how each VM is set up. That folder would also be the VM's word, so it would have to go into the
command as base64 as well. Why not the folder of the program the shell runs, as tmux does: an agent
stays where it was started, and a build tool's folder would be a surprise. Why not ask the VM over
a connection of its own: one more ssh for each terminal, and the answer would again be the VM's
word.

A code tab's folder, from the page's address or from the list of folders, comes from the VM and
has to go into the command: the one exception to the invariant that the VM's words never become part
of one. It goes as base64, in which no shell reads anything, and `base64 -d` decodes it in the VM.
Why not quote it: the login shell may be bash or fish, and they quote differently. Why not allow only
harmless characters: a folder named `shop & co` would open in the home folder. Why not an
environment variable through ssh's `SetEnv`: sshd takes only those that its `AcceptEnv` lists.

The title names the folder where the first terminal started, and keeps it: Horda doesn't know where
the shell went.

## D_lazygit — Why is lazygit a terminal tab whose session runs it in place of the shell, found by the login shell?

code-server's own source control is too weak for reviewing what an agent changed, and Horda never
looks inside its tabs, so it has no diff viewer of its own: it opens lazygit, a program in the VM.
Alt+T and then G open it in the tab's group, right after that tab (`D_tab_groups`), in the folder
where Alt+T and then T would open a terminal (`D_terminal_folder`, `D_keys`). A terminal from its
tab opens where lazygit is: the repository's top folder (`R_lazygit`). Why lazygit and Claude Code alone
(`D_claude`), rather than a program that the user names: Horda has no config file, and a program by
its name keeps the command Horda's own words.

Its tab is a terminal's, and its session is made as a terminal's is (`D_terminal_tmux`), so it
connects again after a lost connection or a suspend, a half-written commit message survives both,
and the tab comes back when Horda starts again. The session is named `horda-git-` and the mark, so
that Horda then knows it for lazygit's and gives it lazygit's icon; a session named so by hand gets
only that icon. Why not `ssh -t web lazygit` without tmux: a lost connection would end lazygit and
the message, and the tab would need a second way to connect.

lazygit takes the shell's place in the session: `q` ends the session and closes the tab, as a
shell's `exit` does, and closing the tab asks only if lazygit started something, such as an editor
for a commit message, as idle lazygit runs nothing (`R_lazygit`). tmux gets it as several words,
which it runs as they are; one word would leave `$SHELL -c` around lazygit, and closing would
always ask (`R_tmux`). The words are `"$SHELL" -l -c "echo; exec lazygit"`: lazygit is often in
`~/.local/bin` or `~/go/bin`, which only a login shell puts on the PATH, as Ubuntu's `~/.profile`
does, and not the `sh` that runs Horda's commands; the login shell then gives its place to
lazygit. bash, fish and zsh read these words alike. Before the session is made, the same login
shell is asked for lazygit, so that a VM without it says so in the tab's banner, which names the VM
and tries again once lazygit is there.

The pane stays when lazygit fails (`remain-on-exit failed`): lazygit that ends at once, as without
git or with a broken config, would otherwise close its tab before what it said could be read. tmux's
own line scrolls the pane up by one, so the empty line that `echo` prints keeps lazygit's first line
in sight (`R_tmux`). Why not `lazygit -p` and the folder: it refuses a folder inside the repository,
where lazygit run from that folder finds it (`R_lazygit`).

lazygit's copying to the clipboard and its opening of links in a browser don't reach the
client machine: qtermwidget doesn't take the one (`R_qtermwidget`) and the VM has no screen for a
browser. They stay off, as every terminal's do (`D_terminal_escapes`).

## D_claude — Why does Alt+T C open Claude Code in a tab as lazygit's is, another each time, with nothing of Claude Code's own but its name and an icon?

Claude Code is what the terminals of a project mostly run, so it gets lazygit's way in: Alt+T and
then C, in the folder where Alt+T and then T would open a terminal (`D_keys`). Its
session is made as lazygit's is, for the same reasons (`D_lazygit`): the VM's login shell finds
`claude`, often in `~/.local/bin`, and gives its place to it; a VM without one says so in the tab's
banner and tries again; the pane stays when it fails at once; Claude Code's end, as after
`/exit`, closes the tab. The session is named `horda-claude-` and the mark, so that its tab is
Claude Code's again when Horda starts again.

Another with each C, as terminals: agents work side by side in one project, each on a conversation
of its own, where lazygit shows one repository however often it is opened. Each tab comes right
after the tab it was opened from (`D_tab_groups`), and shows Claude Code's title as a terminal does.
From a folder's row in Projects, C opens it with no code-server beside it, to chat right away; a VM's
row has no C, as it would run in the home folder.
Closing one asks only if Claude Code started something, a command or an MCP server; an idle one's
conversation stays in the VM, and `claude --continue` takes it up again.

Claude Code starts as it is: what it may do without asking is its own setting in the VM, such as
its auto mode, not Horda's. Why not a mode that asks nothing, as the VM is the sandbox: the VM may
still hold a token that can push, which only its owner can weigh (the owner's call, 2026-12-17).
Whether it works or waits for the user comes from what it says, as any program's does
(`D_program_status`): nothing of Claude Code's own, so another agent is a word, a letter and an
icon more.

Why no Alt+T O for OpenCode: nobody has asked for it, and `opencode` typed into a terminal does
nearly all of it. Its tab shows whether it works or waits as Claude Code's does, and only the letter
and the icon are missing. It also starts in more VMs that way: on Ubuntu, OpenCode's installer
leaves it where bash finds it in a terminal, but not as the login shell that Horda would ask
(`R_opencode_path`). It was built and taken back on 2026-12-17, commit `ba78d21`, from when the menu
was Alt+A. To be looked at again once somebody wants it. The owner's call, 2026-12-30.

The icon is Horda's own, an asterisk as Claude Code puts before its title, not Anthropic's. A
terminal where Claude Code was started by hand gets it too, while what the program says names
itself `claude-code`: a name from the VM chooses among Horda's own icons, and brings none, so a VM
can at most give a tab Claude Code's icon, as a session named by hand gets lazygit's.

## D_skills — Why does Alt+T S open the first folder of skills that the VM has, rather than let the user find it in Projects?

Whoever works with coding agents edits their skills all the time, from whatever project shows that
one is wrong. The folder is the user's own in each VM, often a git repository, so it opens as any
project does, with the first tab that the preferences say (`D_first_tab`), and S again goes back to
it. But Projects can't find it: it lists nothing hidden, and listing `~/.claude` and its like would
bring caches and logs along (`D_projects`). A key costs less than an exception there. For the same
reason it isn't in Recent, which has what Projects lists. The owner's idea, 2026-12-31.

Each agent has a folder of its own, and most also read `~/.agents/skills` (`R_skills_folders`). Horda
asks the VM for a fixed list, `horda.skills.FOLDERS`, and the first that is there wins: Claude
Code's, then the shared one, then the others' own. Why not ask which one, where a VM has two: a
question each time, for a case that is rare, as those who use two agents share the skills between
them, with a link or in the shared folder. Why not make the folder where there is none: only the
user knows which agent they use, so a toast says where Horda looked.

What the VM answers is only compared with the list, so it can't name another folder. The answer
takes a moment; if the user left the tab meanwhile, nothing opens, as with a file's path
(`D_open_paths`). A project's own skills, its `.claude/skills`, are in its tree already.

## D_orca — Why does a VM's row open the page of its Orca, why does Horda make the link that pairs it, and why does the user install it?

Orca (`R_orca_serve`) is an IDE for agents that runs as a server and shows itself in a browser, so in
a VM it is what code-server is: a program that does what programming needs, and that a tab shows
(`D_purpose`). `D_own_launcher` turned it down as the app on the client machine that reaches into
every VM; here each VM has one of its own, which knows of no other. The owner's idea, 2026-12-25.

**Why Horda makes the link.** Orca's page is paired by a link with a secret, and connects to the
address in that link, whatever address it came from. The one that Orca prints names Orca's own port,
where Horda leads another here (`D_app_ports`), so that page opens and can't connect. So Horda asks
Orca over ssh for a link to Horda's port, and the user has nothing to copy. The page takes the
secret, makes a key that it keeps in the VM's browser profile, and needs no link after that. The key
goes with the page's address, so Horda remembers at which port each VM's page was paired
(`horda.orca.Pairing`): a link at each opening would work, but leaves more devices in Orca's
list each time. Only the page knows whether Orca still lets it in, and Horda doesn't look inside:
Pair Orca Again in Alt+T's menu makes a new link. That line is there in Orca's tab alone, and last, so
that every other action keeps its place (`D_keys`).

**What the link may do.** It is a shell in the VM, as code-server's password is
(`D_code_server_password`): it comes over ssh, goes into Horda's own tab and is kept nowhere. Of what
the VM answers, Horda takes only what follows the `#`, checked to be URL-encoded text; the address
before it is Horda's. The page has no more reach than code-server's: Chromium's sandbox, no
downloads, links as in `D_links`, but an app at the VM's `localhost` opens as from a terminal
(`D_terminal_links`), as nothing passes it on.

**Why a tab and not the normal browser,** where an app of the VM's opens: the browser keeps Ctrl+N,
Ctrl+T and Ctrl+W, which Orca uses, and would get the link as an argument of `xdg-open`, which the
other users of the client machine can read. The owner's call, 2026-12-25.

**Why the user installs it,** with the manual's commands in a terminal of the VM: it keeps them in
charge, as with code-server and tmux, and Horda would have to guess the package manager and pass on
sudo's question (`D_vm_upkeep`). The owner's call, 2026-12-25. Those commands set `--bind 127.0.0.1`,
as Orca listens to every machine otherwise; one that does gets the toast of `D_exposed_code_server`.
A tab whose Orca doesn't run says the command that sets it up, and says apart that Orca is starting,
which takes it up to half a minute.

**Where it is.** The button is in the VM's row and not a line of Alt+T's menu, and the tab in the
VM's own group, one for each VM: Orca shows all of its projects, and no address of its page opens
one. The row has the button only if the VM's login shell finds Orca, as for lazygit (`D_lazygit`):
asked as the VM first lists its folders, and again each time the user goes from a terminal of that VM
to Projects, as that is where they install it. Why not at every look at Projects: that is a request
to each VM without Orca. Its tab doesn't come back when Horda starts again, as no session in the VM
tells of it.

Orca's own terminals, agents and worktrees stay its own: no tabs, bells or statuses of Horda's come
from them (`D_bell`, `D_program_status`), and its worktrees are in `~/orca/workspaces/`, not where
Horda and Claude Code have theirs (`D_worktrees`).

**Why it is experimental and stays as it is.** It works with the Orca that a VM has or it doesn't:
Horda doesn't follow Orca's changes, and nothing is built on top, such as giving Orca a folder's
project or bringing its tab back at a start. The manual and the button's tooltip say that it is
experimental. The owner's call, 2026-12-30.

## D_worktrees — Why does Horda make a worktree with git in `.claude/worktrees/`, and delete one only when asked to?

An agent in a worktree of its own leaves the project's folder alone, so several work on one project
side by side, and each worktree is a group of tabs (`D_tab_groups`). Until Horda had a way to them,
`claude --worktree fix` in a terminal made one that no key led to: Projects leaves hidden folders
out (`D_projects`), and Alt+T and then I shows the terminal's group's code-server, the project's. So
Alt+T and then W opens a worktree, or makes it, and D deletes it with its tabs. The owner's calls,
2026-12-18.

**Where and how it is made.** In the project's `.claude/worktrees/`, on the branch `worktree-fix`:
git has no place of its own for them, and that is Claude Code's, so each finds what the other made
(`R_git_worktrees`). Horda knows no others: the path alone then says whose a worktree is, also
before git was asked, for the order of the groups and so that D never reaches a project. One beside
its project, as VS Code makes them, is in Projects like any folder. Why git rather than
`claude --worktree`: it needs no Claude Code, and Claude Code deletes a worktree that it made, or
offers to, when it ends, with code-server still open in it. That gives up `.worktreeinclude`, by
which Claude Code copies ignored files such as `.env` into a new one.

It starts from the commit that the tab's folder is at, where Claude Code starts from the remote's
default branch and so leaves out what isn't pushed. The project is the group's, wherever a
terminal's shell went, as everything of a tab's is its group's. The worktree opens with what a
project opens with (`D_first_tab`), and the menu's letters work from there. Why not Shift+C for
Claude Code in a worktree, and the like: every letter would want its second, and each would ask for
the name again.

**Deleting.** D asks first, always, as git deletes ignored files without a word, and says what else
goes: files that aren't committed, commits on no branch, what still runs. `--force` only if it said
so; should an agent write another file meanwhile, git then refuses. The tabs and their sessions end
before the folder goes, as git deletes it under a running program too. The branch goes if
`git branch -d` finds it merged; else it stays, and W with its name takes it up again. That keeps a
branch that was merged by squashing, which to git looks unmerged.

**Asked by itself once the last tab closed.** The owner's call, 2026-12-22: no tab leads to D any
more then, and worktrees that are done with pile up unseen. It asks whether or not all is merged,
and says which: what isn't may be given up all the same. Merged is what the project's own worktree
has checked out, so a branch that was only pushed isn't, nor one merged by squashing. The VM is
asked first, and the dialog comes only if there is something to delete: not for a worktree that is
gone, as an agent may have deleted its own, nor for a locked one, nor if the VM doesn't answer, as
the user asked for nothing. Nor if the user went on to a menu, a dialog or a new tab of the worktree
meanwhile, or if a session ended by itself in a tab that isn't shown: the question would take the
keys typed elsewhere. Enter keeps the worktree.

Why not close the tabs of a worktree that was deleted elsewhere: Horda would have to ask every VM
again and again whether the folders are there, and an agent that deletes its own worktree once its
branch is merged would lose its last words with its tab. Its programs fail soon enough; Close
Project closes them, or D, which then finds the folder gone. Why not move a terminal to the
worktree's group when `claude --worktree` runs in it: a tab stays in its group wherever its shell
goes.

## D_files_tab — Why does Horda copy files in a tab of its own, as a commander does, rather than leave it to a file manager on the client machine or to a program in the VM?

Copying a file between the client machine and a VM needs both sides, and a program in the VM has only
the VM's, so no tab that shows one can do it: until then it took `scp` by hand. The owner's call,
2026-12-18, and so are the shape and the limits below. Tidying up a VM's home folder comes along
with it, which code-server is poor at.

**The shape** is Krusader's, two panes of plain lists, hidden files among them, and the F keys. The
tab belongs to one VM, as every other tab does. The left pane is always the VM's, so the hands
learn which side is which; the right one is the client machine's, where it was last, and turns to the
VM and back. A pane's title bar is in the VM's colour, or grey for the client machine, and only
outlined for a VM with no colour, as deleting on the wrong side is the mistake to guard against. It
opens no file and edits none: opening is how something from a VM would reach a program on the client
machine. F3 shows a file's text, to see whether it is the right one; a terminal is Alt+T and then T,
in the folder of the VM's pane. Why not both panes local: Krusader does that, and far more. Why not a
pane for any VM: two VMs have no way to log in to each other, and Horda gives them none
(`D_vm_keys`), so each copy would go through Horda, and the tab would belong to no VM; two copies by
way of the client machine do the same.

**F8 deletes for good, in either pane,** once the user said yes to a question that names the side
and the folder: the owner's call, 2026-12-20. A VM has no Trash, so the key does the same in both.

**While it copies, a card lies over the panes,** for that tab alone: a `QDialog` would hold up every
tab. So one copy at a time in a tab, with no queue. Enter doesn't stop it, and at the question
whether to replace a file Enter skips: one Enter too many loses nothing. A file is written under a
name of its own beside its place and renamed at the end, so nothing ever has half of it. Stopped, or
with its tab or the window closed, it takes that away again, for which the connections stay up a few
seconds more, the host's too; where it can't, the card says so. That question may come minutes into
a copy, with the user in another tab by then, so it marks the tab as a terminal's bell does
(`D_bell`), and is the title of the desktop notification.

**The client machine stays out of reach.** The VM says what its files are called and how long they
are, and may lie. A name with a `/` in it is refused as the folder is listed, so none leads out of
the folder that the user copies to. Links stay behind, and the card says which, as one would lead
elsewhere on the client machine than in the VM; so do pipes and devices. No file from a VM is
executable here. Else a file keeps who may read and write it, both ways, less the umask: an ssh key
is nobody else's on the other side either. Nothing is
replaced without a question. A file that goes on past the length it had, and a listing without end,
are stopped.

**Between the client machine and the VM it speaks SFTP,** through the connection that the VM's
terminals share (`D_shared_connections`). A name is bytes with their length there, so the VM's words
never become part of a command, without base64 too (`R_sftp`). The client is Horda's own,
`horda.sftp`: Fedora has Paramiko, but it brings an ssh of its own, which would log in beside Horda's
and knows nothing of the host's checked key.

**Inside the VM, its own `cp` and `rm` do the work,** as fixed commands that take the names on
stdin, each ended by a NUL: nothing comes through the client machine, links go along, and a
`node_modules` is gone at once, where SFTP deletes a file at a time. A move there is a rename, over
SFTP, and between two of the VM's disks a copy, whose source goes once all of it is in its place.
Why not `mv`: between two disks it copies too, under the real name, where Stop or a full disk leaves
half a file; and under another name first, what was stopped may be the only whole copy, as `mv` was
taking the source away by then, so nobody could tell whether to clean it up. Stop ends such a command in the
VM too, by a mark in its environment, as a terminal's shell is found (`D_terminal_folder`).

**A thread of the tab's own does what waits,** `horda.worker`, one thing after the other. Everywhere
else a callback follows `process.ask`; but a copy walks folders inside folders, has dozens of
requests under way and asks the user in the middle, which as callbacks is a machine of states, and
as plain code reads from top to bottom.

Why not a tab that only makes the VM reachable for Krusader or Nautilus. Over sshfs, the VM's files
would be a folder on the client machine: a lost connection can hang whatever looks into it, a double
click opens a VM's file in a program on the client machine, and git run in there obeys the
repository's own `.git/config`, which can name a program to run. Over a forwarded port, the file
manager would log in again by itself and ask about each port's host key. Why not Krusader inside the
tab: on Wayland one program can't put another's window into its own. Why not Midnight Commander in
the VM, as lazygit's tab is: it has only the VM's side.

**What it doesn't do,** each accepted by the owner, 2026-12-30:

- Typing in the VM's terminals may lag while a big file is copied, which nobody has measured: they
  share one connection. One of the copy's own would help only in part, as all of a host's go through
  the host's (`D_shared_connections`); fewer requests under way (`sftp.AHEAD`), or a limit to the
  speed, would come first.
- Many small files are slow over a slow network: each takes about four round trips, one after the
  other.
- A copied file has the time of the copy, not its own.
- The tab doesn't come back when Horda starts again, as a terminal's does: it has no session in the
  VM to be found by.

## D_vm_upkeep — Why does a VM get a terminal in its home folder, rather than Horda updating the VMs itself?

The VMs need looking after by hand: their updates, a login, the dotfiles. Horda gives that a
terminal in the VM's home folder (`D_terminal_folder`), from Terminal in the VM's row or Alt+T
and then T on it in Projects, and knows nothing of what runs there. Why not updates of Horda's own, with when
each VM was updated last: an update talks to its user, with sudo's password, the package manager's
question before it goes on, what it upgrades and whether a reboot is due, so Horda would show a
terminal for it anyway, and guess which package manager each VM has. When a VM was updated last is
in its package manager's logs, which differ by distro, and reading them is looking inside the VM;
when the user last clicked says nothing of whether the update worked. A terminal suits an update
too: its session (`D_terminal_tmux`) outlives a lost connection, a suspend and Horda's end, and
closing its tab asks first while the update runs.

In a VM that is off, too: the tab starts it, says that it boots, and tries again every few seconds
until it answers, as a code tab does, so that a project can start with a terminal or Claude Code
wherever it is. What is typed meanwhile is dropped, as a command typed into a terminal that isn't
there would otherwise run a minute later. Why not a terminal in every
VM at once, from the host's `⋮`: the owner looks after one VM at a time. Why no terminal on the host
itself: the owner reaches the host with plain ssh.

## D_bell — Why does a bell mark its terminal's tab until the tab is seen, rather than Horda reading the title that the agent sets?

An agent works in its terminal for minutes and then waits for the user, for a permission or the
next prompt, while the user is in another tab or another app. A program in the session that rings
the bell puts a bell on its tab, after the title. Claude Code rings one when it waits only if told
to, with `preferredNotifChannel` set to `terminal_bell` in the VM, which the manual says
(`R_claude_code_bell`).

A bell only tells, as a title does, so it may reach the window (`D_terminal_escapes`). Claude
Code's title, shown in place of the tab's own (`D_tab_tree`), says more, whether it works or waits, by a
glyph before its words; but Horda shows the VM's words and never reads them, and that glyph's
meaning is Claude Code's to change, as it did in 2.1.228 (`R_orca_status`). A bell is any
program's: a build that ends with one marks its tab too. Where the VM's tmux passes on what a
program says it does, the tab shows more, and the bell stays beside it (`D_program_status`). Files
puts the same bell on its tab when a copy asks something (`D_files_tab`).

The bell stays until the tab is seen: shown while Horda's window, or a dialog or menu of it, has
the focus. So a bell in the tab that is seen marks nothing, such as bash's when a completion finds
nothing; and one in the tab that is shown while another app has the focus stays until Horda's
window has it again. However often it rang, it is one bell. While Horda's window doesn't have the
focus, a desktop notification tells of it too (`D_bell_notices`).

tmux passes the bell on only as three of its options allow, which a user's config may set
otherwise (`R_tmux`); Horda sets them for its sessions as it attaches, as it turns the status bar
off. A bell rung while no Horda is attached, as while Horda is closed, tmux keeps as a flag that the
next attach clears, and rings no client for it (`R_tmux`). So the command that attaches reads the
flag just before and rings the terminal itself (`shell.attach`): to Horda it is a bell like any
other, with its notification, though mostly titled with the folder's name, as the tab is until tmux
has sent the title. Why not read the flag with the list of sessions: that is read as Horda starts,
not as a lost connection comes back. One rung while tmux still counts a dead connection as
attached, as early in a suspend or after the network went down, is lost: tmux rang that one, and
keeps no flag. Why not detach the terminals as logind says that a suspend comes (`R_logind_sleep`),
so that tmux keeps the flag: to be in time, Horda would have to hold up every suspend with a lock
of logind's, and a user who wakes the computer looks through the tabs anyway (the owner's call,
2026-12-18). herdr-core keeps no bell: one rung while no Horda is attached is lost, but the status that
the program reports isn't, and says more (`D_herdr_core`).

## D_bell_notices — Why does a bell show a desktop notification only while Horda's window doesn't have the focus, through `org.freedesktop.Notifications` rather than `Gio.Notification`?

The bell on a tab tells only a user who looks at Horda's window, and an agent waits while the user
is in another app (`D_bell`). So a bell rung while Horda's window, or a dialog or menu of it,
doesn't have the focus shows a desktop notification too: titled as the tab is, with the tab's
tooltip under it, on one line, which names the VM and the folder; one of Files is titled with what
it asks. While the window has the focus,
the tab's bell is enough. On until the user turns it off in the preferences: a user whose agent
rings wants to hear of it.

One for each tab, however often it rang, as the tab has one bell. All go once Horda's window has
the focus again, whichever tab it shows: the user is back, and the tabs show the bells. Taking one
back only once its tab is seen would leave notifications of what the window shows already. A click
on one shows its tab and asks for the focus with the token that came with the click, as for a
second start (`R_qt_webengine`).

Normal until the user picks critical in the preferences: GNOME holds a normal one back while the
primary monitor shows a full-screen window, such as a video, and shows it once the window leaves
full screen; a critical one comes at once, over the video and through Do Not Disturb, and stays
until it is closed or taken back (`R_gnome_notifications`). Which of the two interrupts the user
is the user's to say.

The freedesktop interface tells Horda of a click itself: a signal to Horda alone, with the token
for the focus before it, and its server forgets Horda's notifications once Horda leaves the bus.
GIO's `Gio.Notification` goes to GNOME Shell by another interface, which turns a click into an
action of the app's `GApplication` through GNOME Shell's own launching: one more way into Horda,
to an object it keeps only to be one Horda for each user (`horda/unique.py`).

The title, as the program in the terminal set it, is the VM's, and the server shows it as plain
text; the body is markup to GNOME, so it goes escaped (`R_gnome_notifications`). GNOME underlines
a web address in the body, as a folder's name might hold one, and a click on it opens the normal
browser, as a Shift+click on one in a terminal does (`D_terminal_links`).

## D_program_status — Why does a tab show what the program in it says it does, OSC 7501, rather than what Horda reads from its screen, its title or the agent's hooks?

The bell says that an agent waits only once, and only if told to (`D_bell`). OSC 7501 says all
along whether a program works, waits for the user, and why, or is done: the program tells its
terminal, with a sequence of its own (`R_program_status`). Claude Code, OpenCode, Codex and pi send
it, and so may a build. Like the bell and the title, it only tells (`D_terminal_escapes`), and it
is no agent's: Horda reads no screen, knows no agent, and a new one costs nothing.

The tools nearest to Horda guess instead, for each agent. Herdr matches the screen's last lines
and the title against rules for each agent and version, 17 regular expressions for Claude Code
alone; Orca installs hooks into each agent, and reads the glyphs of their titles (`R_herdr`,
`R_orca_status`). Reading a screen is looking inside a tab. A title's glyph is the agent's to
change, and Claude Code 2.1.228 changed it under both. Hooks go into the agent's own settings in
the VM, need a way from the VM back to Horda, and miss a cancel or a subagent's end, which is why
Herdr dropped Claude Code's.

herdr-core passes a report on as it is, and repeats the last one at each attach (`R_herdr_core`). With
tmux, the program in the tab is tmux, which passes on what the one in its pane says from 3.9 on: it
asks the terminal whether it knows OSC 7501 as it attaches, and once answered, sends the pane's
status, also one said while no Horda was attached, as after a suspend. Horda reads it out
of the bytes, `horda.terminal.StatusReader`, and answers the question with fixed bytes, the only
thing sent back; a report is checked as the spec says, its message plain text in one line, as a
title is. A tmux of 3.9 asks that before `CSI c` and before it draws; when either comes without the
question (`R_tmux_escape`), the tmux is older, and a toast says so for the first such terminal of a
run, as a VM's tmux stays as it is for months: 3.6a on Ubuntu 26.04, 3.7b on 26.10, 3.8 on Fedora
45. Why not
`allow-passthrough on` in the meantime: it would let any program in the VM send the terminal
anything past tmux, and Claude Code in an older tmux sends nothing to pass.

The tab shows an icon after its title, and the tooltip says it and the program's message: working,
a wheel that turns (`horda.ui.wheel`), or waiting for the user, while the program says so; done, or failed, until the tab is seen, as the
bell; nothing while it is idle, nor once it is done in the tab that is seen. When the connection
ends, so does what the program said, but done and failed, which wait to be seen.

Waiting is a speech bubble of Horda's own (`waiting-symbolic.svg`). Adwaita's
`dialog-question-symbolic`, a diamond with a question mark, looked like the � of broken text. Why not
the bell: it goes once the tab is seen, and waiting stays until the user answers; a program that does
both would show two. The owner's call, 2027-01-02.

The message is also on the tab, under the title, small, as a group's label may have a second line.
Claude Code's title is what its session is about, its message the step that it is at
(`R_program_status`), so one can't stand in for the other. It takes two lines at the most
(`tab_tree.MOST_UNDER`), as a step seldom fits on one of some 20 characters, and what is longer is
cut, with the tooltip to have it whole; the title keeps to one. The owner's call, 2026-12-31. The
row keeps its room for a shorter message until the program is done (`D_tab_tree`). In the strip only
the tooltip has it. The wheel takes eight steps a second, as agents work for hours, and only while it is shown:
each step has Qt put the whole window together anew. That took 2 to 3% of a core on Horda's own
thread, and with no GPU, 10 to 18% in all (2026-12-28, the tests' screen of 1000 by 800).

## D_projects — Why does the list of folders stop at a project, and put projects first?

What gets opened is a project: code-server, an agent or a build runs in its root. A folder that
holds `.git` or a build tool's file, such as `pom.xml` or `pyproject.toml`, is a project
(`folders.PROJECT_MARKS`), and the folders inside it aren't listed: of a home's 33,122 folders,
1,055 are left, 79 of them projects (`R_find_prune`). `shop` then finds `work/shop`, and not also
`work/shop/src/main/java/shop`. The price is a project's own folders, such as a module of a Gradle
build or a package of a monorepo: they are opened through the project, in code-server's file tree
or with `cd` in a terminal. A recent folder inside a project stays while the project is listed. The
outermost project wins, so a repository of samples is one project. The home is never one, also with
a `package.json` from an `npm install` there, which would hide every other folder.

Projects come first, then the other folders, each in fzf's order. Besides projects, what is left is
mostly folders that hold projects, such as `work/acme`, and documents; so `acme` puts
`work/acme/billing` above `work/acme`. fzf gives no line a weight of its own (`R_fzf_filter`), so it
searches twice: the projects, then the rest.

Among the recent folders that match, those in a running VM come first, also before a better match in
one that is off: Enter opens the first match, and would otherwise start a VM while the same project
waits in one that runs. The owner's call, 2026-12-20. Recent itself, with nothing typed, stays
newest first. The recent matches still come before all others, so one in a VM that is off comes
before a folder of a running VM that wasn't opened lately.

find doesn't go into a git repository at all. It can't tell what a folder holds before it goes in,
so this takes a `test` process at every folder outside the repositories, some 0.8 milliseconds each:
a home with ten thousand such folders takes 8 seconds rather than 0.1, one where nearly all is in
repositories is even faster (`R_find_prune`). Horda once walked everything and left out afterwards
what is inside a project, as that was faster; then one build's output in one checkout, with a link
that led to `/`, listed more than Horda takes, and the VM had no folders at all. A slow search beats
none: the owner's call, 2026-12-25. A project without `.git` is still walked, its build tool's files
printed as find meets them, and what is inside it left out by Horda: asking for each of those files
too isn't worth it for the few projects that aren't repositories.

Why not `.git` alone: a project that isn't a repository yet would drown in its own folders. Why not
build files alone: every language has its own, and a repository is a project whatever its language.

The VM says which of its folders are projects, so a VM could call all of them projects and put them
above another VM's matches. Naming its folders after what the user types does as much already, and
it still can't show a folder as another VM's.

## D_tab_tree — Why are the tabs in a tree at the left side, which one key collapses to a strip, rather than in the title bar?

Screens are wide and low, and what the tabs show wants height: a terminal, an agent's chat, the
IDE. So the tabs take a part of the width, where a row more or less costs the page nothing, and
there is no title bar: the tree has the window's whole height at the left, with Horda's name and the
window's buttons in its header, and the page has the whole height beside it (`tab_tree.TabTree`).

Until 2026-12-31 the title bar held the tabs, and wrapped them onto more rows, a group at a time, so
that every tab stayed in sight. A group that didn't fit in the rest of a row took a new one: 17 tabs
in a window of 1300 pixels took four rows, half of them empty, and the widest group was the least
width of the window. In mockups of 2026-12-31 with 19 tabs, in GNOME's fonts, a terminal had:

| Window | Under the title bar | Beside the tree | Beside the strip |
|---|---|---|---|
| 1500 by 900 | 166 columns, 42 lines | 138 columns, 50 lines | |
| 960 wide, half a screen of 1920 | | 78 columns | 101 columns |

The tree is 250 pixels wide at first (`tab_tree.TREE_WIDTH`), which leaves a title some 20
characters, and in half a screen that takes the terminal below 80 columns. So Alt+Q collapses it to a strip of 48
(`tab_tree.STRIP_WIDTH`), and expands it again (`D_keys`); so do the button in the header and a line in
Alt+T's menu. Horda remembers which, for its next start. Nothing is animated: the terminal beside
the tabs gets its new size once. The owner's calls, 2026-12-31, from the mockups.

- **Why not one row that scrolls,** as `Adw.TabBar` has (`R_adw_tab_bar`): it holds some
  seven tabs in 1300 pixels, and the others are out of sight. The tree scrolls too, but a window 900
  high has room for 19 tabs in six groups.
- **Why not shorter names or folded groups in the title bar:** both hide what one looks for, the
  agent's title or the tab itself, to save a row that the tree doesn't take.
- **Why doesn't it collapse by itself in a narrow window:** with a key for it, that would only change
  the layout behind the user's back. The owner's call, 2026-12-31.
- **Why no setting that brings the title bar back:** two layouts would each have to be right in
  every change to the tabs.

**Its right edge is dragged** to make it wider or narrower, as how long titles are, and how much the
page needs, differs from user to user; a double click there makes it 250 again. The edge is the
tree's own margin, 6 pixels (`tab_tree.MARGIN`): a splitter's handle would take them from the
page, or lie over a terminal's first column. The tree is no narrower than its header, and no wider
than half of the window or than the page's own least width leaves (`tab_tree.BesideTree`). Where that
is less than the user set, in a narrow window, the width that was set waits until there is room. The
page follows each move, as it does when the window's own edge is dragged, and costs no more: a step
took 16 ms of the processor with a full terminal beside the tree and 40 ms with a page, a step of the
window's edge 18 and 48 (2026-12-31, the tests' container, without a GPU). Horda keeps the width once
the button is let go. The strip has no such edge: there is nothing to cut.

**A group is a block in its VM's colour** (`tab_tree.Band`), its label first, then a row for each
tab. The folder's own name, `api`, is on the label, once, rather than on each tab, and the block's
colour says the VM. Two folders of the same name then look alike, which is rare among the projects
one works on: the tooltip tells them apart. The label is in semibold; a VM's own group has a
computer's icon before the VM's name, so that `web` doesn't read as a project of that name. A folder
inside a project, as a worktree is, has its label on two lines: the project's name, and under it the
folder's own, smaller and paler.

The colour is the group's rather than each tab's: a group's tabs are all of one VM, so each tinted
tab would say the same, and drown the label, which names the project. A VM without a colour has the
text's: a grey block. The block of the group whose tab is shown is deeper by a layer of 15%
(`tab_tree.SHOWN_TINT`): it says which project is shown, and the tab in the window's own colour, with
a line of the VM's at its left edge, says which tab. A project and its worktree, two groups of one
VM one under the other, then differ. Why not its label solid in the colour: at a glance it was taken
for the tab that is shown. Why not the other groups fainter: that fades every VM's colour, which the
blocks are for. The owner's calls, 2026-12-20 and 2026-12-21. The tabs have no tint of their own any
more, which set each apart in a row beside the next.

**A tab that isn't shown has a faint fill.** Without one, an icon on the band looked like nothing that
one could click, in the strip above all. In a light window the fill is the window's own colour
(`tab_tree.PAPER`), a paler version of the tab that is shown; in a dark one the text's
(`tab_tree.SHADE`), as there the window's own hardly shows on a green or a grey band, and takes the tab
that is shown its contrast. Under the pointer there is more of the same colour: the text's over the
window's made the tab look like the band again. Projects has the text's in both, having no band under
it. Why not an outline: a box around every row is busy. Why not a line between the tabs: that is a
list, not tabs. The owner's calls, 2027-01-02, from mockups of all four.

**A tab is a row:** its icon, its title, what its program does, the bell, its `×`, and at the right
end the digit that Alt takes to it (`D_keys`), where the digits stand in a column. Every kind of tab has
an icon, as the strip has nothing else of it. code-server's says `IDE`, lazygit's `lazygit`; a
terminal's says the title its program set, such as an agent's `✳ Claude Code`, or fish's folder
(`D_terminal_escapes`), and its folder's name while nothing set one. What is too long is cut, and the
tooltip has it whole. What an agent is at (`D_program_status`) takes one line or two under all that,
over the row's whole width: beside the wheel, the `×` and the digit it had some 120 pixels of 180,
too few for most of an agent's steps.

**Nothing moves under the pointer.** The `×` shows on the tab that is shown and on the one under the
pointer, and has its place in every row, or a title would be cut anew as the pointer passes. While
an agent works or waits for the user, its row only grows: it stays as tall as the most its messages
have needed, or the tabs under it would jump with every step. A shorter message leaves the room
empty, and the first line is where it is in a row of its own, so nothing in the row moves either.
Once the agent does neither, the row is as tall as it needs to be, and the tabs under it move up,
once a turn, as they moved down when it started. Until 2027-01-01 the row kept its room while its
tab was there: the empty lines under a title looked like a bug. The owner's call. At another width
of the tree, too, a row is as tall as its message needs there, and grows from that: the rows move
then anyway. A new title, of which a program may set many a second,
redoes its own row alone, and nothing if it looks the same: each time, Qt puts the whole window
together anew, at 50 a second half a core without a GPU (2026-12-31, the tests' container).

**More tabs than fit scroll,** with no scroll bar, as it would take the titles' width; the header
stays, so there is always a place to drag the window by, in the strip a gap left for that under its
button (`tab_tree.DRAG_GAP`). The tab that is shown scrolls into sight as
it is shown, and stays there as others come, but not once the user scrolled it out. A tab beyond an end
that rang the bell, or that waits for the user, puts its icon at that end (`tab_tree.Mark`): the tabs
are where one looks for that, and out of sight it would say nothing. Not one that is done or
works, which asks for nothing.

**In the strip** a tab is its icon, with its digit and what its program does small at the corners, and
a group two letters: `hg` for `horda-gateway`, `sh` for `shop`, and a worktree's of its own folder's
name (`tab_groups.monogram`). Two groups may have the same letters; the colour, the place and the
tooltip, which says in full what the strip leaves out, tell them apart. It has no `×`: a click meant
for the icon would close the tab. The middle button closes one there too.

Nor has it the window's buttons: one under the other, they pushed the tabs down by the height of two,
and the desktop has keys for what they do; Alt+Q brings them back. The owner's call, 2027-01-02.

While another window has the focus, all of it fades halfway into the window's colour
(`tab_tree.UNFOCUSED_VEIL`), as Firefox's tabs and GNOME's header bars do: Horda draws its own frame, so
nothing else would say that the keys go elsewhere. A dialog or a menu of Horda's doesn't fade it: the
focus is still Horda's, as it is for the bells. Why a veil and not paler colours in each tab: it fades
the text, the icons and the window's buttons alike.

The price is that Horda draws all of this itself: the click, the `×` and the middle button, and the look
of a tab. A click on a group's label shows its first tab, and from one of its tabs the next.

A right click on a tab shows it and opens Alt+T's menu beside it (`D_keys`), what can be done
there. The window's menu, which a right click on a title bar opens, has nothing for a tab; and
once it was closed by a click beside it, the tab took no more clicks (`R_gtk_drag`). The rest of
the title bar opened it in GTK's Horda; on Qt nothing does: Qt's `QWindow` can start a move or a
resize of the window, but has no call that opens its menu.

## D_maximized — Why does Horda start maximized, and forget the size that its window had?

As an IDE's, Horda's window is better the more room it has: terminals, the IDE and an agent's chat
all fill what they get, and the tabs beside them take what the user gave them, 250 pixels at first,
however wide the window is. So it starts
maximized, from its first frame, rather than small for the user to maximize each time. The owner's
call, 2026-12-31. It isn't maximized any more by its button, by a double click on an empty place, or
by dragging it to where the desktop says so, and is then 1360 by 800: beside a tree of 250 pixels,
Projects has the 1100 that its two columns need. A later start, or a click on a notification, brings a
minimized window back as it was.

Why isn't the size kept for the next start: whoever wants half a screen puts the window there with
one key of the desktop's, and a size of another screen would be wrong on this one. The tests open
the window at that normal size, smaller than their screen; mutter maximizes by itself one that takes
more than 80% of the screen (`R_headless_keys`).

## D_tab_groups — Why do the tabs come in groups, a folder's each, in an order Horda keeps?

The tabs one goes between all day belong to projects: a project's code-server, its lazygit, its
Claude Codes, and the terminals where its other agents run. While the tabs stood in the order they
were opened, a project's ended up apart, so the user dragged them together by hand. The owner's
call, 2026-12-17.

So each tab is in a group, for good: a folder's, its code-server first, then its terminals,
lazygit's, Claude Code's (`D_claude`) and the files (`D_files_tab`) among them
(`tab_tree.TabTree`, `tab_view.TabView`). Or
a VM's own: its terminals in the home folder (`D_vm_upkeep`) and from the root, and its Orca
(`D_orca`). A tab stays in the
group it was opened in: a terminal opened from any tab of `shop` is in `shop`'s group, also when
the shell it follows has gone to another project, and a `cd` later moves nothing. From Projects, a
folder's row opens in that folder's group and a VM's in the VM's own; a window that code-server
opens is a tab of its own folder's group (`D_links`).

In its group, a new tab comes right after the one it was opened from, as a browser's does: Alt+T
and then T, C or G, from a tab of the group. From Projects it comes last in the group, and so does
a tab that comes back after a restart, in the order their sessions were made: tmux keeps a tab's
group, not where it stood. Why not by kind, lazygit, then the Claude Codes, then the terminals, as
before: a Claude Code opened from the last terminal went far from it, right after code-server, and
a terminal opened beside an agent went to the end. The owner's call, 2026-12-17.

Closing the tab that is shown shows the one before it in its group, or the one after it there if it
was the first, as code-server is: the project stays in sight. Only with the group's last tab does
the tab before the group come, another project's or Projects. Why not the one after, as before:
the tab after a group's last is the next project's. That also takes a tab that was just opened
back to the one it was opened from.

The folders' groups come in the order they came, and keep their place while they have a tab; the
VMs' own come after them all, as they are looked at least and would take the first digits
(`tab_groups.arranged`, `D_keys`). Nothing moves a tab by hand. Why not dragging, or Shift+Alt
with the page keys, as before: grouping by project is what moving was for, and a tab moved out of
its group would fight the order Horda keeps; moving comes back only if it is missed.

A folder inside a project, as Claude Code's worktrees are inside theirs (`.claude/worktrees/x`),
has a group of its own, so that its code-server still comes first; it comes right after the
project's while that one has tabs; while it has none, as it came, and the project's other worktrees
right after it, so that no other project comes in between. Inside a project is by its path, among
the projects that the VM lists (`D_projects`), or by the worktree's own path (`D_worktrees`).

A terminal that comes back after a restart, from its tmux session, comes back to the group it was
opened in, which the session keeps in an option of its own (`shell.create`, `R_tmux`). Read back
from the VM, it is untrusted: it only finds a group, and the label shows it as plain text. Why not
the folder where the session started: the VM's projects may be listed after its sessions, so a
terminal started in `shop/src` would get a group of its own, or move once the list came. A session
without the option, from an older Horda or made by hand, goes to the group of the folder it started
in.

A folder's group that comes back so gets its code-server's tab too, in the background: the sessions
say which projects were at work (`Window._found`). It connects once it is first shown, so a start
costs no page for each project, nor Chromium before any is looked at. Why not keep the open code
tabs in the saved state: that is a second list of what is open, which may disagree with the
sessions, and a code tab of a VM that is off would start it. What that gives up: a project with
code-server alone doesn't come back, as Recent is two keys away, and one whose code-server was
closed while its terminals ran has it again. Not if projects open with something else
(`D_first_tab`): one step with Alt+Right would then start the IDE. Not for a session without the
option, which may have started anywhere, as in `shop/src`; nor for the VM's own group, which has no
folder to open; nor beside a tab that the group has already, as of a folder opened before the VM
listed its sessions.
The owner's call, 2026-12-18.

## D_first_tab — Why do the preferences say what a project opens with, and why does a project with tabs show its first?

A project opened with its code-server alone until 2026-12-22. But often the owner wants to chat with
Claude Code right away, in its terminal, and an IDE that comes up beside it starts to index and
compile, which gets in the agent's way. So the preferences say what a project opens with: the IDE,
as before, a terminal or Claude Code (`horda.first_tab`, `Window._open_project`). It is the usual
choice, and the menu's I, T and C on the folder's row in Projects are for the other times
(`D_keys`). Why not a choice for each project: a list to keep, for what one key does. The owner's
call.

It counts wherever Horda opens a project of itself: from Projects, and a worktree with W, where an
agent is most likely wanted at once (`D_worktrees`). And if it isn't the IDE, no code-server comes
back beside a project's terminals either (`D_tab_groups`). Not where the user asked for the IDE: a
folder that code-server opens in a window of its own (`D_links`), a file's path clicked in a terminal
(`D_open_paths`), or I.

It is the first tab and no more: a project that has tabs shows its first one, whatever that is.
Otherwise each Enter on a project would start another Claude Code, as each C does. So an IDE that was
closed doesn't come back by opening its project, as it did, but with I.

A VM that is off starts all the same, and the terminal waits for it (`D_vm_upkeep`). Why not the IDE
there, which waited already: it would bring back what the choice is to avoid.

## D_buttons — Why does Cancel come last on every desktop, GNOME too, and which buttons are red?

The action comes first and Cancel last, in every dialog and in Files' cards: one order throughout
Horda, whatever the desktop. It is the one that Qt has on KDE and Windows. Why not each desktop's
own, which Qt gives to an `AcceptRole`, Cancel first on GNOME: Files' cards aren't dialogs and
would have to copy it, and the owner wants one order to learn. So an action's button has the
`ActionRole` or the `DestructiveRole`, which Qt puts before Cancel in GNOME's layout too; never the
`AcceptRole`.

Red is a button whose press loses something for good: it ends what runs, deletes, or replaces a
file (`rows.destructive`). Not one that only closes, copies or moves, or red would soon say nothing.
Its words say what it does all the same, and red changes nothing about what Enter presses. The
owner's calls, 2026-12-26.

## D_keys — Why does Horda take Alt with the digits and the arrows, rather than Ctrl+Tab, or Alt+P for Projects?

Horda takes its keys before any tab sees them, so each one is taken from code-server, from the
shell, from an agent in a terminal and from whatever else runs there (`R_code_server_keys`,
`R_terminal_keys`); and GNOME keeps some for itself (`R_gnome_keys`).

Alt+1 to Alt+9 show the first nine tabs after Projects, counted across the groups, and each of
those tabs shows its digit at its right end, paler; Projects' shows `0`, and the tenth tab after it
and later ones show none. What one goes to is a tab, a task: one reads
its digit and presses it. They take code-server's editors by their place, and bash's count for the
next command. Alt+0 and Alt+Home show Projects: the tab before the first, and the browsers' key
for the home page. Why not Alt+P: it is Claude Code's model picker, fish's pager, bash's search of
the history and code-server's Find: keep the case.

The digit goes with the place, so a tab that opens or closes before another changes its digit, as
a new tab comes after the one shown (`D_tab_groups`): digits to be read, not learnt.
Nine are enough, as each tab is a task, and more than eight at once are hard to keep track of.

Why not the digits on the groups, as on the morning of 2026-12-17: a folder got the lowest free
digit as it went into Recent, and kept it across restarts; Alt with it showed the group's first tab,
pressed again its next, and opened the folder if it had none. Reaching a tab then took finding its
group's label and counting the presses to it. The owner's calls, 2026-12-16, and twice on
2026-12-17.

Alt+Left and Alt+Right show the tab before or after, across the groups. They take a shell's moves
by a word and code-server's between a split terminal's panes, which Horda's terminals stand in for
(`R_code_server_keys`, `R_terminal_keys`). Shift+Alt with the arrows stays code-server's shrinking
and expanding of the selection.

Why not Alt+Up and Alt+Down, now that the tabs are one under the other (`D_tab_tree`): code-server's
editor moves the line up and down with them, a key that one uses all day, while it leaves Alt+Left
and Alt+Right alone. fish and Claude Code take them as well. Why not both pairs: every tab would lose
four keys for what two do. The owner's call, 2027-01-02.

Why not Ctrl+Tab and Ctrl+Shift+Tab, the browsers' keys for their tabs: code-server flips with them
to the editor used before, which the owner keeps. Whoever would rather keep Alt with the arrows can
have Ctrl+Tab all the same: the preferences give it to the tabs, in place of the arrows, not beside
them, so that Horda takes one pair and the other goes to the page (`horda.tab_keys`). Why not
Alt+Page Up and Alt+Page Down, Horda's until 2026-12-21, with Shift for the group before or after:
nobody pressed them, a laptop wants Fn for them, and the groups were forgotten. The owner's calls,
2026-12-21.

Ctrl+Alt+W closes the tab as its `×` does: a terminal asks first if something other than its shell
still runs. Why not Alt+W: code-server finds whole words with it, nano the next match. "Close
Project", P in Alt+T's menu, closes every tab of the group so, and has no key of its own.

Alt+T opens a menu beside the tab, the one way in to what opens a tab or acts on one: what can be
done there, each with its key, as keys used once a week are forgotten. In it, T opens a terminal; I,
for IDE, shows the code-server of a terminal's group, opening it if the group has none, or from
Projects that of the folder whose row has the focus, as T and C open theirs there; G opens lazygit
(`D_lazygit`), C Claude Code (`D_claude`), F the files (`D_files_tab`), S the skills (`D_skills`), W
a worktree and D deletes one (`D_worktrees`), and `,` the preferences, as GNOME's apps have Ctrl+,. In Orca's tab, R pairs
its page again (`D_orca`). In the menu an action's last key alone does it, and with Alt held as
well, so Alt+T twice opens a terminal; where none can open, as in Projects' search, Alt+T again only
closes the menu. But W is the worktree's, whose letter it is, and closing the tab takes all of
Ctrl+Alt+W there too; until 2026-12-18, W alone closed it, and whoever still presses it so gets a
dialog that Escape closes. A held key's repeats pick nothing: Alt+T held a moment too long opens the
menu alone. Alt+T takes Claude Code's extended thinking, bash's and fish's transpose words and
code-server's Terminal menu: all are rare, and Horda's terminal stands in for code-server's.

Alt+Q collapses the tabs to a strip and expands them (`D_tab_tree`), by the letter, as Alt+T goes. Of
what runs in a tab only nano takes it (`R_terminal_keys`, `R_code_server_keys`). It has a line in the menu
as well, where Q alone does it. Why a key of its own, where most have only a letter in the menu: one
goes back and forth, as the window goes to half the screen or two files stand side by side in the
IDE. The owner's call, 2026-12-31.

Why one key and then a letter, rather than Alt+T for a terminal, Alt+I for code-server and Alt+A
for the menu, as until 2026-12-17: with two ways in, which one an action needed was a choice made
each time, Alt+A never became a habit, and each kind of tab to come would
want an Alt key of its own from the few that are free. The owner's call, 2026-12-17, to be tried.
Why not Alt+G for lazygit or Alt+C for Claude Code: Alt+G is code-server's Go menu and bash's glob
completion, Alt+C bash's, fish's and fzf's, which changes into a folder with it
(`R_terminal_keys`).

Left for keys to come, free in every tab but nano's: Alt with A, I, J, K or M; Alt+A also opens
code-server's own in a few of its panels. In bash and nano, a key that Horda takes can still be
typed as Esc and then the key; in fish and Claude Code it can't.
