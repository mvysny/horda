# Upstream bugs

Bugs of what Horda stands on that we found and that no release has fixed yet: the ones to report, ready
for whoever gets an account that works, and the ones only to wait for. An idea or a workaround can
point at them. Cite by slug, `U_<slug>`; no script checks these, unlike `D_` and `R_`. What upstream does,
and how we know, is in `research.md`, and only linked here. An entry has:

- **Upstream:** whose bug it is, and the versions known to have it.
- **Seen:** what goes wrong for Horda.
- **Horda meanwhile:** what works around it; or nothing.
- **Report:** where, what to ask for, and what is still missing; or that there is no need, and why.
- **State:** where it stands, with a date.
- **Once fixed:** what to take out of Horda, and how to see that it may go.

An entry goes once Horda's Flatpak has the fix and the workaround is gone; what lasts of it is in
`research.md`.

---

## U_qt_popup_focus — A window stays without the keyboard after a menu that closed quickly

- **Upstream:** Qt's Wayland plugin, 6.11.3 and 6.12.1: `QWaylandDisplay::handleWaylandSync`. How it comes about: `R_qt_webengine`, "A popup that closes before…".
- **Seen:** Alt+T and a key typed quickly while Horda is busy, and then no key reaches Horda until something else moves the focus.
- **Horda meanwhile:** Alt+T's menu holds a key back until it has the keyboard (`horda/ui/action_menu.py`). Any other menu or dialog can still do it.
- **Report:** no need: qtbase's `dev` has ec53b5fd7e, "wayland: Report window activation immediately", of 2026-11-12, and Horda moves on to a new Qt anyway. That it cures this is read out of the source, not tried.
- **State:** waiting for a release with it, 2026-12-26: the branches 6.11 and 6.12 don't have it, so probably 6.13, and then a KDE runtime of that Qt.
- **Once fixed:** take out what `ActionMenu` does with `_early`, and its two tests in `tests/test_action_menu.py`, and run the menu's tests under load, on the Flatpak's libraries, as "Flakes" in `testing.md` has it. If the window still loses the keyboard, it has to be reported after all.

## U_pyside_leftover_wrapper — PySide takes a new C++ object for one that is gone

- **Upstream:** PySide's Shiboken, 6.11.3: `shiboken6.wrapInstance`. How: `R_qt_webengine`, "`shiboken6.wrapInstance` gives…".
- **Seen:** "No terminal in web on tower: Signal source has been deleted", in place of a new terminal, soon after the preferences closed: in 3 of 175 runs of the terminals' tests in CI (2026-12-26). Which object was left over there wasn't seen.
- **Horda meanwhile:** what PySide gives first for a widget that qtermwidget made just now is let go, and asked for again: `_wrapped` in `horda/ui/qtermwidget.py`.
- **Report:** ask that `wrapInstance` give no object whose C++ object is gone; same places as `U_pyside_singleshot`, which needs such a leftover too. Missing: what leaves one behind.
- **State:** not reported, 2026-12-26, as `U_pyside_singleshot`.
- **Once fixed:** `_wrapped` becomes a plain `wrapInstance`.

## U_pyside_singleshot — PySide crashes in QTimer.singleShot, once in a great many

- **Upstream:** PySide's Shiboken, 6.11.3, and by its source probably 6.12.1: `Shiboken::Object::destroy` uses an object that it may just have freed. How: `R_qt_webengine`, "PySide may crash as the `QTimer`…".
- **Seen:** a segfault of the whole app, so far only in the tests, which called it every 5 ms.
- **Horda meanwhile:** the tests' `wait_until` has a timer of its own. Horda itself still calls `QTimer.singleShot` with more than 0 ms, but seldom, as for a toast.
- **Report:** ask that `destroy` hold a reference to the object until it is done with it. To bugreports.qt.io, project PYSIDE, or the mailing list, lists.qt-project.org/listinfo/pyside. Missing: a small program that crashes; 2.6 million timers alone didn't. The backtrace, from the top: `BindingManager::releaseWrapper(SbkObject*)`, `Shiboken::Object::destroy(SbkObject*, void*)`, `~QTimerWrapper`, `QObject::event`, `QCoreApplicationPrivate::sendPostedEvents`, `QEventLoop::exec`.
- **State:** not reported, 2026-12-26: the tracker refused to create an issue, "You are not authorized to perform this operation. Please log in", to an owner who was logged in. The mailing list not tried.
- **Once fixed:** nothing has to go; the tests may use `QTimer.singleShot` again.

## U_apparmor_ssh_keyscan — In a Flatpak on Ubuntu, ssh-keyscan can't look up a name

- **Upstream:** Ubuntu's `apparmor`, 5.0.2-0ubuntu1~26.04.1 and 6.0.0~alpha1-0ubuntu4.1 of 26.10: its profile `ssh-keyscan`. How: `R_apparmor_ssh_keyscan`.
- **Seen:** adding any box by a name fails with "Nothing answers ssh at tower, port 22: getaddrinfo tower: Temporary failure in name resolution"; by its address it works.
- **Horda meanwhile:** nothing, as the owner decided: the README says to add a box by its address. `getent` could look the name up and give `ssh-keyscan` the address; tried, and it works.
- **Report:** on Launchpad, against `apparmor`: ask that the profile, or better `abstractions/nameservice-strict`, may read `/run/host/monitor/{resolv.conf,hosts,host.conf}`, where Flatpak has them. With the first two allowed, it works. Launchpad 2191741 is near it: `dig`, by the same abstraction, may not reach systemd-resolved's socket.
- **State:** not reported yet, 2026-12-26: the text is written, and the owner has the Launchpad account.
- **Once fixed:** the README's paragraph on it goes, once 26.04 and 26.10 have the fix.
