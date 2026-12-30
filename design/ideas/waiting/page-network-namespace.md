# The Flatpak's pages have a network namespace of their own

**Waits for the release of Horda 0.3, and for the move to Qt 6.12.** All else is done: the engine that
Flathub published on 2026-12-30 gives each page one, see `R_flatpak_page_sandbox`, and `tests/smoke`
looks for it.

1. Once 0.3 is out, close github.com/mvysny/horda/issues/32.
2. Before Horda moves to Qt 6.12: KDE's runtime then brings Qt WebEngine in place of the BaseApp, with
   a copy of the patch of its own. On 2026-12-30 its branch `qt6.12` still lacked the flag; the BaseApp's
   maintainer said in its issue 415 that it is to come there too. Without it the gap is back: the
   smoke test fails, and a toast says so at every code tab.
