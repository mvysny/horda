# Testing

Where Horda is checked, how the tests leave the user's own things alone, and what the tests'
surroundings lack that a desktop has: what running `tests/check`, the tests, pictures of the
window and the test VMs has taught. Why the tests
drive the real window is a convention in `AGENTS.md`; what one test or helper does is its doc
comment; what Qt or another upstream does in general is `research.md`'s. No slugs: cite a section
by its heading.

---

## Where the gate runs

- **On the developer's own computer, Fedora Workstation 45 or later, or Ubuntu 26.04;** any other
  is unsupported. `DEVELOPING.md` has the packages of each. The owner's call, 2026-12-17.
- **Ubuntu packages no ruff:** there `tests/check` skips the lint and the format check, and says so;
  CI, on Fedora, runs them.
- **The versions differ from CI's:** Ubuntu 26.04 has Qt 6.10, Fedora 45 Qt 6.12, and older mypy,
  mutter, tmux and pytest. What passes here may fail there, and the other way. The owner accepts
  that. Until 2026-12-25 CI ran the gate with Ubuntu's packages too; now it runs the tests with the
  Flatpak's, see "The Flatpak", so what breaks with Ubuntu's alone shows only to who develops there.
  Found so far: Qt 6.10's `QToolButton` waits while its menu is open, also when a key opened it, which
  hung a test (`R_qt_menus`, `rows.MenuButton`).
- **Natively, the tests share the computer with its user:** see the next section before running
  them on a computer that someone works on.
- **Natively, a login bash that a test starts reads this computer's `/etc/profile`,** and its
  scripts run what the test's PATH may lack. Fedora Workstation's PackageKit-command-not-found
  answers each such command with a handler that calls `gettext`; with no `gettext` on the PATH,
  the handler calls itself, a subshell each time, until the memory runs out. On 2026-12-17 a PATH
  of four tools in `tests/python/test_shell.py` did so: the OOM killer ended the user's whole login,
  ssh sessions too. CI's containers have no PackageKit. A test that gives a login shell a PATH of
  its own puts `gettext` on it.
- **Runs at the same time don't disturb each other,** such as the gate, another agent's tests and
  `tests/testbed`: each has its own compositor, buses and tmux, and its stand-in VMs their own ports
  (`tests.support.hosts.Hosts.vm`). Until 2026-12-18 every run's first VM had the same port, 25133, and one
  of two runs failed at a page that never came, its tab saying that the port is taken.
- **No long `--basetemp`:** the stand-in VMs are folders in it, and where a test waits for what `pwd`
  says, a long path wraps in the terminal: three tests then fail every time.
- The whole gate takes about five minutes in the container, nearly all of it pytest, so a commit
  doesn't wait for it: `-k` with the tests at hand, and CI runs the whole gate on a push.

## The user's own tmux

The user may have a tmux of their own running on the computer that runs the tests, holding the
sessions of their other work: no test may touch it.

- **A test's tmux has a folder of its own, `TMUX_TMPDIR`, that exists:** tmux takes a
  `TMUX_TMPDIR` that isn't there for none, and goes to `/tmp`, where the user's own server is. On
  2026-12-17 the stand-in VMs' folders were never made: their sessions went to the user's server,
  and the `kill-server` after each test ended it, with all its sessions. `tests.support.hosts.own_tmux`
  makes the environment, and `tests/support/bin/ssh` refuses a missing folder too.
- **The run gets a folder of its own as well,** and `TMUX` goes from its environment
  (`tests/python/conftest.py`): a tmux that a test starts without a folder lands there.
- **A real ssh session gets its folder from sshd's `SetEnv`** (`tests/support/sshd.py`): sshd builds a
  session's environment anew, so nothing of the test's reaches it otherwise.
- **A VM's folder stays until the run ends** (`tests.support.hosts.Hosts.stop`): what a closed terminal
  still asks of its VM may come after the test, and its tmux, the folder gone, started a server in
  `/tmp`, in CI's Ubuntu job on 2026-12-23. The guard then failed the next test.
- **After every test, `users_tmux_untouched` compares the user's tmux socket with what it was:** a
  socket that is gone, new or another fails the test. Starting or ending one's own tmux during a
  run fails it too: run it again.
- **In the container,** nobody's tmux is there to touch, and a mistake goes unseen: tmux's fall
  back to `/tmp` worked there without a sign. The guard catches it there too, as `/tmp/tmux-0`
  appears.

## herdr-core

`tests/python/test_herdr.py` and `tests/python/test_herdr_terminals.py` run the real one, which no distribution
packages. Where there is none on the PATH, they are skipped, and the rest of the gate is as before.

- **CI's `check` downloads 0.1.23 by its hash** (`.github/workflows/ci.yml`), the version that
  `docs/herdr.md` tells users to install: change both together, and run the tests first. There
  `HORDA_TESTS_NEED_HERDR_CORE` makes a missing one an error, as a skipped test would hide it.
- **Not on the developer's own computer, unless they want it there:** a throwaway VM of `vm.sh`'s with the
  packages of ci.yml and herdr-core in `/usr/local/bin`, 4 CPUs and 6 GB, takes two minutes to make, and
  runs the two files in 40 s. `tests/in-container` has none either, and no network to fetch it.
  In such a VM of Fedora, `test_shows_what_tmux_shows_also_scrolled_and_after_a_resize` fails: a login
  profile of the cloud image says `Failed to list units` into the terminal.
- **Where it is installed for daily use, the tests run on it too,** as in a VM that one develops in, and
  leave its terminals alone. Its folder, `~/.local/bin`, has the developer's own `claude` as well, so
  `tests/python/test_herdr.py` links herdr-core alone into the PATH of its VM: else that `claude` runs in
  place of the test's.
- **Each stand-in VM has a core of its own,** by its `XDG_RUNTIME_DIR`, the folder that its tmux has too:
  one other than the user's own also keeps herdr-core from systemd, which CI's container has none of
  (`R_herdr_core`). `tests/support/bin/ssh` sets it, and unsets whatever else would lead to the user's core.
- **What the terminal does with a history needs no herdr-core:** `tests/python/test_qterm_view.py`.
- **Today's tests on the other keeper:** with `terminals_in`'s default in `horda/state.py` changed in a
  copy, the tests of the terminals, worktrees, paths and Files run on herdr-core. On 2026-12-26, all that
  failed asked tmux itself, or looked for the arrow that the pointer is while tmux takes the mouse.

## The Gateway in the tests

The hosts of most tests have a dummy Gateway, `tests/support/bin/gateway`: a shell script that knows only the
host's folder, with no libvirt, no config and no look at the network. The owner's call, 2026-12-23:
the Gateway has a repository and a gate of its own, so Horda's tests may assume that it works.

- **What it gives is the processor's time:** 15 ms for a command in a VM, against 142 for the real
  one on the stand-in for virsh. The tests that fail now and then do so on a busy computer.
- **`tests/python/test_dummy_gateway.py` holds the dummy to the real one's words:** each request and each
  refusal goes to both. What a test needs of the Gateway and the dummy lacks goes in there as well,
  or the dummy may say what no host does.
- **The real one runs** in `tests/python/test_gateway_host.py`, for its config, its look at the network and
  what Horda makes of both; in `tests/python/test_add_host.py`; and behind the real ssh, in
  `tests/python/test_real_ssh.py` and the testbed: `Hosts.use_the_real_gateway`.

## In a container of CI's Fedora

`tests/in-container fedora` runs the gate in podman with CI's exact packages, and `ubuntu` with
Ubuntu's, from a list of its own; with arguments for pytest, only those tests, with less CPU or many
times if asked, as for a flake. What it does so, and why:

- **Fedora's image is made from ci.yml's own list,** and anew once that changes: an image grown by
  layering keeps what ci.yml dropped. On 2026-12-16 a container that still had the monospace fonts
  passed three terminal tests that CI, without them, failed. Programs for trying the terminals
  against, such as lazygit or vim, go into an image of their own on top, not into the gate's.
- **The checkout is mounted read-only and copied inside,** without `.claude/`: a worktree of another
  session there would be read by ruff and collected by pytest. A throwaway test goes into a copy of
  the checkout: bind-mounting a file into it leaves an empty file of that name in the checkout.
- **From a clone, not from a worktree:** a worktree's `.git` is a file that names the repository by
  its path, which isn't there in the container, and the doc tripwires die with "gitfile does not
  point to a valid repository".
- **Under the sandbox of an agent's session,** podman needs the user's own data folder, or it sees no
  images: `XDG_DATA_HOME=~/.local/share`.
- **SELinux keeps a container from the mounts** on a Fedora machine, so it runs with
  `--security-opt label=disable`: `:z` would relabel the checkout.
- MESA's warnings about EGL and Zink are noise: the container has no GPU, and Chromium draws
  without one.

## The Flatpak

Users have the Flatpak, with a Python and a Qt that are neither Fedora's nor Ubuntu's, so CI's
`check-flatpak` builds it, installs it and tests it in two ways. Both take the Flatpak that is installed
for the user, or in `FLATPAK_USER_DIR`, which keeps a trial apart from one's own. On 2026-12-25:

| | Python | PySide and Qt |
|---|---|---|
| The Flatpak, every user's | 3.13 | 6.11.3 |
| Fedora 45, the developers' and CI's `check` | 3.15 | 6.12.1 |

A call that came with Qt 6.12, or with Python 3.14, passes on Fedora and breaks at the user, so the smoke
tests alone wouldn't do: they go through too little of Horda. `check` stays, as the developers run the
checkout, and mypy and ruff aren't in the Flatpak. The suite on the Flatpak runs on one distribution
alone, as every library of Horda's is in the Flatpak. What does differ between them, the kernel, AppArmor
or SELinux, is the smoke tests' to meet: on Ubuntu in CI, whose runner is a real one, and on Fedora at
each release (`RELEASING.md`). A container has the runner's kernel, whatever is in it.

**Packing `horda.flatpak` takes 3 minutes, all on one core,** so CI leaves it out (`./build.sh
--unpacked`), and that file is tested only at a release. The SDK, 5.8 GB on the disk, takes under a minute
and a half from Flathub, so GitHub's cache keeps only what was compiled, 400 MB, which saves some two.

**`python3 -m pytest tests/smoke`: the package,** started as a user does, in its own sandbox. The tests can't
look into its window, so they press keys and look at what arrives: code-server is asked for its page, the
VM's shell writes a file, Files copies it to `~/Downloads`, and `/proc` says what the page's process is
kept from. Each break tried on 2026-12-25 failed it with a message that names it: no `~/Downloads`, no
network, no `QTWEBENGINEPROCESS_PATH`, a page without its sandbox.

- **Its ssh is the Flatpak's own, which nothing can stand in for,** and it logs in as `horda`. The
  host's sshd runs as whoever runs the tests and can log in nobody else, so it sees an `/etc/passwd`
  in which `horda` is that user too, by bwrap, with no root (`tests/support/sshd.py`).
- **Flatpak's portal, which makes the page's sandbox, is started by hand:** the tests' D-Bus can start
  nothing.
- **What it can't show:** the GPU, notifications, links through the desktop's portal, a wake.

**`tests/in-flatpak`: the tests of `tests/python` on the Flatpak's libraries,** with the checkout's Horda, so a
change needs no new build. The tests are the same; the script gives them a `/usr` like the runtime's, with
this computer's mutter, tmux, sshd and so on added. What differs there:

- **The page's sandbox is off,** as in the container.
- **`FLATPAK_ID` is unset,** so Horda takes itself for the checkout.
- **`test_desktop_entry.py` is left out:** it needs PyGObject.
- **`/sys` is an ordinary folder,** and only those below it are sysfs.
- **A menu may be a pixel to the right** of where Horda asked for it: Qt 6.11.3's, not 6.10's or 6.12's.
- **No more than one part for every two cores:** on GitHub's four, two parts were green 5 times in 6,
  three 1 in 5, four not once (2026-12-25). What failed was the keyboard not coming back after a menu,
  see "Flakes".

## Seeing a new test fail

A test that passes may pass without the change. Before trusting it, run it once on a second copy,
in the container or a folder of its own, with the change undone there by `sed` but whatever the
test imports kept: it must fail, and for the reason it is about. The test of the tabs' icons failed on Adwaita's own
`#2e3436` before their colour was fixed, and passed after.

## Flakes

A key typed into a page may be lost although the page has loaded, has the focus and has drawn a
frame: Chromium drops what comes before the first contentful paint (2026-12-23). So the stand-in's
page (`tests/support/code_server.py`) has a text, and gets its title only with that paint: a test that waits
for the title may type. Two frames of `requestAnimationFrame` weren't enough, and an empty page never
has such a paint.

To bring such a flake back, hold the CPU back, `tests/in-container --cpus 0.7`: it failed two tests of three
that way, as CI did once in some runs, and none since, even on half a CPU. What then still failed had
only waited too briefly, so `wait_until` waits 20 seconds by default.

A window just opened has the keyboard only up to 120 ms after Qt's `isActiveWindow` says so
(2026-12-23): `open_window` waits for `has_keys`, which looks at the focus window.

A menu that a key closes before Qt's focus is in it may leave the window without the keyboard for
good, a bug of Qt's (`U_qt_popup_focus`), probably most of what the list below saw until 2026-12-26.
So Alt+T's menu keeps a key until it has the focus (`horda/ui/action_menu.py`), and `pick` in
`tests/support/window.py` waits for that in any other menu. To bring such a flake back, run a file of tests
in more containers side by side than the computer has cores for: two, each with 0.9 of a CPU, didn't
in 120 tries. With `-e WAYLAND_DEBUG=client` for podman, a test that fails has the log.

A few of those were Horda's own, fixed since: an action picked in the menu on Projects looked for the
row with the focus only as it ran, found none and did nothing.

A menu's key is held until the menu has the keyboard (`open_menu`), not only until it shows: let go of
in between, the menu sometimes closed with nothing picked and the next key went to the page, in some
12 of 145 runs of four files, three side by side on CI's 4 cores (2026-12-26). mutter refuses a menu
the keyboard for a key that is up again (`R_qt_webengine`), which is probably why.

PySide crashed now and then in `QTimer.singleShot`, so `wait_until` has a timer of its own
(`U_pyside_freed_wrapper`). To find out where a crash was, have CI keep the core inside the checkout, as the
Flatpak's `/var/tmp` is another: `kernel.core_pattern=$PWD/core.%p`, `ulimit -c unlimited`, and gdb with a
sysroot of the runtime's files as `usr` and the app's as `app`.

A test that fails says what its window showed then, under "The window": see `tests/python/conftest.py`.

tmux with `allow-passthrough on` drops what it is to pass on while it has yet to redraw the
terminal, as after each `set`, and with `all` it doesn't (tmux 3.8, `tty_client_ready` in `tty.c`): 26
of 30 reports were lost while the terminal read nothing, and none with `all` (2026-12-26).

What a test types runs a moment later: one that then closes the tab waits until tmux's
`pane_current_command` says so.

Each seen once, and not again when tried. If one comes back, catch what the window showed as the
test waited, in a copy of the checkout, before changing anything.

- `test_with_terminal_picked_a_worktree_opens_with_one_but_code_servers_own_window_is_its`: natively
  on Ubuntu, once on 2026-12-23, three parts side by side: Escape on the question about deleting the
  worktree, and the window hadn't the keyboard back 5 s later. Not in six runs of it alone.
- `test_a_tilde_is_no_command_to_ssh`: natively on Fedora, once in two full runs on 2026-12-25; what it
  showed wasn't kept. Not in eight runs of it alone.
- `test_the_recent_matches_come_first_and_not_again_after_them`: natively on Ubuntu, once in 6
  full runs on 2026-12-17, beside a gate in a container.
- `test_a_page_asks_nobody_while_ssh_is_down`: once in those 6, something connected to the test's
  listener on the page's port while ssh was down, which would have got the page's cookie. Who is
  still unseen: maybe a page of another run, as all runs' VMs had the same ports then. Again on
  2026-12-20, once in three gates in CI's image with `QT_NO_GLIB=1`, where a container's network
  is its own, so no other run's page: not alone, twice, in its file or in the next gate.
- `test_enter_picks_a_line_and_the_menu_opens_the_preferences`: in CI's Fedora job on 2026-12-17,
  the `x` typed once the preferences were closed never reached the page. Alt+T's menu had opened
  them over the page. It didn't happen again in 37 runs in CI's image on two CPUs, nor in 50
  natively. The preferences then opened before the window had the keyboard back, which a picked
  action now waits for (`horda/ui/action_menu.py`); the test now says which title the page had.
- `test_copies_and_pastes_with_ctrl_shift` and `test_a_link_to_an_app_in_the_vm_opens_at_a_port_of_horda_s_own`:
  both in one gate in CI's image on 2026-12-17, beside other projects' work on the dev machine, the
  change above just made: Alt+T and T over a code tab, and the new terminal wasn't shown with the
  keyboard 5 s later. Not again in 8 runs of the two, 2 of their file and a whole gate.
  On 2026-12-18 the tests of Files did so twice in some 60 tries, each Alt+T and F over a code tab
  whose page had its title: the window had the keyboard, the menu was closed with nothing picked,
  and the F had gone to the page. What closes the menu is unseen; those tests now wait until the
  page has loaded (`loaded`). The same day, with two whole suites side by side in two containers,
  four more tests failed at the menu, once as the window never had the keyboard back after it. One
  suite at a time, none did in 465 tests, master's and Files' together.

## What the tests' desktop lacks

- **No icon theme.** Qt there takes `hicolor`, which has none of Adwaita's icons, so
  `QIcon.fromTheme` finds nothing and Horda's icons fall back: the bell to 🔔, a terminal's and
  Projects' to none. On GNOME, Qt takes Adwaita. A test about an icon sets Adwaita itself, as the
  `adwaita` fixture in `tests/python/test_window.py` does, and clears the icons that `@cache` keeps,
  before and after, or they leak into the next test.
- **No font of GNOME's for the window,** also on a GNOME desktop, as `tests/support/desktop.py` takes
  away what tells Qt of it, `XDG_CURRENT_DESKTOP` and `DESKTOP_SESSION` above all. Qt there draws it in `Sans Serif` 9, which fontconfig
  makes whatever sans font is there: Noto Sans on Ubuntu's desktop, DejaVu Sans in CI's Ubuntu.
  `Fix the <b>cart</b>` took 109 pixels in Noto Sans and 127 in DejaVu Sans, which a terminal's
  tab, 120 wide (`CHANGING_WIDTH`), cut short: a text that a test reads whole off the window is
  short.
- **Root, in CI and in the container,** which Chromium's sandbox refuses: `tests/support/desktop.py`
  turns it off.
- **Chromium's whole sandbox, wherever the tests run but natively on Fedora:** as root it is off,
  and natively on Ubuntu AppArmor refuses the tests' `python3` the namespaces
  (`R_qt_webengine_sandbox`). Every code tab would say so in a toast, so `tests/python/conftest.py` sets
  `HORDA_DANGEROUSLY_SKIP_SANDBOX_CHECK=1`, and only the tests of the check take it away.
  `tests/testbed` sets it too, unless it is set to 0 already.
- **The pointer, after it rested on a code page:** in the headless mutter, Qt then stops following
  it, so a window test that points after one that hovered a page fails, every time in that order.
  Not flaky, and still open: such a test runs alone, or before the page-hovering ones.

## Pictures and mockups

- **The real window:** a throwaway test that calls `tests.support.window.save_png`, in the container's
  copy. Not `tests/testbed`: it opens the code-server of this computer, and what it types lands in
  real files.
- **A proposal:** drawn offscreen from Horda's own widgets and style sheets rather than in HTML,
  on any computer with PySide6, as the owner picks from such sheets: today's real `TitleBar` above
  the proposals, each bar's width in one row printed beside, as the numbers have overturned a guess.
  `QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=2 python3 -I mockup.py`, with the checkout whose code
  the picture shows first on `sys.path`; light and dark by the application's palette, one sheet
  per palette. Offscreen:
  - Qt finds no icon theme either: `QIcon.setThemeSearchPaths(["/usr/share/icons", ...])` and
    `QIcon.setThemeName("Adwaita")` before the first icon is made.
  - A top level's `adjustSize()` doesn't apply a layout's height for width, as the title bar's
    `_Flow` has: once the sheet is shown, give each strip of tabs
    `flow.heightForWidth(strip.width())` as its minimum height, or the rows it wraps onto are cut
    off.
  - `grab()` gives a pixmap at the scale factor's device pixel ratio: draw it onto a sheet into a
    target rectangle of its pixel size, or it comes out at half the size.
  - The offscreen platform's own theme ignores `styleHints().setColorScheme()` and has Qt's Sans
    9: with `QT_QPA_PLATFORMTHEME=gtk3`, GTK's theme gives the light or the dark palette that it
    asks for, and the desktop's font, as on GNOME, which changes every width.
  - Importing `horda.ui` loads Qt WebEngine, which works offscreen.
  - The window's buttons are Fusion's, not GNOME's.

## A host with VMs of its own

`host.sh` of the `libvirt-vms` skill makes a whole setup of a user's: this computer is where Horda
runs, a VM is a host, and two VMs run inside it, on the host's own libvirt. The script's header has
what is in each and its commands, the skill how to go back to a snapshot. The skill isn't in this
repository.

```
this computer                 Horda, from its checkout
└─ NAME                       the host: Fedora, SELinux enforcing, libvirt, sshd
   ├─ web                     the VM to work in
   └─ phone                   its neighbour, which may turn hostile
```

- **What it is for:** whatever needs a real `virsh`, a real sshd and SELinux at once, such as the
  Gateway (`tests/gateway/design/testing.md` has how to install it there and what to try), and one VM posing as
  another, which takes two on one bridge. A plain VM of `vm.sh`'s is quicker where one is enough.
- **Why inside a VM and not on this computer's libvirt:** a host gets a user, an sshd file and a
  program that runs as good as root. In a VM, a mistake there costs a reset, and the developer's own
  VMs are out of reach.
- **In Horda it is `localhost:PORT`,** with the port that `host.sh port NAME` prints: the host has no
  address of its own on this computer.
- **code-server isn't in `web`.** This computer's goes there once, into a snapshot of its own:

  ```
  host.sh start NAME web
  tar -C /usr/lib -cf - code-server | host.sh ssh NAME web 'sudo tar -C /usr/lib -xf - &&
    sudo restorecon -R /usr/lib/code-server && sudo ln -s /usr/lib/code-server/bin/code-server /usr/bin/'
  host.sh save NAME code-server
  ```

  It starts with `sudo systemd-run --unit cs --uid=$USER -E HOME=$HOME bash -c "exec code-server"`.
  Without the `bash`, it stays in systemd's own SELinux domain, which may not run node.
- **It starts clean,** as `tests/gateway/design/decisions.md` means it: both VMs have the `clean-traffic` filter. A test of
  a network that isn't takes a filter away first.
- **What it can't show:** a real network between Horda and the host, a host with many VMs, where each
  filtered port adds to the Gateway's check, and days of use.
- **The Horda that an agent drives has a key of its own, and no real host may let it in:** it would
  open every VM there. This host is what it is for.
- It isn't part of the gate, and CI doesn't have it.

## Measuring

- **Memory, on the computer that runs Horda:** "used" in `free` counts TTM's pool of freed GPU
  pages, `GPUReclaim` in `/proc/meminfo`, which may hold GBs also after Horda ended
  (`R_gpu_memory`). Look there first, then add up each process's `drm-memory-*` from its fdinfo,
  before blaming a process. A large pool doesn't prove that much was in use at once. A VM with a
  virtio GPU has no pool: measure on a computer with the GPU.
- **Horda's ssh, through a host without a network:** `localhost` is a host once the developer's key
  logs in to this computer's own sshd and `localhost` is in `~/.ssh/known_hosts`, with VMs
  on this computer's own `qemu:///system`, which no script here makes any more: the real sshd, PAM and login shell, but loopback, so the numbers
  are the processor's alone, and a real network adds its round trips. `D_shared_connections`'s
  handshakes were timed so.
