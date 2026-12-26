# Upstream bugs

Bugs of what Horda stands on that we found and that nobody has been told of yet: ready to report, for
whoever gets an account that works, and for an idea or a workaround to point at. Cite by slug,
`U_<slug>`; no script checks these, unlike `D_` and `R_`. What upstream does, and how we know, is in
`research.md`, and only linked here. An entry has:

- **Upstream:** whose bug it is, and the versions known to have it.
- **Seen:** what goes wrong for Horda.
- **Horda meanwhile:** what works around it, to be taken out once the bug is gone; or nothing.
- **Report:** where, what to ask for, and what is still missing.
- **State:** where it stands, with a date.

Reported, an entry gets its link. It goes once Horda's Flatpak has the fix and the workaround is
gone; what lasts of it is in `research.md`.

---

## U_qt_popup_focus — A window stays without the keyboard after a menu that closed quickly

- **Upstream:** Qt's Wayland plugin, 6.11.3 and 6.12.1: `QWaylandDisplay::handleWaylandSync`. How it comes about: `R_qt_webengine`, "A popup that closes before…".
- **Seen:** Alt+T and a key typed quickly while Horda is busy, and then no key reaches Horda until something else moves the focus.
- **Horda meanwhile:** Alt+T's menu holds a key back until it has the keyboard (`horda/ui/action_menu.py`). Any other menu or dialog can still do it.
- **Report:** ask for a backport of qtbase's ec53b5fd7e, "wayland: Report window activation immediately", which `dev` has and the branches 6.11 and 6.12 don't. Either to Qt, bugreports.qt.io, project QTBUG; or to KDE, for a patch in its Flatpak runtime, which Horda runs on and which patches qtbase already: invent.kde.org/packaging/flatpak-kde-runtime, branches `qt6.11` and `qt6.12`. Missing: a try of Qt with that commit, as that it cures this is only read out of the source; and a small program that shows the bug.
- **State:** not reported, 2026-12-26: Qt's tracker refused to create an issue, "You are not authorized to perform this operation. Please log in", to an owner who was logged in. KDE not tried.

## U_pyside_singleshot — PySide crashes in QTimer.singleShot, once in a great many

- **Upstream:** PySide's Shiboken, 6.11.3, and by its source probably 6.12.1: `Shiboken::Object::destroy` uses an object that it may just have freed. How: `R_qt_webengine`, "PySide may crash as the `QTimer`…".
- **Seen:** a segfault of the whole app, so far only in the tests, which called it every 5 ms.
- **Horda meanwhile:** the tests' `wait_until` has a timer of its own. Horda itself still calls `QTimer.singleShot` with more than 0 ms, but seldom, as for a toast.
- **Report:** ask that `destroy` hold a reference to the object until it is done with it. To bugreports.qt.io, project PYSIDE, or the mailing list, lists.qt-project.org/listinfo/pyside. Missing: a small program that crashes; 2.6 million timers alone didn't. The backtrace, from the top: `BindingManager::releaseWrapper(SbkObject*)`, `Shiboken::Object::destroy(SbkObject*, void*)`, `~QTimerWrapper`, `QObject::event`, `QCoreApplicationPrivate::sendPostedEvents`, `QEventLoop::exec`.
- **State:** not reported, 2026-12-26: the same tracker. The mailing list not tried.
