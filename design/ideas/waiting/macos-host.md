# Horda on a Mac, as the host

**Waits for a way to run Horda in a sandbox on a Mac,** as the Flatpak is on Linux, and for a need.
The owner dropped the Mac on 2026-12-23 (`D_linux_alone`). What it had is in commit f1d7dea, the last
one with it, such as `git show f1d7dea:horda/mac.py`: `horda/host.py`, `horda/linux.py` and
`horda/mac.py`, one class for each system behind `HOST`, and why so, `D_host`; `horda/tab_keys.py`,
with both systems' keys, and its tests; `tests_mac/` with its job in `.github/workflows/ci.yml`; and
the README's "On a Mac", with how to install it. Below, these are named as they were then.

A terminal drawn in Python, `TerminalView` with pyte, which a Mac would need as it has no
qtermwidget for Qt 6, went on 2026-12-25 (`D_qtermwidget`): it is last in 762ca2d,
`horda/ui/terminal_view.py` and `horda/terminal.py`.

For CI, a Mac came to be a trouble of its own: GitHub had none to spare for 7 of 23 runs in December
2026, cancelled the job after 15 minutes, and the whole run counted as failed. It belongs in a
workflow apart from the gate.

Only the host would change. Boxes and VMs stay Linux with `virsh`, as the README asks, and a Mac
reaches them over ssh just as a Linux host does. The Mac itself is no box.

## Decided (2026-12-20)

- **v1 controls remote Linux boxes only,** each with `virsh` and its VMs, as the README asks of a
  box today. A Mac user without such a box gets nothing from Horda; that is accepted. The Mac
  itself is no box, as the Gateway needs `/proc`.
- **v2, if it proves feasible: ssh into VMs that UTM runs on the Mac itself.** UTM has no `virsh`,
  so it needs another way to list, start and shut down its VMs, and to find their addresses:
  UTM's `utmctl`, perhaps. That is research for v2, and an idea file of its own once v1 is done.
- **In v1, Horda ignores the Mac itself completely:** not a box, no VMs, nothing looked for there.
- **The owner has a Mac and tries Horda there by hand.** Only the automated tests lack a Mac:
  `Q_mac_tests`.
- **The experiments run in a macOS VM in UTM, on the owner's Mac** (owner, 2026-12-20). Apple's
  licence allows macOS in a VM on Apple's hardware. A Homebrew that is half installed, a
  permission granted, or a Horda that misbehaves stays in the VM, which can be reset; the Mac's
  own macOS stays clean. It is also where `Q_mac_tests` could get real keys: there the test runner
  can be given Accessibility's permission without a second thought. To verify in the VM: whether
  Qt WebEngine draws with the GPU there (Virtualization.framework gives a macOS guest a
  paravirtualized GPU), or needs the preferences' switch to go without it.
- **Python with Qt, for now** (owner, 2026-12-20): `Q_language` is answered. Electron's shape
  stays in `electron-app.md`, for if a terminal drawn with pyte turns out not good enough on a Mac.
- **The two contenders were Python with Qt, as today, and Electron,** in the shape that
  `electron-app.md` holds, with what it would give and cost. Everything else is out,
  because on Linux it draws the page with WebKitGTK, which `D_qt_webengine` gave up, or with no
  Chromium that keeps up:
  - Tauri (Rust): WebKitGTK on Linux; a CEF backend exists only as an experiment.
  - Wails (Go): WebKitGTK on Linux.
  - Flutter: no official web view on Linux; third-party packages use WebKit or an early CEF.
  - Kotlin/Native: no binding to Chromium or Qt. Kotlin on the desktop means the JVM.
  - Kotlin/JVM with JCEF and JediTerm: JetBrains' IDE stack. A Kotlin compiler and XWayland
    would do (owner, 2026-12-20), but JCEF draws a page either off-screen, copying every frame,
    or as a native view over Swing, which smells of trouble; and its Chromium lags behind
    Fedora's Qt WebEngine. See `Q_language`'s notes on the JVM.
  - Kotlin/JVM with QtJambi, Qt's own widgets and Qt WebEngine from the JVM: not known when this was
    decided, found on 2026-12-25, and a prototype ran. None of JCEF's troubles, but one maintainer.
    See `Q_language`'s notes on QtJambi.
  - C++ with Qt: the same stack as today minus Python. It removes no blocker and adds a compiler,
    a build step and crashes (`D_python`).
- **Replace GLib with Qt, whichever contender wins** (owner, 2026-12-20): done on Linux,
  `D_qt_not_glib`. Horda runs on Qt's loop alone, and D-Bus goes through jeepney.
- **Reviewable, not small** (owner, 2026-12-20): moved to AGENTS.md's promise "Reviewable before
  it runs" and `D_reviewable`. Being small is no longer a goal. The review stays, by the user or
  an agent, at any size: no PyPI or npm, every update a diff. A build step is
  allowed since 2026-12-23, where it names its sources by hash.
- **One class for each system** (owner, 2026-12-20): what Linux and a Mac each do their own way
  goes through `horda.host.HOST`, `horda.linux.Linux` or `horda.mac.Mac` (`D_host`). The Mac's is
  a skeleton, never run on a Mac: the next session tries it in the macOS VM, see "A way in".
- **The first trial** (owner, 2026-12-21): Horda ran on macOS 27.3 in UTM, from Homebrew's PySide
  and a venv, with its ssh, OpenSSH 10.6p1. A box added as `localhost:8500`, the end of a tunnel
  to the dev box, showed its VMs, and a folder opened in code-server and a terminal, both working.
  Option's keys typed characters in place of Horda's, which brought the keys below. Whether the
  pages are drawn with the GPU is still open: Activity Monitor's GPU Time of QtWebEngineProcess
  would tell.
- **Keys** (owner, 2026-12-21): a Mac's own, ⌘ where Linux has Alt, in `horda.tab_keys.MAC`,
  and why in `D_keys`. ⌘ with a digit, ⌘0 and ⌘⇧ with a bracket work there, by the `kVK_` codes
  of `R_mac_keys`. ⌃Tab, which the preferences' switch gives the tabs, doesn't change them there:
  a known gap, left as it is (owner, 2026-12-21).

This idea goes against the promise "on Fedora's packages alone": a Mac takes PySide and fzf from
Homebrew, and pyte and PyYAML from PyPI into a venv. AGENTS.md's "Linux everywhere" makes room for
`horda.host` already, and the README's "On a Mac" calls macOS a trial, with what isn't there yet
and how to install it (owner, 2026-12-20). To graduate, it needs a `D_` that says why, and the
promise reworded to cover a Mac's packages too.

## The keys, and why these

Chosen on 2026-12-21 (owner), after the first trial, and working there but for ⌃Tab. What a Mac's
keyboard and Qt report is `R_mac_keys`; code-server's keys on a Mac are in `R_code_server_keys`.

| | Linux | Mac |
|---|---|---|
| The tab of a digit, Projects | Alt+1 to Alt+9, Alt+0 or Alt+Home | ⌘1 to ⌘9, ⌘0 |
| The tab before or after | Alt+Left, Alt+Right | ⌘⇧[, ⌘⇧] |
| The same, if the preferences say so | Ctrl+Shift+Tab, Ctrl+Tab | ⌃⇧Tab, ⌃Tab: not yet |
| The action menu | Alt+T | ⌥⌘T |
| Close the tab | Ctrl+Alt+W | ⌥⌘W |
| Zoom back to 100 % | Ctrl+0 | ⌘- or ⌘= up to it, as ⌘0 is Projects |

On a Mac, ⌘ takes Alt's place, as the thumb finds it beside the space bar, where a PC's keyboard has
Alt; Option is where its Windows key is (`R_mac_keys`). ⌘1 to ⌘9 and ⌘0 show the tabs, as in
Safari, Chrome, Terminal and Mail. They take code-server's focus on an editor group, and its split
with ⌘2, which ⌘\ also makes; and ⌘0 its side bar, and the zoom back to 100 %, which ⌘- and ⌘=
reach too. ⌘⇧[ and ⌘⇧] show the tab before or after, as in Safari and Terminal: code-server's own
keys for the editor before or after are ⌘⌥← and ⌘⌥→, and these only its second ones, but its
terminal panel's only ones. ⌃Tab, the Mac's Control key with Tab, stays code-server's as Ctrl+Tab
does on Linux, unless the same switch gives it the tabs. Option takes nothing: it types characters
there, ™ for Option+2, and moves by a word with the arrows everywhere. The menu is ⌘⌥T, as ⌘T is
code-server's Go to Symbol in Workspace: it takes only code-server's Close Other Editors in Group.
A tab closes with ⌘⌥W, as ⌘W is code-server's for an editor. The digits and the brackets go by
their place, as on Linux, by a Mac's own code of the key, as Qt reports no scan code there; ⌘⌥T and
⌘⌥W by the letter. The owner's calls, 2026-12-21, after the first trial on a Mac.

## The blockers, worst first

The event loop, once the worst, is no blocker any more: Horda runs on Qt's alone
(`D_qt_not_glib`).

1. **Homebrew has nothing that draws a terminal.** It has no qtermwidget. MacPorts has 1.4.0,
   which is Qt 5's, while Horda loads `libqtermwidget6.so.2`, built for Qt 6. pyte isn't in
   Homebrew either: MacPorts has `py-pyte` 0.8.2, and PyPI has it. So a Mac gets Horda's own
   drawing, `TerminalView`, and pyte has to come from somewhere outside Homebrew. See `Q_pyte`.
2. **Calls that only Linux has, on the host:** behind `horda.host` now (`D_host`), so that a
   Mac never makes them, and the gate's mypy as on a Mac finds one that strays outside it.
   `memfd_create` gave way to `tempfile`'s file with no name; `pidfd_open` is `Linux.watch_end`,
   and `Mac.watch_end` waits on a kqueue instead; jeepney and D-Bus load only on Linux; `/proc`'s
   sandbox check is `Linux.sandbox_problem`, and a Mac says nothing yet (`Q_sandbox_check`).
   The pty's controlling terminal was a worry too, as on BSD only `TIOCSCTTY` makes one, but
   `terminal._Pty.spawn`, which opens the tty by its name after `posix_spawn`'s `setsid`, gives
   the program one on macOS as on Linux, and a resize reaches it. **[verified 2026-12-20,
   `tests_mac/`, CI's macOS job: macOS 26 on Apple Silicon, Homebrew's PySide 6.12.1, Python
   3.15]** Left: `/proc/self/maps` in `qtermwidget.py`, which doesn't matter while qtermwidget
   never loads.
3. **The window draws its own frame.** `FramelessWindowHint` turns off the Mac's own frame.
   `startSystemMove` works on Cocoa, but `startSystemResize` doesn't (Qt's 5.15 blog says so, and
   nothing found since says otherwise), so dragging the window's edge does nothing. The traffic
   lights go missing, and with them the Mac's full screen. See `Q_frame`.
4. **Keys.** Horda's own are a Mac's now (`D_keys`), but the terminal's are still Linux's: Qt
   reports ⌘ as `ControlModifier` and the Control key as `MetaModifier`, so
   `terminal_input.key_bytes` sends ^C for ⌘C, and the Control key sends nothing that a shell
   knows. A MacBook has no Home, Page Up, Page Down or Insert key, and its F-keys are media keys
   unless Fn is held, which hits Files' F3–F8 and Insert. macOS also keeps ⌃← and ⌃→ for Spaces
   and ⌃↑ for Mission Control. See `Q_keys`.
5. **Few automated tests on a Mac.** The owner tries it there by hand, but the dev box is Linux,
   macOS runs legally only on Apple's hardware, and the tests stand on mutter's RemoteDesktop over
   D-Bus, with Linux key codes (`tests/desktop.py`). CI's macOS job runs `tests_mac/` on
   Homebrew's packages: `horda.mac`'s guesses, the pty, and the window opening, with no VM and no
   keys. See `Q_mac_tests`.

## What would only work worse, not fail

- **One Horda for each user** is a `QLocalServer` in the runtime folder, which works on a Mac
  too. `XDG_ACTIVATION_TOKEN` is Wayland's and goes away there.
- **D-Bus is missing**, so two things go without it, and `horda.mac.Mac` does without them:
  - A bell's desktop notification: its switches turn, until Horda ends, but nothing is shown.
    See `Q_notifications`. Once a Mac shows them, the switches, which `notices.Notices` keeps in
    the state file, belong to both systems and move out of it.
  - A wake: never told of. Horda acts as it does in a container now: a connection that died
    during a suspend is noticed after ssh's 15 seconds (`R_ssh_master`). A portable stand-in: a
    timer that notices when more wall-clock time passed than it waited. Or
    `NSWorkspaceDidWakeNotification` through pyobjc, which comes from PyPI.
- **The desktop entry** is GNOME's, and `Mac.write_launcher` writes nothing. On a Mac, the Dock
  and the menu bar call the app "Python", with Python's icon, unless it runs from a bundle. See
  `Q_app_bundle`.
- **The terminal font**: until the user picks one, `Mac.fallback_font`, Menlo 12, as Monospace,
  Linux's, is a family that macOS doesn't have. Or SF Mono, or
  `QFontDatabase.systemFont(FixedFont)`.
- **Folders**: `QStandardPaths` gives `~/Library/…` folders on a Mac (`D_qt_not_glib`); which
  ones Horda uses there is this idea's to decide. macOS has no `XDG_RUNTIME_DIR`, and what Qt's
  runtime folder is there is to verify. `ssh.control` has to
  stay short: a socket's path holds 104 bytes on macOS, against 108 on Linux, and ssh adds a
  suffix to the master's temporary socket. `$TMPDIR` on a Mac (`/var/folders/…/T/`) is too long to
  hold sockets.
- **PATH**: an app started from Finder or the Dock gets `/usr/bin:/bin:/usr/sbin:/sbin`, without
  `/opt/homebrew/bin`, so it finds no `fzf`. `bin/horda`'s `#!/usr/bin/python3` is Apple's Command
  Line Tools Python, 3.9, which has no PySide.
- **⌘Q** quits from the app menu that Qt makes. Check that it goes through `ask_to_end`, as
  closing the window does.

## Packages

| Fedora | Homebrew | Notes |
|---|---|---|
| `python3` | `python@3.1x` | the one that `pyside` is built for, see `Q_python` |
| `python3-pyside6` | `pyside` | pulls in `qtwebengine`, with bottles for Apple Silicon |
| `python3-jeepney` | — | not needed: D-Bus is Linux's |
| `python3-pyyaml` | — | gone from Homebrew by 2026-12-20: PyPI, as for pyte |
| `python3-pyte` | — | MacPorts `py-pyte`, PyPI, or a copy in the checkout: `Q_pyte` |
| `qtermwidget` | — | none for Qt 6: `TerminalView` only |
| `qt6-qtwayland` | — | not needed: Cocoa's platform plugin |
| `openssh-clients` | (macOS's own) | or `openssh` from Homebrew, for a newer one |
| `fzf` | `fzf` | |

A Mac needs `pyside` and `fzf` from Homebrew, and pyte and PyYAML from elsewhere.

## Hazards that are new on a Mac, for Files

- **APFS ignores case by default.** A VM's `README` and `Readme` are one file on the Mac, so
  copying both makes one overwrite the other, and `copying.py` has to find out first. APFS also
  ignores the difference between composed and decomposed Unicode in a name.
- **Quarantine**: "no file from a VM is executable here" (`D_files_tab`) could also put
  `com.apple.quarantine` on each file copied from a VM, so that Gatekeeper checks it as it checks
  a download.
- **macOS's privacy permissions (TCC)**: listing `~/Documents`, `~/Desktop` or `~/Downloads`
  makes macOS ask once for each app, and which app it asks for depends on how Horda was started:
  Terminal, or the bundle.

## Chromium on a Mac

- **Sandbox**: Qt's platform notes say that Qt WebEngine sandboxes Chromium's render processes on
  macOS as well as on Linux; in Qt 5.9's notes, Windows was the one left out. On a Mac it is
  Seatbelt rather than namespaces and seccomp, so `Mac.sandbox_problem` needs a check of its own.
  See `Q_sandbox_check`.
- **Drawing**: Chromium draws through ANGLE on Metal into IOSurfaces, GPU memory that Qt Quick's
  scene graph takes in and draws through RHI's Metal backend, so no frame passes through the CPU.
  It has done so since Qt WebEngine 6.5.1; before, it forced OpenGL on macOS, which
  `QSG_RHI_BACKEND=opengl` brings back.
- **Security fixes**: how quickly do Chromium's fixes reach Homebrew's `qtwebengine`? Homebrew
  follows Qt's releases, so probably about as fast as Fedora. This would extend
  `R_qt_webengine_updates`.

## A way in

1. **Done: Qt in place of GLib, on Linux** (`D_qt_not_glib`): `QProcess` with a file for stdin,
   `QDesktopServices.openUrl` and `QLocalServer`. A wake on a Mac still needs
   a way of its own.
2. **A spike on a Mac**, in the macOS VM, to find what else breaks, with pyte in a venv for now.
   CI's macOS job found already that Horda loads there, Menlo is there, a program's end comes
   through `Mac.watch_end`'s kqueue on Cocoa's loop, also for one that ended before it was asked,
   the pty is the program's controlling terminal, the window opens, and a page is drawn in
   `QtWebEngineProcess`, Homebrew's, with the GPU on, as Horda's pages are by default, in
   GitHub's VM (same **[verified]** as above). Left for the VM, by hand:
   - `bin/horda` run by Homebrew's Python, whose `#!/usr/bin/python3` is Apple's (PATH, above),
     and a code tab, a terminal tab and Files on a real box's VM over ssh.
   - `fallback_font`: Menlo 12 against Monospace 10 on Linux, in size.
   - Whether a tab's resize reaches the VM's tmux through ssh, as it reaches a local program.
3. **What only a Mac needs**: the frame, the keys, the bundle, the notifications.
4. **Release**: the README's "On a Mac" no longer a trial, the `D_` entry, and in CI's macOS
   job, which runs `tests_mac/` already, whatever more it can run.

## Open questions

- `Q_language`: answered, Python with Qt for now (owner, 2026-12-20); the notes below are why.
  The question was: Python with Qt, or a rewrite on Electron? The owner's hunch is that Python
  carried Horda this far but may not suit a program for two systems; the owner is very hesitant
  to rewrite. Only these two are left (see Decided). Electron is by far the most-trodden path for
  desktop apps on Linux and macOS: VS Code, Cursor, Slack, Discord, Obsidian, Orca (`R_orca`),
  and terminal apps such as Tabby and Wave.
  - Most of the blockers above aren't Python's. GLib was a library choice, not a language one,
    and is gone (`D_qt_not_glib`). The keys, the frame, notifications, the bundle, the pty and the
    sandbox check are work for a Mac in any language, except where Electron has them built in.
    The one gap of Python's own is that Homebrew has no pyte (`Q_pyte`).
  - Python even does better on a Mac: Homebrew's Python running the checkout needs no code
    signing. An app handed out as a download, whether Electron, Rust, C++ or a packaged JVM app,
    has to be signed and notarized through Apple's paid developer program, or Gatekeeper warns
    about it. What runs then is CI's build, not the code that was read. Electron run from a
    checkout needs no signing either (`electron-app.md`), nor does a zip of jars whose native
    code comes some other way (the JVM's notes below).
  - What Electron would give and cost, and the shape it would take: `electron-app.md`.
  - Can Qt WebEngine run its network service in a process of its own, as Electron does?
    `QTWEBENGINE_CHROMIUM_FLAGS` turning off `NetworkServiceInProcess2` might; unverified. Its GPU
    thread is probably tied to Qt's own drawing.
  - How fast pyte is, measured on the dev box with Python 3.14.4 and a 200×50 screen
    (2026-12-20): 1.9 to 2.0 MB/s, for plain lines, coloured ones and full redraws as tmux sends
    them alike, so 5.5 ms for a whole screen. Slow for a raw stream, but a terminal shows a VM's
    tmux, which stops writing to a terminal that falls behind and later redraws it whole
    (`tty_block_maybe` in tmux's `tty.c`), so pyte can take some 180 whole screens a second.
    How fast `TerminalView` paints is not measured.
  - Kotlin/JVM, looked into again on 2026-12-20; it stays out, see Decided:
    - JCEF is Java's binding to CEF, Chromium built as a library. No JDK has it. JetBrains keeps
      a fork (BSD), shipped in JetBrains Runtime's `jbr_jcef` builds and, since the IDEs' 2026.2,
      in their bundled plugin "Web Browser (JCEF)". Its jars are on JetBrains' own Maven
      repository; its native files come in JBR or JetBrains' tarballs. jcefmaven (Apache 2.0)
      puts upstream's on Maven Central. Neither Fedora nor Homebrew has any of these, nor JBR,
      JediTerm or pty4j.
    - CEF follows Chrome within days: 158.0.8127.108 came on 2026-12-03, two days after Chrome's
      158.0.8127.107. Its Java bindings don't. JetBrains' named Chromium 122 from 2024-02 to
      2025-08, 137 from 2025-08, 144 from 2026-04, and 150.0.7871.129 from 2026-07; every build
      since, the 2027.1 branch's of 2026-11-19 too, still names that one. jcefmaven had 141 on
      2025-11-24, 143 on 2026-02-16, 146 on 2026-05-05 and 152 on 2026-09-30, and none since.
      Fedora's Qt WebEngine 6.140.1 has Chrome's fixes up to 158 (`R_qt_webengine_updates`).
    - Drawing: windowed, CEF puts a native view of its own into the window and Chromium draws to
      the screen, but Swing's popups can't overlap it, and keys and focus are split between two
      toolkits. Off-screen, the default in JetBrains' IDEs, Chromium hands over each frame's
      pixels, and JCEF copies them into an image that Java2D draws: 21 MB a frame for a Retina
      window of 2880×1800. CEF's wiki says off-screen drawing goes without accelerated
      compositing.
    - On Linux, OpenJDK's AWT speaks X11, so on GNOME it runs through XWayland. Native Wayland
      (WLToolkit, from Project Wakefield) is only in JBR, the default in JetBrains' IDEs since
      2026.1, and not in OpenJDK.
    - A Mac takes a zip of jars without signing them: they aren't native code. JCEF's native
      files and helper apps are. In a zip that a browser downloaded they carry the quarantine and
      meet Gatekeeper; fetched while the app runs, as jcefmaven does, they carry none. Native
      code on Apple Silicon needs at least an ad-hoc signature. To verify in the macOS VM.
    - JediTerm parses in JIT-compiled Java, surely faster than pyte, but JetBrains has left it.
      Its terminal draws through the IDE's editor since 2025.2, and since 2026-10 libghostty
      parses and keeps the terminal's state, with JediTerm only a fallback.
  - QtJambi, Qt's binding for Java, looked into on 2026-12-25, for a Horda in Kotlin rather than for
    a Mac:
    - It wraps Qt itself, Qt WebEngine's widgets included, so the window, the page engine and
      Wayland would be the ones that Horda has now: no CEF, no Swing, no XWayland. What Chromium
      runs in Horda's own process would stay there too.
    - LGPL 2.1 or GPL 3, for Java 11 and later, on Maven Central as `io.qtjambi`, with native files
      for Linux on x86-64 and arm64. 6.12.1 came out on 2026-12-05. Each release is for one minor
      version of Qt, and comes for the latest Qt and the LTS ones.
    - One maintainer: GitHub names a single contributor. Fedora has no package of it.
    - Its files on Maven Central don't load with Fedora 45's Qt, though both are 6.12.1: they want
      the symbol version `Qt_6_PRIVATE_API`, and Fedora's Qt has `Qt_6.12_PRIVATE_API`. QtJambi's
      docs say to build it from source for a distribution's Qt; a Flatpak would build it anyway.
      That took 31 minutes on 4 CPUs, with all but the modules needed left out. Its new CMake build
      doesn't find Fedora's Qt and says itself that it is unverified on Linux;
      `-Dqtjambi.buildsystem=qmake` works, with `qt6-qtshadertools-devel` installed and the module
      `qml` kept, which Qt WebEngine's needs. **[verified 2026-12-25]**
    - A prototype in Kotlin 2.5.0, built so, showed Wikipedia and vscode.dev in two web views over
      two qtermwidgets in one window, natively on Wayland. It has nothing for qtermwidget, but Java's
      FFM API calls the mangled symbols that Horda calls through ctypes, and `QNativePointer` wraps a
      C++ pointer and gives it, as shiboken does: about 80 lines, no C++. Real keys, the text read
      back, a font, qtermwidget's own signals and its pty, written as Horda writes it, all worked.
      **[verified 2026-12-25, Fedora 45 container, Java 25, mutter 51.2 headless, no GPU, Chromium's
      sandbox off, as it ran as root]**
    - An exception in a slot is logged with its stack trace, and the app runs on. An event filter for
      the whole application, which crashes PySide once a web view takes the focus (`R_qt_webengine`),
      took a focused page and its keys without a crash. **[verified, same]**
    - The app's own process took 785 MB with that window, 605 MB in PySide; it showed after about 2 s,
      where PySide took 0.5 s, not counting Python's own start. QtJambi unpacks its native files at
      each start, unless `io.qt.deploymentdir` keeps them. **[verified, same, one run each]**
    - Not tried: the GPU, the sandbox, hot spots in qtermwidget, a tab's worth of real use.
  - Recommendation: stay on Python with Qt. With GLib gone (`D_qt_not_glib`), next is the Mac
    spike. Reconsider Electron only if a terminal drawn with pyte turns out not good enough on a
    Mac. The wall around the page doesn't settle it either: Electron's is thicker, and with four
    packages in what runs npm's door is narrow, but the main process's border is a door of its
    own.
  - Sources, 2026-12-20: electronjs.org/docs/tutorial/electron-timelines,
    releases.electronjs.org, endoflife.date/electron; v2.tauri.app/reference/webview-versions;
    pkg.go.dev's wails/v2/pkg/options/linux; pub.dev's webview_flutter_linux and
    flutter_linux_webview. For the JVM: JetBrains' JCEF versions, dated by their POMs in
    packages.jetbrains.team's intellij-dependencies repository; github.com/JetBrains/jcef;
    JetBrains Runtime's releases on GitHub; plugins.jetbrains.com/docs/intellij/
    embedded-browser-jcef.html; jcefmaven's releases on GitHub; cef-builds.spotifycdn.com's
    index.json; CEF's GeneralUsage wiki; openjdk.org/projects/wakefield; JetBrains' blog posts
    "Wayland by default in 2026.1 EAP", "The reworked terminal becomes the default in 2025.2"
    and "JetBrains Terminal now uses Ghostty" (2026-10).
- `Q_main_loop`: answered, (a), Qt in place of GLib, done: `D_qt_not_glib`. The rejected
  ways out were (b), pumping GLib's context from a `QTimer`, which delays every answer and keeps
  waking the computer, though it could still serve a quick Mac spike; and (c), GLib's loop on a
  thread of its own, which touches every callback.
- `Q_pyte`: Homebrew has no pyte. Copy pyte and wcwidth into the checkout? They are pure Python
  and readable, but the licence needs checking first: MacPorts says MIT, FreeBSD's port says
  LGPL 3. Or install them into a venv from PyPI, against the "nothing from PyPI" convention. Or
  wait for a Homebrew formula. Building qtermwidget 2 against Homebrew's Qt is possible: a
  build step, which is allowed since 2026-12-23 (`D_reviewable`). Or libghostty, which parses for
  JetBrains' terminal since 2026-10: a library with a C API, which ctypes could reach as it
  reaches qtermwidget. Homebrew has only the Ghostty app, as a cask.
- `Q_frame`: Qt 6.9's `ExpandedClientAreaHint` with `NoTitleBarBackgroundHint` keeps the Mac's
  own frame and traffic lights, and lets the tabs go into the title bar's space, kept out of the
  traffic lights' way by `QWindow.safeAreaMargins()`, as Safari and Chrome look. That means no
  buttons of Horda's own on a Mac. QTBUG-137887 broke this for a Widgets main window until 6.9.1.
  Or keep the frame that Horda draws itself and resize by hand.
- `Q_keys`: answered for Horda's own keys (`D_keys`). Left: in a terminal, should ⌘C copy and the
  Control key be Control, as in Terminal (`AA_MacDontSwapCtrlAndMeta`, or a swap in
  `terminal_input`)? And should Option be Meta there, ESC before the key, which Terminal and iTerm2
  make a setting?
- `Q_app_bundle`: a `Horda.app` with an `Info.plist` and a launcher script, written at each start
  as `desktop_entry.py` writes the desktop entry. It gives the name, the icon, a bundle id for
  notifications, and a PATH set by the launcher. Is an unsigned bundle enough? Gatekeeper and
  notifications may want at least an ad-hoc signature.
- `Q_notifications`: `UNUserNotificationCenter` needs a bundle id, and pyobjc or a helper to call
  it. `QSystemTrayIcon.showMessage` adds a menu-bar icon, and it isn't known whether a click shows
  the right tab or the notifications can be taken back. `osascript`'s `display notification` has
  no click at all.
- `Q_mac_tests`: GitHub's macOS runners have Homebrew and a desktop session. Keys from `QTest` go
  to Qt's widgets without passing through macOS, so they aren't "real keys". Real keys through
  `CGEvent` need macOS's Accessibility permission, which a runner may not grant: that needs
  finding out. A smoke subset runs there now, `tests_mac/`, and the whole suite on Linux; what
  else should join it? Can the tests' sshd (`/usr/sbin/sshd` with a config of its own) run as the
  runner's user?
- `Q_sandbox_check`: how can Horda tell that a page's process is in Seatbelt? libsystem's
  `sandbox_check(pid, NULL, 0)` through ctypes is Apple's private API, and stable in practice.
  Without that, say nothing on a Mac?
- `Q_python`: answered, as Homebrew has no `pyyaml` now: Horda runs on the Python that `pyside`
  is built for, `python@3.15` for PySide 6.12.1 (2026-12-20), and so must whatever comes from
  elsewhere. CI's macOS job finds it from `brew deps`.

## Sources (2026-12-20)

- Homebrew `pyside` depends on `qtwebengine`: https://formulae.brew.sh/formula/pyside,
  https://formulae.brew.sh/formula/qtwebengine
- PySide 6.12.1 on `python@3.15`, and no `pyyaml` formula (404):
  https://formulae.brew.sh/api/formula/pyside.json, https://formulae.brew.sh/api/formula.json
- qtermwidget 1.4.0 in MacPorts, none in Homebrew: https://ports.macports.org/port/qtermwidget/
- `py-pyte` 0.8.2 in MacPorts: https://ports.macports.org/port/py-pyte/builds
- `startSystemResize` not on macOS: https://www.qt.io/blog/custom-window-decorations
- Expanded client areas: https://www.qt.io/blog/expanded-client-areas-and-safe-areas-in-qt-6.9,
  https://bugreports.qt.io/browse/QTBUG-137887
- Qt WebEngine's sandbox on macOS: https://doc.qt.io/qt-5.9/qtwebengine-platform-notes.html,
  https://doc.qt.io/qt-6/qtwebengine-platform-notes.html
- Qt WebEngine drawing through Metal:
  https://www.qt.io/blog/new-graphics-integration-in-qt-webengine-6.6-and-even-6.5.1,
  https://doc.qt.io/qt-6/qtwebengine-features.html
