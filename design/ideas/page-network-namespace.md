# The Flatpak's pages get a network namespace of their own

Flathub published the engine that gives them one on 2026-12-30, `io.qt.qtwebengine.BaseApp` 6.11 built from
892dd34, and `build.sh` takes it. What was missing, why, and what the page has now is in
`R_flatpak_page_sandbox`. `tests/smoke` looks at `net` beside `mnt` and `pid`: on Ubuntu 26.04 it fails on
Horda 0.2 and passes on a new build.

## What is left

1. The toast goes by itself, as `horda/sandbox.py` looks at the real namespaces. What was made for the
   known gap can go: `Problem.known` and its text there, what `horda/ui/window.py` does with it, and
   their tests in `test_sandbox.py` and `test_window.py`. A shared network is then said at every tab,
   as anything else that is missing.
2. `docs/troubleshooting.md`, "A toast at each start", goes, or says that it is so up to 0.2.
3. A line in `CHANGELOG.md`, and `R_flatpak_page_sandbox` and `D_flatpak` say how it is now.
4. Once a release has it, close github.com/mvysny/horda/issues/32.

No release for this alone is needed: what was missing is a second barrier, and Chromium's filters keep
a page off the network without it.

## Before Horda moves to Qt 6.12

KDE's runtime then brings Qt WebEngine in place of the BaseApp, with a copy of the patch of its own. On
2026-12-30 its branch `qt6.12` still lacked the flag; the BaseApp's maintainer said in its issue 415 that
it is to come there too. Without it the gap is back, and the smoke test fails.
