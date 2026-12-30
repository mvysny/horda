# The Flatpak's pages get a network namespace of their own

**Waits for Flathub to publish `io.qt.qtwebengine.BaseApp` 6.11 built from 892dd34 or later.** Its
build started on 2026-12-30 at 09:45 UTC,
github.com/flathub-infra/vorarbeiter/actions/runs/52723971852; the three before it were out 3 to 5
hours after the merge.

What was missing and why is in `design/ideas/flatpak.md`, "The page's sandbox". Flathub's patch now
sets the portal's `NoNetwork` flag: in its Chromium since 2026-12-29
(github.com/flathub/org.chromium.Chromium/pull/659), in the BaseApp since 2026-12-30
(github.com/flathub/io.qt.qtwebengine.BaseApp/pull/417). Read in the patches; that
a page of an engine built with it has its own network is still to be seen.

## Is it out?

The first says `success` for `flat-manager/update-repo` once it is. The second is the commit that
`build.sh` would take: it was `785e66ef…` before the fix.

```
gh api repos/flathub/io.qt.qtwebengine.BaseApp/commits/892dd3469416d8d29c630eeded0c60f4fe490d68/status --jq '.statuses[] | "\(.context) \(.state)"'
curl -s https://dl.flathub.org/repo/refs/heads/app/io.qt.qtwebengine.BaseApp/x86_64/6.11
```

`flatpak/newer.py` doesn't answer that: it looks at the commits on GitHub, so it names the fix before
Flathub has built it, and `build.sh` would still take the old engine.

## Then

1. In `tests/smoke/test_flatpak.py`, look at `net` beside `mnt` and `pid`. It has to fail on the
   engine from before the fix, such as Horda 0.2's, and pass on a new build, in a VM.
2. The toast goes by itself, as `horda/sandbox.py` looks at the real namespaces. What was made for the
   known gap can go: `Problem.known` and its text there, what `horda/ui/window.py` does with it, and
   their tests in `test_sandbox.py` and `test_window.py`. A shared network is then said at every tab,
   as anything else that is missing.
3. `docs/troubleshooting.md`, "A toast at each start", goes, or says that it is so up to 0.2.
4. A line in `CHANGELOG.md`, and `design/ideas/flatpak.md` says how it is now.
5. Once a release has it, close github.com/mvysny/horda/issues/32.

No release for this alone is needed: what was missing is a second barrier, and Chromium's filters keep
a page off the network without it.

## Before Horda moves to Qt 6.12

KDE's runtime then brings Qt WebEngine in place of the BaseApp, with a copy of the patch of its own. On
2026-12-30 its branch `qt6.12` still lacked the flag; the BaseApp's maintainer said in its issue 415 that
it is to come there too. Without it the gap is back, and the smoke test of step 1 fails.
