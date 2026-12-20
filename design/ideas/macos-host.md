# Horda on a Mac, as the host

Only the host would change. Boxes and VMs stay Linux with `virsh`, as the README asks, and a Mac
reaches them over ssh just as a Linux host does. The Mac itself is no box.

## Decided (2026-12-20)

- **v1 controls remote Linux boxes only,** each with `virsh` and its VMs, as the README asks of a
  box today. A Mac user without such a box gets nothing from Horda; that is accepted. No local
  box on a Mac: `boxes.has_virsh` would find Homebrew's `virsh` if someone installed it, and the
  box's report would then fail on `/proc/stat`, so v1 should not take the Mac as a box even then.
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
- **Paused until `Q_language` is answered.** Every step below assumes Python stays.
- **Two contenders are left: Python with Qt, as today, and Electron.** Everything else is out,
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
  - C++ with Qt: the same stack as today minus Python. It removes no blocker and adds a compiler,
    a build step and crashes (`D_python`).
- **Replace GLib with Qt, whichever contender wins** (owner, 2026-12-20): `Q_main_loop` is
  answered by (a), and the work has an idea file of its own, `qt-instead-of-glib.md`.
- **Reviewable, not small** (owner, 2026-12-20): moved to AGENTS.md's promise "Reviewable before
  it runs" and `D_reviewable`. Being small is no longer a goal. The review stays, by the user or
  an agent, at any size: no PyPI or npm, no build step, every update a diff.
- **If Electron, then TypeScript** (owner, 2026-12-20), not plain JavaScript and not Kotlin/JS.
  The rest of the codebase is typed throughout, as `mypy --strict` is, and Electron's API and
  Orca's code are typed. Electron needs a build step anyway, for bundling and packaging, so
  JavaScript would save nothing. Kotlin/JS doesn't cut the npm packages: what runs needs the same
  ones, and its build adds its own (see Kotlin/JS's notes under `Q_language`).

This idea goes against things the project says today: AGENTS.md's "Linux everywhere … nothing is
done for macOS or Windows", the README's "there is no support for macOS or Windows", and the
promise "on Fedora's packages alone". To graduate, it needs a `D_` that says why, and the promise
reworded to cover Homebrew's packages too.

## The blockers, worst first

1. **On a Mac, Qt's event loop isn't GLib's.** Qt runs Cocoa's loop there, and
   `__main__.check_loop` exits on purpose. Everything that answers later is a GLib source, and
   nothing would run it: `process.ask` (`Gio.Subprocess`), the ptys' fd and child watches in
   `horda/terminal.py`, the timers of `box_watch`, `code_server` and `wake.Quiet`, `worker`'s
   `idle_add`, and all of D-Bus. Without this fixed, nothing else gets tried. See `Q_main_loop`.
2. **Homebrew has nothing that draws a terminal.** It has no qtermwidget. MacPorts has 1.4.0,
   which is Qt 5's, while Horda loads `libqtermwidget6.so.2`, built for Qt 6. pyte isn't in
   Homebrew either: MacPorts has `py-pyte` 0.8.2, and PyPI has it. So a Mac gets Horda's own
   drawing, `TerminalView`, and pyte has to come from somewhere outside Homebrew. See `Q_pyte`.
3. **Calls that only Linux has, on the host:**
   - `os.memfd_create`, in `process._file_with` (every program that gets a stdin) and in
     `sftp.py`. Python has no such call on macOS, so the first ssh with a stdin dies with an
     AttributeError. An unlinked `tempfile.TemporaryFile` does the same job on both systems.
   - `/proc` in `sandbox.py`: every code tab would warn that its page "can't be looked into".
     See `Q_sandbox_check`.
   - The pty's controlling terminal. `terminal._Pty.spawn` opens the tty by its name after
     `setsid()`, which on Linux makes it the controlling terminal. On BSD, and so on macOS, only
     `TIOCSCTTY` does that. Without one, ssh gets no SIGWINCH, and the VM's tmux doesn't follow
     the tab's size. To verify. A fallback that works without a controlling terminal: after
     `TIOCSWINSZ`, send SIGWINCH to the child with `os.kill`, since ssh reads the size from its
     own stdin.
   - `gio open` (`apps.browse`) and `gio trash` (`files.py`). `QDesktopServices.openUrl`
     and `QFile.moveToTrash` work on both systems; the latter knows the Mac's Trash.
   - `/proc/self/maps` in `qtermwidget.py`, which doesn't matter while qtermwidget never loads.
4. **The window draws its own frame.** `FramelessWindowHint` turns off the Mac's own frame.
   `startSystemMove` works on Cocoa, but `startSystemResize` doesn't (Qt's 5.15 blog says so, and
   nothing found since says otherwise), so dragging the window's edge does nothing. The traffic
   lights go missing, and with them the Mac's full screen. See `Q_frame`.
5. **Keys.** By default, Qt on a Mac reports ⌘ as `ControlModifier` and the Control key as
   `MetaModifier`. `terminal_input.key_bytes` would then send ^C for ⌘C, and the Control key would
   send nothing that a shell knows. Option (Alt) types characters: ⌥1 types ¡, and on a German
   layout ⌥L types @. So Alt+digit and Alt+T, which Horda takes, belong to typing there.
   `nativeScanCode()`, by which `Window._keys` finds a digit by its place on the keyboard, tells
   nothing on macOS, says Qt's doc; `nativeVirtualKey()` does. A MacBook has no Home, Page Up,
   Page Down or Insert key, and its F-keys are media keys unless Fn is held, which hits Files'
   F3–F8 and Insert. macOS also keeps ⌃← and ⌃→ for Spaces and ⌃↑ for Mission Control. See
   `Q_keys`.
6. **No automated tests on a Mac.** The owner tries it there by hand, but the dev box is Linux,
   macOS runs legally only on Apple's hardware, and the tests stand on mutter's RemoteDesktop over
   D-Bus, with Linux key codes (`tests/desktop.py`). See `Q_mac_tests`.

## What would only work worse, not fail

- **D-Bus is missing**, so three things go without it:
  - `unique.py`, one Horda per user: `Gio.Application` on the session bus. On a Mac, a
    `QLocalServer` in the runtime folder would work, and it works on Linux too. LaunchServices
    already brings an `.app` that runs to the front, but `bin/horda` started twice would still
    start two. `XDG_ACTIVATION_TOKEN` is Wayland's and goes away there.
  - `notices.py`, a bell's desktop notification through `org.freedesktop.Notifications`. See
    `Q_notifications`.
  - `wake.py`, logind's PrepareForSleep. Without it, Horda acts as it does in a container now: a
    connection that died during a suspend is noticed after ssh's 15 seconds
    (`R_ssh_master`). A portable stand-in: a timer that notices when more wall-clock time passed
    than it waited. Or `NSWorkspaceDidWakeNotification` through pyobjc, which comes from PyPI.
- **`desktop_entry.py`** is GNOME's. On a Mac, the Dock and the menu bar call the app "Python",
  with Python's icon, unless it runs from a bundle. See `Q_app_bundle`.
- **The terminal font**: `terminal_style.desktop_font` reads GNOME's gsettings and otherwise falls
  back to `Monospace 10`, a family that macOS doesn't have. Use
  `QFontDatabase.systemFont(FixedFont)`, Menlo or SF Mono.
- **Folders**: `GLib.get_user_state_dir`, `get_user_cache_dir`, `get_user_special_dir(DOWNLOAD)`.
  Keep GLib's XDG folders, or switch to `QStandardPaths` (`~/Library/Application Support/Horda`)?
  macOS has no `XDG_RUNTIME_DIR`, and GLib falls back to the cache folder. `ssh.control` has to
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
| `python3-gobject` | `pygobject3` | only while GLib stays, see `Q_main_loop` |
| `python3-pyyaml` | `pyyaml` | its page names Python 3.11 and 3.12: check it against `pyside`'s |
| `python3-pyte` | — | MacPorts `py-pyte`, PyPI, or a copy in the checkout: `Q_pyte` |
| `qtermwidget` | — | none for Qt 6: `TerminalView` only |
| `qt6-qtwayland` | — | not needed: Cocoa's platform plugin |
| `openssh-clients` | (macOS's own) | or `openssh` from Homebrew, for a newer one |
| `fzf` | `fzf` | |

If `Q_main_loop` goes the Qt way, a Mac needs only `pyside`, `pyyaml`, `fzf` and pyte.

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
  Seatbelt rather than namespaces and seccomp, so `sandbox.problem` needs a check of its own.
  See `Q_sandbox_check`.
- **Drawing**: Chromium draws through ANGLE on Metal into IOSurfaces, GPU memory that Qt Quick's
  scene graph takes in and draws through RHI's Metal backend, so no frame passes through the CPU.
  It has done so since Qt WebEngine 6.5.1; before, it forced OpenGL on macOS, which
  `QSG_RHI_BACKEND=opengl` brings back.
- **Security fixes**: how quickly do Chromium's fixes reach Homebrew's `qtwebengine`? Homebrew
  follows Qt's releases, so probably about as fast as Fedora. This would extend
  `R_qt_webengine_updates`.

## A way in

1. **`qt-instead-of-glib.md`, on Linux.** It also covers the temporary file in place of
   `memfd_create`, `QFile.moveToTrash`, `QDesktopServices.openUrl`, `QLocalServer`, and the
   wake-up timer.
2. **A spike on a Mac**, to find what else breaks, with pyte in a venv for now.
3. **What only a Mac needs**: the frame, the keys, the bundle, the notifications.
4. **Release**: a CI job on `macos-latest`, the README's install section for a Mac, and the
   `D_` entry.

## Open questions

- `Q_language`: Python with Qt, or a rewrite on Electron? The owner's hunch is that Python
  carried Horda this far but may not suit a program for two systems; the owner is very hesitant
  to rewrite. Only these two are left (see Decided). Electron is by far the most-trodden path for
  desktop apps on Linux and macOS: VS Code, Cursor, Slack, Discord, Obsidian, Orca (`R_orca`),
  and terminal apps such as Tabby and Wave.
  - Most of the blockers above aren't Python's. GLib is a library choice, not a language one
    (`qt-instead-of-glib.md`). The keys, the frame, notifications, the bundle, the pty and the
    sandbox check are work for a Mac in any language, except where Electron has them built in.
    The one gap of Python's own is that Homebrew has no pyte (`Q_pyte`).
  - Python even does better on a Mac: Homebrew's Python running the checkout needs no code
    signing. An app handed out as a download, whether Electron, Rust, C++ or a packaged JVM app,
    has to be signed and notarized through Apple's paid developer program, or Gatekeeper warns
    about it. What runs then is CI's build, not the code that was read. A zip of jars is the
    exception, as long as its native code comes some other way: see the JVM's notes below.
  - What Electron would give:
    - xterm.js with node-pty, VS Code's own terminal, the same on both systems. It's far better
      than pyte, and leaves no qtermwidget question. The terminal is where Python with Qt is
      weakest on a Mac.
    - Most of the Mac list built in: `Notification`, `powerMonitor`'s resume,
      `app.requestSingleInstanceLock`, `shell.trashItem`, `shell.openExternal`, and a hidden title
      bar that keeps the traffic lights.
    - A Chromium of its own: Electron 45 is Chromium 156 (2026-12), and the three supported
      versions get fixes backported. That frees Horda from Ubuntu's stale Qt WebEngine
      (`R_qt_webengine_updates`), but Horda would then have to ship every Chromium fix itself.
    - A thicker wall around the page, though not a better sandbox: the page's process gets
      Chromium's own sandbox in both, and on Ubuntu AppArmor's rule on user namespaces hits an
      Electron app as it hits `bin/horda`. Ubuntu ships profiles only for the Electron apps it
      knows, each at its install path (`code`, `slack`, `Discord`, `obsidian`, `signal-desktop`,
      `element-desktop`), so Horda would still need one of its own. What differs is around the
      page. Qt WebEngine runs Chromium's network service and the GPU's work as threads of Horda's
      own process (`R_qt_webengine_sandbox`). Electron keeps Chrome's layout: a GPU process with a
      sandbox of its own, and a network process. A page that breaks out through the GPU's code, a
      common step in attacks on Chrome, lands there rather than in the process that holds the ssh
      connections.
    - Horda's own window in a sandboxed renderer too: xterm.js parses a VM's bytes there, where
      qtermwidget parses them in C++ in Horda's own process (`D_qtermwidget`). Against pyte,
      Python and so memory-safe, the gain is small.
  - What Electron would cost:
    - A complete rewrite: about 15,500 lines in `horda/`, and about 11,800 in the tests and
      `bin/`.
    - npm packages, a build step, and an app of 100 MB or more. The hundreds of packages come
      with packaging: npm counts 277 for `electron-builder` and 49 for `@electron/packager`. A
      hand-picked set is small: `electron` brings 13, and downloads Electron's binary; xterm.js
      with its fit and WebGL addons 3, none with a dependency; `node-pty` 2 (`npm install
      --dry-run`, 2026-12-20). Those are what `D_reviewable` rules out, size aside: a lock file
      of transitive npm packages can't be reviewed as a diff, and what runs would be a build
      rather than the source. Choosing Electron means revisiting `D_reviewable` first. Its threat
      stays whatever the stack, an attacker in a VM who would most like to change Horda, so
      Electron would need other ways to meet it, such as few dependencies, pinned and reviewed,
      and builds that anyone can reproduce from the source. A bad package runs in the main
      process, past every sandbox.
    - node-pty is native code. 1.1.0 (MIT) ships prebuilt binaries for macOS and Windows; on
      Linux its install compiles C++ with node-gyp, which needs a compiler, make and Python. It
      stands on node-addon-api, Node's stable ABI, so one build should serve every Electron
      version: to verify.
    - Signing and notarizing on a Mac, and Horda becoming a vendor that has to ship security
      releases on time. Electron leaves that to each app: its own macOS build (45.8.2's
      `electron-v45.8.2-darwin-arm64.zip`) has only the ad-hoc signature that the linker adds,
      with no Developer ID, no seal over the bundle (`_CodeSignature`) and no notarization
      ticket, so Gatekeeper refuses it once it is quarantined. Homebrew disabled its `electron`
      cask on 2026-09-01, for `fails_gatekeeper_check`. Run from a checkout instead, with
      Electron fetched by npm rather than a browser, nothing is quarantined and Gatekeeper never
      looks, as with Homebrew's Python; the Dock then says "Electron", unless Horda makes a
      bundle of its own there and signs it ad hoc (`Q_app_bundle`). To verify in the macOS VM.
    - Its main process is Node with full rights. The code-server page has to stay in a sandboxed
      view without Node: well documented, but one wrong setting hands a VM the host. What a
      renderer sends the main process is the border then, and Chromium's sandbox doesn't guard it.
    - On a Mac, both put a page in Seatbelt. A signed Electron app gets the Hardened Runtime, which
      keeps other programs on the Mac out of Horda's process, not a VM. Apple's App Sandbox would
      likely keep Horda from starting ssh and reading `~/.ssh`, so it is out for either.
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
  - Kotlin/JS in Electron, looked into on 2026-12-20; TypeScript instead, see Decided:
    - What runs needs the same npm packages whatever the language: Kotlin's declarations wrap
      them and replace none. JetBrains' kotlin-wrappers have `kotlin-electron`, which follows
      Electron's API (2026.12.3-45.5.0 is Electron 45.5.0's) and itself declares the npm package
      `electron`, and `kotlin-node`, Node 24's; none for xterm.js.
    - Its build adds npm packages of its own. Kotlin's Gradle plugin downloads Node.js and Yarn
      unless told to use the computer's own, keeps their lock file in `kotlin-js-store/`,
      bundles a browser target, which the window's renderer would be, with webpack, and tests a
      Node one with Mocha. npm counts 76 packages for webpack with webpack-cli, 244 with
      webpack-dev-server and source-map-loader as well, and 25 for Mocha. Kotlin's docs don't say
      whether a renderer can go without webpack, as ES modules (`useEsModules()`).
  - TypeScript, if Electron: TypeScript 7 is its compiler ported to Go, an npm package with a
    native binary for each platform, 22 packages in all. No bundler is needed for ES modules,
    which Electron loads itself, from `file://` or a protocol of Horda's own: to verify. Electron
    45 runs Node 24.24, which runs TypeScript of erasable syntax alone by stripping its types; if
    Electron's main process allows that, what runs there is the source as read. To verify. The
    renderer's code is built either way, and `D_reviewable` would then ask that anyone can
    reproduce the build from the source.
  - Recommendation: stay on Python with Qt. Do `qt-instead-of-glib.md` first, as it helps Linux
    too, then the Mac spike. Reconsider Electron only if a terminal drawn with pyte turns out not
    good enough on a Mac. The wall around the page doesn't change that: Electron's is thicker, but
    npm and the main process's border open wider doors than the GPU's thread does.
  - Sources, 2026-12-20: electronjs.org/docs/tutorial/electron-timelines,
    releases.electronjs.org, endoflife.date/electron; v2.tauri.app/reference/webview-versions;
    pkg.go.dev's wails/v2/pkg/options/linux; pub.dev's webview_flutter_linux and
    flutter_linux_webview. For the JVM: JetBrains' JCEF versions, dated by their POMs in
    packages.jetbrains.team's intellij-dependencies repository; github.com/JetBrains/jcef;
    JetBrains Runtime's releases on GitHub; plugins.jetbrains.com/docs/intellij/
    embedded-browser-jcef.html; jcefmaven's releases on GitHub; cef-builds.spotifycdn.com's
    index.json; CEF's GeneralUsage wiki; openjdk.org/projects/wakefield; JetBrains' blog posts
    "Wayland by default in 2026.1 EAP", "The reworked terminal becomes the default in 2025.2"
    and "JetBrains Terminal now uses Ghostty" (2026-10). For Electron's packages: the npm
    registry; formulae.brew.sh/api/cask/electron.json.
- `Q_main_loop`: answered, (a), Qt in place of GLib; see `qt-instead-of-glib.md`. The rejected
  ways out were (b), pumping GLib's context from a `QTimer`, which delays every answer and keeps
  waking the computer, though it could still serve a quick Mac spike; and (c), GLib's loop on a
  thread of its own, which touches every callback.
- `Q_pyte`: Homebrew has no pyte. Copy pyte and wcwidth into the checkout? They are pure Python
  and readable, but the licence needs checking first: MacPorts says MIT, FreeBSD's port says
  LGPL 3. Or install them into a venv from PyPI, against the "nothing from PyPI" convention. Or
  wait for a Homebrew formula. Building qtermwidget 2 against Homebrew's Qt is possible, but it is
  a build step, which the promise "no build step" rules out. Or libghostty, which parses for
  JetBrains' terminal since 2026-10: a library with a C API, which ctypes could reach as it
  reaches qtermwidget. Homebrew has only the Ghostty app, as a cask.
- `Q_frame`: Qt 6.9's `ExpandedClientAreaHint` with `NoTitleBarBackgroundHint` keeps the Mac's
  own frame and traffic lights, and lets the tabs go into the title bar's space, kept out of the
  traffic lights' way by `QWindow.safeAreaMargins()`, as Safari and Chrome look. That means no
  buttons of Horda's own on a Mac. QTBUG-137887 broke this for a Widgets main window until 6.9.1.
  Or keep the frame that Horda draws itself and resize by hand.
- `Q_keys`: which keys on a Mac? ⌘1–⌘9 for tabs, as Safari, Chrome, Terminal and iTerm2 do?
  VS Code takes ⌘1–⌘9 and ⌘W for itself, which is `D_keys`'s argument again, in ⌘. The real
  Control key is mostly free in VS Code on a Mac. Does Option in a terminal act as Meta (ESC
  before the key) or type characters? Terminal.app and iTerm2 make it a setting. And
  `AA_MacDontSwapCtrlAndMeta`, or swap them in `terminal_input`?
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
  finding out. Run a smoke subset on the Mac and the whole suite on Linux? Can the tests' sshd
  (`/usr/sbin/sshd` with a config of its own) run as the runner's user?
- `Q_sandbox_check`: how can Horda tell that a page's process is in Seatbelt? libsystem's
  `sandbox_check(pid, NULL, 0)` through ctypes is Apple's private API, and stable in practice.
  Without that, say nothing on a Mac?
- `Q_python`: do `pyside`, `pygobject3` and `pyyaml` from Homebrew share one Python? Each formula
  is built for the Python versions of its own choosing.

## Sources (2026-12-20)

- Homebrew `pyside` depends on `qtwebengine`: https://formulae.brew.sh/formula/pyside,
  https://formulae.brew.sh/formula/qtwebengine
- `pygobject3`, `pyyaml`: https://formulae.brew.sh/formula/pygobject3,
  https://formulae.brew.sh/formula/pyyaml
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
- Kotlin/JS's Gradle plugin, its Node.js, Yarn and webpack:
  https://kotlinlang.org/docs/js-project-setup.html, https://kotlinlang.org/docs/js-modules.html;
  `kotlin-electron`'s package.json in its klib on Maven Central
- Ubuntu's AppArmor profiles for Electron apps, unconfined with `userns` at each app's path:
  `/etc/apparmor.d` of Ubuntu 26.04, on the dev box
