# What Horda does about a page engine that trails Chromium's security fixes

How far it trails is answered in D_qt_webengine and R_qt_webengine_updates. On Fedora, a fix of
Chrome's arrived one to four and a half months later in 2026. On Ubuntu 26.04 none arrives:
`qt6-webengine` 6.10.2, in `universe`, stops at Chrome's fixes of 2026-01-20. It hasn't been
updated since February, and neither Debian nor Qt will update it.

The sandbox is dealt with (D_qt_webengine, R_qt_webengine_sandbox): the README gives Ubuntu the
AppArmor profile that brings back a page's namespaces, and a toast says so at every code tab whose
page lacks any of the sandbox. What remains is the old Chromium itself. A sandbox doesn't cover
Chromium's browser side, its network service and the GPU's work, which run in Horda's own process,
just as old.

- `Q_remedy`: what Horda does about it.
  - Say so in the window, as it does for a VM whose network isn't clean. Horda can read its
    engine's patch level, `qWebEngineChromiumSecurityPatchVersion()`, but it can't learn today's
    Chrome without asking Google. So it either goes by the host (on Ubuntu or Debian, Qt WebEngine
    gets no security support), or shows the level with a date from a table Horda keeps up to date
    itself.
  - Keep it to Fedora, as the third promise already words it ("on Fedora's packages alone"): drop
    Ubuntu from the README's Install and from CI, or keep it there as "runs, but without the page
    engine's fixes".
  - Both: the README points to Fedora, and on Ubuntu the window says that the pages run on a
    Chromium with no fixes since January.
- Ubuntu 26.04 could run Qt WebEngine 6.140, which works with its Qt 6.10.2, only from outside
  its archive, from a PPA or built from source (Chromium with it). Either one breaks the third
  promise.
