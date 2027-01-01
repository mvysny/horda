# The Flatpak moves to Qt 6.12

**Waits for KDE's runtime 6.12 with the page's network namespace,** the open merge request
invent.kde.org/packaging/flatpak-kde-runtime/-/merge_requests/447, and then for Flathub to publish a
runtime built with it. On 2027-01-01 it was still open: its pipeline was green, but an unresolved
discussion blocked it, about KDE's CI and not the change: a job fails without `BST_CACHE_TOKEN`, which
only protected branches have. The answer there since 2026-12-31 is a read-only cache for merge requests;
nobody had made that yet. The published runtime was of 2026-12-25, when last looked at on 2026-12-31.

Moved to before that, Horda would lose what its engine has had since 2026-12-30
(`R_flatpak_page_sandbox`): the smoke test fails, and a toast says so at every code tab. It would also lose
two of Chromium's fixes, of 2026-12-21, CVE-2026-155412 and CVE-2026-155413 in V8's Maglev: the
runtime has Qt WebEngine 6.140.1 as released, and Flathub's BaseApp a later commit of the same branch.
On 2027-01-01 6.140.1, of 2026-12-08, was still Qt's newest tag, so KDE had no release with them to take.

Fixes of 14 more CVEs, of 2026-12-22, are in the branch `140-based` of Qt's qtwebengine-chromium, up to
its commit 2641cf03. On 2027-01-01 nothing had them yet: Qt WebEngine's branch `6.140` and Flathub's
BaseApp were both at 7939a37d, right before them. They don't wait for this move: a BaseApp with them, and
then a release of Horda, brings them too.

## Is it out?

The first says `merged` once it is. The runtime has it if the second's date is later than the merge.

```
curl -s https://invent.kde.org/api/v4/projects/packaging%2Fflatpak-kde-runtime/merge_requests/447 | jq -r '.state, .merged_at'
flatpak remote-info --user flathub org.kde.Platform//6.12 | grep Date
```

Then look whether `org.kde.Sdk.json.in` there names a Qt WebEngine with the two fixes, 6.140.2 or later,
and with whatever else Flathub's BaseApp has by then.

## Then

There is no PySide BaseApp for 6.12: PySide and Qt WebEngine are both in the runtime, by its source.
So `base`, the module `page-engine` and what cleans up after the BaseApps go from the manifest, and
from `build.sh`, `flatpak/newer.py` and `RELEASING.md` what is about them. `D_flatpak_engine` turns
around: Chromium's fixes then come with the runtime's updates, with no release of Horda's.
