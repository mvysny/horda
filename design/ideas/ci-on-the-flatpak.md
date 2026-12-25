# CI tests the Flatpak that users run, not two distributions' packages

CI runs the gate twice from a checkout, in a container of Fedora 45 and in one of Ubuntu 26.04, each
with its own packages. Horda is installed as a Flatpak, which has other ones, and no job runs those:

| | Python | PySide and Qt | Who has it |
|---|---|---|---|
| The Flatpak | 3.13 | 6.11.3 | every user |
| Fedora 45 | 3.15 | 6.12.1 | the developers, CI |
| Ubuntu 26.04 | not looked up | 6.10 | CI |

So a call that came with Qt 6.12, or with Python 3.14, passes on Fedora and breaks at the user.
Ubuntu's job catches some of that by being older. Without it, which `Q_ubuntu` asks about, nothing
would.

## Two things to test

1. **Horda on the Flatpak's libraries:** its Python, PySide, page engine and qtermwidget. The
   whole suite can run on them, see "The trial".
2. **The installed package in its sandbox:** its permissions, Flatpak's portal, which makes the
   page's sandbox, the entry and the icon, `bin/horda`. The suite can't: it makes Horda's window in
   pytest's own process and looks into its widgets. A few smoke tests can, from outside.

## Does the distribution matter?

- **For the first, no.** Every library of Horda's is in the Flatpak. The distribution brings only
  what plays the desktop and the VMs, such as mutter, tmux and sshd.
- **For the second, it does:** the kernel and who may make user namespaces (AppArmor on Ubuntu,
  SELinux on Fedora), Flatpak's version and its portal, GNOME, the GPU's driver.
- **But CI's containers don't test that.** A container has its distribution's programs and the
  runner's kernel, so Fedora's job has never seen Fedora's kernel or SELinux. Only a VM has them.

So the same suite on the Flatpak in both distributions would run some 900 tests twice for another
mutter and tmux. What differs between them is a matter for real VMs, and for a release, not for every
push.

## Proposed

- **`check`, on Fedora from the checkout,** as today: what the developers run, with mypy and ruff.
- **`check-flatpak`, in place of `check-ubuntu`:** builds the Flatpak, runs the suite on its
  libraries, then installs it and runs the smoke tests. The runner is a VM of Ubuntu's, so without a
  container the smoke tests are the Flatpak on a real Ubuntu.
- **Before a release, the smoke tests in two VMs,** Fedora's and Ubuntu's, from `vm.sh`: a step in
  `RELEASING.md`, whose step 5 is by hand today.

The smoke tests start `flatpak run io.github.mvysny.Horda` under the headless mutter, press real
keys, and look at what arrives: the stand-in code-server was asked for its page, the VM's tmux got
what was typed, a file came through `~/Downloads`. One each for a code tab, a terminal and Files.
`tests/testbed` is no start for them, as it makes the window in its own process too.

Rejected:

- **The checkout on Fedora and only the smoke tests on the Flatpak:** cheaper, but a call that is
  missing in 6.11 shows only where one of the few tests goes.
- **Only the Flatpak, no checkout:** the developers run the checkout, and mypy and ruff aren't in the
  Flatpak.
- **mutter, tmux and the rest built into a Flatpak for the tests:** much to build and to keep up, and
  the trial did without.

## The trial (2026-12-25)

On Fedora 45, the suite in a copy of `build/app`, by `flatpak build`, which gives the SDK as `/usr`
and the Flatpak's own files as `/app`. **776 passed, 78 failed and 52 had errors,** with nothing
changed in the tests. It isn't the sandbox that the user has: `finish-args` don't count there.

- **`--filesystem=host-os` shows the host's `/usr` at `/run/host/usr`,** and its programs run from
  there with the host's own loader and libraries: a wrapper on the PATH for each of mutter, tmux,
  fish, dbus-daemon, sshd and git,
  `/run/host/usr/lib64/ld-linux-x86-64.so.2 --library-path /run/host/usr/lib64 PROGRAM`.
- **mutter needs more:** `/run/host/usr/lib64/mutter-51` in that path too,
  `--mutter-plugin=` with the whole path of its `libdefault.so`, and in its environment
  `GSETTINGS_SCHEMA_DIR`, `XDG_DATA_DIRS`, `__EGL_VENDOR_LIBRARY_DIRS`, `GBM_BACKENDS_PATH` and
  `LIBGL_DRIVERS_PATH`, each at its folder below `/run/host/usr`.
- **pytest is Fedora's,** pure Python, copied and put on `PYTHONPATH`; 3.13 runs it.
- **`QTWEBENGINE_DISABLE_SANDBOX=1`,** as CI has it as root: the Flatpak's Chromium asks Flatpak's
  portal for the page's sandbox, and aborts without it, as on the tests' own D-Bus.
- **One process for each file of tests, three at a time:** some six minutes.

What failed:

- **All but 9 of the 130 are of files that need a program where the SDK has none,** as far as the
  messages say: `sshd`, `sftp-server`, `tmux` and `fish` are looked up in `/usr/bin` or
  `/usr/libexec`, by the tests' own PATH. They want one place that says where the host's programs are.
- **`test_desktop_entry.py`** needs PyGObject, which the Flatpak lacks: it stays with the checkout.
- **Eight were not looked into:** the menu under its tab, 2, in `test_action_menu.py`; the font that
  the user picks, 2, as the SDK may lack the fonts; the tabs' icons; Horda's desktop entry; the
  check of the page's sandbox, 2, in `test_window.py` and `test_sandbox.py`. Any of them may be
  something that a user sees.

## Open

- `Q_runner`: does all this run on GitHub? Not tried. Ubuntu keeps programs from making user
  namespaces, which Flatpak needs, unless a profile of AppArmor's lets them. In a container, others
  build Flatpaks with `--privileged`. The wrappers' paths are Fedora's; Ubuntu's differ.
- `Q_when`: the build takes under 8 minutes, and some 4 GB to fetch the first time; the gate takes
  11 today. Every push, or only master and before a release? What can GitHub's cache keep?
- `Q_libraries_alone`: must the suite wait for the build? Only qtermwidget, fzf and two Python
  packages are ours, and change rarely; kept from an earlier build, with the checkout's `horda/` over
  them, the job would only run the tests.
- `Q_ubuntu`: does Ubuntu go as a place to develop Horda, now that the owner does it on Fedora: its
  CI job, `tests/in-container ubuntu`, its part of `DEVELOPING.md`, and what the code does for
  qtermwidget 2.3.0, which has no links that programs set and no colour for its cursor? Not before
  `check-flatpak` runs. Ubuntu in the VMs and on the boxes stays, and so does the Flatpak there.
- `Q_local`: does a developer get it too, as `tests/in-container flatpak`?
