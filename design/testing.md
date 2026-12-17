# Testing

How Horda is checked away from CI's Fedora, and what the tests' surroundings lack that a desktop
has: what running `bin/check`, the tests and pictures of the window has taught. Why the tests
drive the real window is a convention in `AGENTS.md`; what one test or helper does is its doc
comment; what Qt or another upstream does in general is `research.md`'s. No slugs: cite a section
by its heading.

---

## The gate away from Fedora

`bin/check` needs Fedora's packages, `ruff`, `mutter` and the rest of `.github/workflows/ci.yml`'s
list; a host that runs Horda, such as Ubuntu, may have none of them. It runs in podman instead:

- **An image as CI's container is:** `FROM registry.fedoraproject.org/fedora:45`, `dnf install`
  ci.yml's list, then `usermod -p '*' root`, as sshd refuses a locked account, and
  `git config --global --add safe.directory '*'`, as the checkout belongs to another user.
- **On a copy, inside the container:** mount the checkout read-only and copy it from a script
  mounted beside it, with `tar --exclude=./.claude -cf - . | tar -xf - -C /tmp/w`. Without
  `.claude/`: a worktree of another session there would be read by ruff and collected by pytest.
  The script and any throwaway test are mounted outside the checkout's mount and copied in:
  bind-mounting a file into it leaves an empty file of that name in the checkout.
- **From a worktree, the repository at its own path:** `-v <repository>:<repository>:ro -w
  <worktree>`. A worktree's `.git` is a file that names the repository by that path; under any
  other, the doc tripwires die with "gitfile does not point to a valid repository".
- `--network=none`: nothing in the gate needs one.
- **An image grown by layering keeps what ci.yml dropped.** When CI fails and the container
  passes, diff ci.yml's list against `rpm -qa` in the image first: on 2026-12-16 a container that
  still had the monospace fonts passed three terminal tests that CI, without them, failed.
- The whole gate takes about five minutes, nearly all of it pytest: while working, `-k` with the
  tests at hand, and the gate once at the end.
- MESA's warnings about EGL and Zink are noise: the container has no GPU, and Chromium draws
  without one.

## Seeing a new test fail

A test that passes may pass without the change. Before trusting it, run it once on a second copy
in the container, with the change undone there by `sed` but whatever the test imports kept: it
must fail, and for the reason it is about. The test of the tabs' icons failed on Adwaita's own
`#2e3436` before their colour was fixed, and passed after.

## What the tests' Qt lacks

- **No icon theme.** Qt there takes `hicolor`, which has none of Adwaita's icons, so
  `QIcon.fromTheme` finds nothing and Horda's icons fall back: the bell to 🔔, a terminal's and
  Projects' to none. On GNOME, Qt takes Adwaita. A test about an icon sets Adwaita itself, as the
  `adwaita` fixture in `tests/test_window.py` does, and clears the icons that `@cache` keeps,
  before and after, or they leak into the next test.
- **Root, in CI and in the container,** which Chromium's sandbox refuses: `tests/desktop.py`
  turns it off.

## Pictures and mockups

- **The real window:** a throwaway test that calls `tests.window.save_png`, in the container's
  copy. Not `bin/testbed`: it opens the code-server of this computer, and what it types lands in
  real files.
- **A proposal:** drawn offscreen from Horda's own widgets and style sheets rather than in HTML,
  on any host with PySide6: `QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=2 python3 mockup.py`, light
  and dark by the application's palette, one sheet per palette. Offscreen:
  - Qt finds no icon theme either: `QIcon.setThemeSearchPaths(["/usr/share/icons", ...])` and
    `QIcon.setThemeName("Adwaita")` before the first icon is made.
  - A top level's `adjustSize()` doesn't apply a layout's height for width, as the title bar's
    `_Flow` has: once the sheet is shown, give each strip of tabs
    `flow.heightForWidth(strip.width())` as its minimum height, or the rows it wraps onto are cut
    off.
  - `grab()` gives a pixmap at the scale factor's device pixel ratio: draw it onto a sheet into a
    target rectangle of its pixel size, or it comes out at half the size.
  - Importing `horda.ui` loads Qt WebEngine, which works offscreen.
  - The window's buttons are Fusion's, not GNOME's.
