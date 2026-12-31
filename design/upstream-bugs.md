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
- **Once fixed:** take out what `ActionMenu` does with `_early`, and its two tests in `tests/python/test_action_menu.py`, and run the menu's tests under load, on the Flatpak's libraries, as "Flakes" in `testing.md` has it. If the window still loses the keyboard, it has to be reported after all.

## U_pyside_leftover_wrapper — PySide takes a new C++ object for one that is gone

- **Upstream:** PySide's Shiboken, 6.11.3 and 6.12.1: `shiboken6.wrapInstance`, and `findChildren`. How: `R_qt_webengine`, "`shiboken6.wrapInstance` gives…" and "After `findChildren`…".
- **Seen:** "No terminal in web on tower: Signal source has been deleted", in place of a new terminal, soon after the preferences closed: in 3 of 175 runs of the terminals' tests in CI (2026-12-26). And segfaults of the tests in CI, three on master on 2026-12-30, two of them as a widget that `findChildren` gave was used; the third said only that it was in the event loop. What was left over was the `QTermWidget` of a terminal that was closed, after the tests' `widgets` had asked the window for its widgets. Horda itself never asks the whole window, so its users hardly met it.
- **Horda meanwhile:** what PySide gives first for a widget that qtermwidget made just now is let go, and asked for again: `_wrapped` in `horda/ui/qtermwidget.py`. And once Qt deleted a `QTermWidget`, `_forget` there invalidates PySide's object for it.
- **Report:** ask that `wrapInstance` give no object whose C++ object is gone; same places as `U_pyside_freed_wrapper`, which needs such a leftover too, and whose script leaves some behind: Python's objects for a table's items, after `setRowCount(0)`. PySide then also gives one for what is new at the address: `QListWidget.model()` was a `QListWidgetItem` (2026-12-30).
- **State:** not reported, 2026-12-26, as `U_pyside_freed_wrapper`.
- **Once fixed:** `_wrapped` becomes a plain `wrapInstance`, and `_forget` invalidates nothing.

## U_pyside_freed_wrapper — PySide crashes as Qt deletes an object that Python made and no longer holds

- **Upstream:** PySide's Shiboken, 6.11.3 and 6.12.1, and by its source `dev` of 2026-12-30: `Shiboken::Object::destroy` uses an object that it has just freed. How: `R_qt_webengine`, "PySide may crash as Qt deletes…".
- **Seen:** a segfault of the whole app, so far only in CI, twice in some 250 runs of the menu's tests: soon after a key was picked in Alt+T's menu, whose waiting object was made for each key and deleted after it; and before 2026-12-26 in the tests' `wait_until`, which called `QTimer.singleShot` every 5 ms. None in 243 runs of the menu's tests with what is below.
- **Horda meanwhile:** what is made often isn't deleted by Qt: `WhenKeysBack` in `horda/ui/action_menu.py` is one for the window's life, its timer and the menu's are Python's own, with no parent, and `wait_until` has a timer of its own. Left as they are, as they are seldom made: the other `QTimer.singleShot` with more than 0 ms, as for a toast, and the widgets that go with `deleteLater`.
- **Report:** ask that `destroy` hold a reference to the object until it is done with it. To bugreports.qt.io, project PYSIDE, or the mailing list, lists.qt-project.org/listinfo/pyside. The backtrace, from the top: `BindingManager::releaseWrapper(SbkObject*)`, `Shiboken::Object::destroy(SbkObject*, void*)`, `~QObjectWrapper` or `~QTimerWrapper`, `QObject::event`, `QCoreApplicationPrivate::sendPostedEvents`, `QEventLoop::exec`. This crashed 5 times in 5 with each of the two versions, with `QT_QPA_PLATFORM=offscreen`:

```python
from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtWidgets import QApplication, QTableWidget

app, parent, stale = QApplication([]), QObject(), []
for _ in range(200):
    table = QTableWidget(100, 1)
    model = table.model()
    for i in range(100):
        model.setData(model.index(i, 0), "x")
    stale.append([table.item(i, 0) for i in range(100)])
    table.setRowCount(0)  # Qt deletes the items, and PySide doesn't hear of it
    for _ in range(300):
        QObject(parent).deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
print("no crash")
```

- **State:** not to be reported, the owner's call, 2026-12-30; what "Report" has is ready should that change. On 2026-12-26 the tracker refused to create an issue, "You are not authorized to perform this operation. Please log in", to an owner who was logged in. Whether a newer PySide has fixed it, the script says.
- **Once fixed:** nothing has to go; the tests may use `QTimer.singleShot` again.

## U_apparmor_ssh_keyscan — In a Flatpak on Ubuntu, ssh-keyscan can't look up a name

- **Upstream:** Ubuntu's `apparmor`, 5.0.2-0ubuntu1~26.04.1 and 6.0.0~alpha1-0ubuntu4.1 of 26.10: its profile `ssh-keyscan`. How: `R_apparmor_ssh_keyscan`.
- **Seen:** adding any host by a name fails with "Nothing answers ssh at tower, port 22: getaddrinfo tower: Temporary failure in name resolution"; by its address it works.
- **Horda meanwhile:** nothing, as the owner decided: the manual says to add a host by its address. `getent` could look the name up and give `ssh-keyscan` the address; tried, and it works.
- **Report:** Launchpad 2194257, against `apparmor`: it asks that the profile, or better `abstractions/nameservice-strict`, may read `/run/host/monitor/{resolv.conf,hosts,host.conf}`, where Flatpak has them. With the first two allowed, it works. Launchpad 2191741 is near it: `dig`, by the same abstraction, may not reach systemd-resolved's socket.
- **State:** reported 2026-12-26, no fix yet.
- **Once fixed:** the paragraph on it in `docs/troubleshooting.md` goes, once 26.04 and 26.10 have the fix.

## U_code_server_nested_window — code-server names a window of a folder further up

- **Upstream:** code-server, 4.151.0 and before: `getCandidatesForFile` (`R_code_server_windows`).
- **Seen:** for a file in a worktree inside its project, code-server names the project's window if that came later.
- **Horda meanwhile:** `horda.opening.find_window` looks past such windows (`D_open_paths`). It works with the fix as well: tried on 150 random lists of windows, with 4.151.0's lookup and with a patched one.
- **Report:** https://github.com/coder/code-server/pull/8229, which prefers the longest folder.
- **State:** opened 2026-12-30.
- **Once fixed:** once no VM is likely to have an older code-server, the loop in `find_window`, its `hiding` and `MOST_HIDING` go: it asks once, for the folder and the one above it, and a window named for both shows one above. Horda's own entry stays, as code-server still names any window where none matches.
