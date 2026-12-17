# What Horda does about a page engine that trails Chromium's security fixes

How far it trails is answered in D_qt_webengine and R_qt_webengine_updates. On Fedora, a fix of
Chrome's arrived one to four and a half months later in 2026. On Ubuntu 26.04 none arrives:
`qt6-webengine` 6.10.2, in `universe`, stops at Chrome's fixes of 2026-01-20. It hasn't been
updated since February, and neither Debian nor Qt will update it.

Worse on Ubuntu, per R_qt_webengine_sandbox: a page gets seccomp's filters but no namespaces. Its
process sees the user's files, processes and network as Horda does, should it get past seccomp.
AppArmor's restriction on user namespaces refuses them to Horda's `python3`. On Fedora a page gets
both. On either one, Chromium's browser side, its network service and the GPU's work run in Horda's
own process, unsandboxed.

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
- `Q_ubuntu_sandbox`: the namespaces come back on Ubuntu with an AppArmor profile, unconfined
  with `userns,`, for the checkout's `bin/horda`, as long as it is run by that path (the desktop
  entry and the README do that; `python3 bin/horda` doesn't). Installing it takes root, once per
  checkout path, in `/etc/apparmor.d/`. Horda can't install it, but it could:
  - print the profile and the `sudo` lines to run, in the README or from a `bin/` script;
  - say so in the window when `/proc/sys/kernel/apparmor_restrict_unprivileged_userns` is 1 and
    its own label, `/proc/self/attr/current`, is `unconfined`, so that pages would get no
    namespaces.
- Ubuntu 26.04 could run Qt WebEngine 6.140, which works with its Qt 6.10.2, only from outside
  its archive, from a PPA or built from source (Chromium with it). Either one breaks the third
  promise.
