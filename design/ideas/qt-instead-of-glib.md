# Qt in place of GLib and Gio

Horda uses PySide6 for the window and PyGObject's GLib and Gio for everything else: running
programs, watching the ptys, timers, D-Bus and the user's folders. That works only because, on
Linux, Qt's event loop is GLib's (`__main__.check_loop`, `R_qt_webengine`). On a Mac it isn't, so
none of it would run there (`macos-host.md`, blocker 1).

The owner decided on 2026-12-20 to do this whichever way `Q_language` goes. With PyGObject gone, the
host needs one binding instead of two, and one loop. It also gets types, since PyGObject has no
stubs and mypy now skips all of `gi.*` (`pyproject.toml`).

GLib's library stays in the process on Linux all the same: `libQt6Core` links `libglib-2.0`, and
`libQt6WebEngineCore` links glib, gobject and gio. What goes is PyGObject and the `gio` command.
On GNOME, Qt's loop is still GLib's afterwards, as it is in every Qt app that Fedora and Ubuntu
build. **[verified 2026-12-20, `ldd`, Qt 6.10.2 on Ubuntu 26.04]**

The work is done and tested on Linux, where Qt's loop stays GLib's underneath, though Horda no
longer depends on it. Whether this goes on master or on a worktree branch with a PR is the owner's
call; AGENTS.md says a bigger rework does the latter when the owner says so.

**Done when:** no module in `horda/` imports `gi`; `check_loop` is gone; and the whole gate
passes with `QT_NO_GLIB=1`. With that variable Qt runs its own Unix loop on Linux, which is the
nearest Linux gets to a Mac. See `Q_no_glib_proof`.

## Everything that uses GLib or Gio today

### The loop: callbacks for later, timers, and calls from a thread

| Where | Today | With Qt |
|---|---|---|
| `worker.Worker.tell`, `.end` | `GLib.idle_add` from the Files thread | a signal of a QObject that lives on the main thread, emitted from the worker thread (queued) |
| `master.Master.reach` | `GLib.idle_add(answer)`, so it never answers at once | `QTimer.singleShot(0, …)` |
| `process.ask`, `.follow` when the program can't start | `GLib.idle_add` | the same |
| `box_watch` (`RECONNECT_SECONDS`), `code_server` (`RETRY_SECONDS`), `wake.Quiet` | `GLib.timeout_add_seconds`, `GLib.source_remove` | a single-shot `QTimer` that can be stopped; `Qt.VeryCoarseTimer` fires on whole seconds, as `timeout_add_seconds` does |

A small module could hold all of this, say `horda/later.py`: `soon(call)`, `after(seconds, call)`
returning what stops it, and `from_thread(call)`. GLib's "return False for once" then disappears.
`QTimer.singleShot` called from a Python thread without a context object is wrong, as that thread
has no event loop; the signal is the safe way.

### Running programs: `horda/process.py`

All of ssh, fzf and virsh runs through here: `process.ask` and `process.follow`, from 35 places.
Today it uses `Gio.SubprocessLauncher`/`Gio.Subprocess`, `read_bytes_async` on both pipes,
`wait_async`, `force_exit` and a `Gio.Cancellable`.

- **Keep the API** (`ask`, `follow`, `Answer`) so that the callers don't change, apart from
  `bytes` where they pass `GLib.Bytes` now (`folders.py`'s stdin for fzf, `tests/test_process.py`).
- **Keep what it promises:** output read in pieces and limited to `most` bytes (`MOST_BYTES`),
  with the program stopped once it goes over; the last `_COMPLAINTS` bytes of stderr kept as the
  reason; `fine` exit statuses; a callback never made before `ask` or `follow` returns; nothing
  called once stopped.
- **With `QProcess`:** `readyReadStandardOutput` and `readyReadStandardError`, `finished`,
  `errorOccurred` with `FailedToStart`, and `kill()`. Use
  `setUnixProcessParameters` (Qt 6.6; on Ubuntu 26.04's PySide6 6.10.2 it is there, as
  `UnixProcessFlag`) to reset signal handlers and close inherited fds. A `QProcess` that nothing
  holds gets collected, and the collection kills the program, so the module keeps each running
  one in a set until `finished`. After `finished`, read what is left in the buffers. PySide6 has
  no `setChildProcessModifier`, so no Python runs in the child.
- **stdin:** `_file_with` uses `os.memfd_create`, which macOS lacks, and avoids a pipe on purpose:
  if the program ends without reading all of it, writing to the pipe fails, and what the program
  said about why is lost. See `Q_stdin`. `sftp.py` uses `memfd_create` for the same reason.

### The ptys: `horda/terminal.py`

`_Pty` watches its fd with `GLibUnix.fd_add_full`: `IN|HUP|ERR` for reading and `OUT` while a
write is waiting. `Program` learns that its child ended through `GLib.child_watch_add`. The child
is started with `os.posix_spawnp(setsid=True)`, opening the tty by name so that it becomes the
controlling terminal (macOS needs another way: `macos-host.md`, blocker 3).

- The fd watches become `QSocketNotifier`s, one for reading and one for writing, enabled and
  disabled as the GLib sources are added and removed now. Does a read notifier fire on a pty's
  hang-up, as `HUP` does now? To verify.
- The child's end: `Q_child_end`. `QProcess` can't start this child, because it can't hand it the
  pty as its controlling terminal, so `posix_spawnp` stays.

### D-Bus: three modules, Linux only

- `unique.py`: `Gio.Application` on the session bus. A second start asks the first, through an
  action, to show its window, and passes on its `XDG_ACTIVATION_TOKEN`, without which mutter keeps
  the focus from the window (`R_qt_webengine`). In its place: a `QLocalServer` in the runtime
  folder (QtNetwork, which Ubuntu ships as `python3-pyside6.qtnetwork`). The second start
  connects and sends the token; the first calls `window.come_forward(token)`. A socket left behind
  by a Horda that crashed: if connecting fails, `removeServer` and listen. This works on a Mac
  too.
- `wake.py`: logind's `PrepareForSleep` on the system bus. See `Q_wake`.
- `notices.py`: `org.freedesktop.Notifications`, that is `Notify` with `a{sv}` hints, the signals
  `ActionInvoked`, `NotificationClosed` and `ActivationToken`, and `CloseNotification`; see
  `D_bell_notices`. See `Q_dbus`. `GLib.markup_escape_text` becomes
  `xml.sax.saxutils.escape`.

### Folders

| Where | Today | With Qt |
|---|---|---|
| `__main__.main`, the state file | `GLib.get_user_state_dir()` | `QStandardPaths.GenericStateLocation` (Qt 6.7) |
| `ssh.control`, the control sockets | `GLib.get_user_runtime_dir()` | `QStandardPaths.RuntimeLocation` |
| `desktop_entry.write` | `GLib.get_user_data_dir()` | `GenericDataLocation` |
| `ui/window.py`, the web cache per VM | `GLib.get_user_cache_dir()` | `GenericCacheLocation` |
| `ui/files_tab.py` | `get_user_special_dir(DOWNLOAD)` | `DownloadLocation` |

On Linux each has to give the same folder as before, `~/.local/state/horda/state.json` above
all, or users lose their state; a test can compare the two while GLib is still there. Qt warns
about a runtime folder whose permissions aren't 0700. On a Mac `QStandardPaths` gives
`~/Library/…` folders; which ones Horda should use there is for `macos-host.md` to decide. A
socket's path holds 104 bytes on a Mac.

### Other things

- `desktop_entry.py` writes the entry with `GLib.KeyFile`. Write the text by hand instead,
  escaping values as the desktop entry spec says and `Exec` as `R_gnome_app_icon` found: a path in
  double quotes, with `"`, `` ` ``, `$` and `\` escaped by a backslash. `tests/test_desktop_entry.py`
  checks it with `GioUnix.DesktopAppInfo`, which is the strongest check there is, so it can stay
  in the tests: see `Q_test_bus`.
- `terminal_style.desktop_font` reads GNOME's `monospace-font-name` through `Gio.Settings`. See
  `Q_font`.
- `gio open` in `apps.browse` and `gio trash` in `files.py` are GLib's command-line tool, which
  on Ubuntu is the separate package `libglib2.0-bin`. Use `QDesktopServices.openUrl` and
  `QFile.moveToTrash`; both work on a Mac too. See `Q_open_errors`.
- `__main__.check_loop` goes.

### The tests

- `tests/desktop.py` speaks to mutter's RemoteDesktop over Gio's D-Bus, with blocking calls, and
  plays logind on a bus of its own.
- `tests/notifications.py` serves `org.freedesktop.Notifications` with Gio, and its method calls
  arrive through the GLib loop.
- `wait_until` runs Qt's loop and counts on it being GLib's.
- `test_process.py` uses `GLib.Bytes`, `test_notices.py` uses `GLib.getenv`, `test_window.py`
  uses `GLib.get_user_data_dir`, and `test_desktop_entry.py` uses `GioUnix`.

See `Q_test_bus`.

## Order of work

Each step leaves the gate green and is committed by itself.

1. `later.py`; `worker`, `master`, `box_watch`, `code_server` and `wake.Quiet` onto it.
2. `GLib.Bytes` to `bytes`, the folders to `QStandardPaths`, the markup escaping, `KeyFile`.
3. `process.py` onto `QProcess`, with `Q_stdin` answered.
4. `terminal.py`'s `_Pty` and `Program` onto `QSocketNotifier`, with `Q_child_end` answered.
5. `gio open` and `gio trash` to Qt.
6. `unique.py` onto `QLocalServer`.
7. `wake.py`, `notices.py` and `desktop_font`, as `Q_wake`, `Q_dbus` and `Q_font` say.
8. `check_loop` goes; the gate passes with `QT_NO_GLIB=1`; then the docs below.

## Docs to change at graduation

- AGENTS.md: the invariant "Nothing waits on the main loop, GLib's, which is Qt's too"; the
  convention "PyGObject's GLib and Gio for the rest"; "PyGObject's GLib and Gio have none" under
  mypy.
- `D_python`, which names PyGObject. `D_qt_webengine`, which says "GLib and Gio stay for the
  rest, as Qt's event loop on Linux is GLib's": a new `D_` says why they went.
- `R_qt_webengine` keeps its fact about the loop; add `R_` entries for what was verified about
  `QProcess`, `QSocketNotifier` on a pty and `QStandardPaths`. `R_pty` names `GLibUnix.fd_add_full`.
- The README's and `.github/workflows/ci.yml`'s package lists: `python3-gobject`, `python3-gi`
  and `libglib2.0-bin` go, unless the tests keep them (`Q_test_bus`); `python3-pyside6.qtdbus`
  comes in on Ubuntu if `Q_dbus` picks QtDBus.
- `pyproject.toml`: the `gi.*` warning filter and the mypy override.

## Open questions

- `Q_stdin`: `QProcess` with a pipe, `write` and then `closeWriteChannel`: what happens when the
  program ends without reading everything, and is its stderr still read? Or
  `setStandardInputFile` on a temporary file, unlinked once the program has started? Or an
  unlinked `tempfile.TemporaryFile` passed as an fd, which `QProcess` can't take, so that would
  mean `subprocess` with `QSocketNotifier`s and reaping the children ourselves. I lean to the
  temporary file through `QProcess`, if the unlink race is harmless.
- `Q_child_end`: how does a pty's program report its end without GLib's child watch?
  - (a) When the pty hangs up, `os.waitpid(pid, WNOHANG)`, and if the program hasn't ended yet,
    try again shortly. A program that closes the pty but goes on running is the odd case.
  - (b) `os.pidfd_open` with a `QSocketNotifier` on Linux, and on a Mac `select.kqueue` with
    `EVFILT_PROC`/`NOTE_EXIT`, whose fd a notifier can watch too.
  - (c) Not a SIGCHLD handler in Python: where there is no pidfd, as on a Mac, Qt's `QProcess`
    reaps its children with a SIGCHLD handler of its own (forkfd), and `signal.signal(SIGCHLD)`
    would replace it. To verify on a Mac before relying on it either way.
- `Q_dbus`: for `notices.py`, and `wake.py` if it keeps logind:
  - (a) QtDBus. It is typed, but on Ubuntu it is the separate package `python3-pyside6.qtdbus`
    (6.10.2, in universe); whether Fedora's `python3-pyside6` has it is to check. Marshalling
    `a{sv}` with a `y` (the urgency) from PySide may be awkward: try it first.
  - (b) Keep Gio for these Linux-only modules, imported only on Linux. That works only while
    Qt's loop is GLib's, so it fails the `QT_NO_GLIB=1` proof.
  - (c) `busctl --user call` and `busctl --user monitor` through `process`, with no binding at
    all; is systemd's `busctl` on every Linux that Horda supports?
- `Q_wake`: logind through QtDBus, or a timer that works on both systems: it notices when more
  wall-clock time passed than it waited, and calls that a wake? A heavily loaded loop could look
  like a wake too, which costs only an early reconnect check (`wake.Quiet`). The test then fakes
  a clock rather than logind.
- `Q_font`: GNOME's terminal font without `Gio.Settings`: the portal's
  `org.freedesktop.portal.Settings` over D-Bus, or `gsettings get` through `process.ask` at
  start, with the fallback until it answers. CI's Ubuntu job installs `ubuntu-settings` so that
  GNOME names Ubuntu Sans Mono: a test looks at this.
  - Not `QFontDatabase.systemFont(FixedFont)`: Qt never reads `monospace-font-name`. With it at
    Liberation Mono 17 and `font-name` at Ubuntu Sans 12, Qt's fixed font was the family
    `monospace`, fontconfig's alias, DejaVu Sans Mono here: at 12 pt under the gtk3 theme, which
    Qt loads on GNOME where `qt6-gtk-platformtheme` is installed, and under `xdgdesktopportal`,
    which loads gtk3 too; at 9 pt under Qt's own `gnome` theme, whatever GNOME says. A portal
    running changed nothing. **[verified 2026-12-20, Qt 6.10.2, mutter 50.1 headless, Ubuntu
    26.04]**
  - The portal has it: `Settings.ReadOne("org.gnome.desktop.interface", "monospace-font-name")`
    gave `'Liberation Mono 17'`. **[verified 2026-12-20, same, xdg-desktop-portal-gnome 50.0 and
    xdg-desktop-portal-gtk 1.15.3]**
- `Q_open_errors`: `QDesktopServices.openUrl` gives only a bool at once, where `gio open` said
  why it failed, and `apps.browse` shows that. How much does losing the reason matter? An address
  from a VM must never become an option (`apps.browse`'s doc comment). `QFile.moveToTrash`
  handles one file at a time, where `gio trash` took a batch (`files.TRASHED_AT_ONCE`). Does it
  handle a file on another mount, with that mount's `.Trash-$uid`, as gio does?
  - `openUrl` gains the focus. Outside a sandbox it runs `xdg-open` with an
    `XDG_ACTIVATION_TOKEN` that Qt got from mutter for its focused window, and the token reached
    the browser that the desktop entry started. A browser already running, whose second start
    hands the token to its window as Horda's `unique` does, came to the front; opened with
    `gio open` through `process.ask`, as `apps.browse` does now, it got no token and stayed
    behind. A browser not yet running got the focus either way, as mutter focuses a new window.
    **[verified 2026-12-20, Qt 6.10.2, mutter 50.1 headless, GLib 2.88.0, xdg-utils 1.2.1,
    Ubuntu 26.04: a stand-in browser, one instance per session, three rounds alike]** Whether
    Firefox and Chromium hand the token on to their running window is to try on a desktop.
- `Q_test_bus`: the tests' D-Bus partners, mutter's RemoteDesktop, logind and the notification
  server, are Linux-only by nature. Keep PyGObject for the tests alone, as a development package,
  and pump GLib's context in `wait_until` so that the notification server still gets its calls
  under `QT_NO_GLIB=1`? Or port them to QtDBus with the app?
- `Q_no_glib_proof`: do Qt WebEngine and the Wayland and offscreen platforms run with
  `QT_NO_GLIB=1`? Chromium's message pump in Qt WebEngine hangs on Qt's loop, not on GLib's, so
  probably yes; to verify before relying on the proof.
