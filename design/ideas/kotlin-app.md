# Horda in Kotlin, on QtJambi

Horda rewritten in Kotlin on the JVM, with the Qt, Qt WebEngine and qtermwidget that it has now,
reached through QtJambi, Qt's binding for Java. It came up on 2026-12-25 from the owner's question
which language they would pick for a rewrite: they lean to one more object-oriented than Python,
without global functions, with a garbage collector and exceptions, and with a first-class binding to
a browser and a terminal. Nothing is decided; a prototype ran, and it is in `kotlin-app/`. The other
rewrite, on Electron, is `electron-app.md`.

## The prototype

`kotlin-app/try.sh OUT` builds and runs it, after `tests/in-container fedora` made the image that it
starts from: Wikipedia and vscode.dev in two web views over two qtermwidgets in one window, natively
on Wayland. `Containerfile` has the steps, `build-qtjambi.sh` builds QtJambi, `QTermWidget.kt` is the
counterpart of `horda/ui/qtermwidget.py`, `Main.kt` the window, `drive.py` presses the keys.

**[verified 2026-12-25: Kotlin 2.5.0, Java 25, QtJambi 6.12.1, a Fedora 45 container, mutter 51.2
headless, no GPU, Chromium's sandbox off, as it runs as root.]** The scripts were tidied up after the
build: run once more, `build-qtjambi.sh` found nothing left to compile, so it hasn't yet built QtJambi
from nothing in this form.

- qtermwidget works, in about 80 lines and without C++, though QtJambi knows nothing of it. Java's FFM
  API calls the mangled symbols that Horda calls through ctypes, and `QNativePointer` wraps a C++
  pointer and gives it, as shiboken does. Real keys, the text read back, a font, qtermwidget's own
  signals and its pty, written as Horda writes it, all worked.
- An exception in a slot is logged with its stack trace, and the app runs on.
- An event filter for the whole application, which crashes PySide once a web view takes the focus
  (`R_qt_webengine`), took a focused page and its keys without a crash.
- `QWebEnginePage.createWindow`, overridden in Kotlin, is called.
- QtJambi's `connect` ends in a vararg, so Kotlin's lambda can't follow the parentheses:
  `connect(QMetaObject.Slot1<Boolean> { … })`.

## What it would give

- **The owner's leans:** classes, null safety, exceptions and a compiler's types in place of
  `mypy --strict`. Kotlin has functions outside classes too, so a convention would have to rule them
  out; Java has none, but no null safety either.
- **The same page engine and window as now,** so `D_qt_webengine` holds, and what the research says of
  Qt, qtermwidget, ssh and tmux stays true. None of JCEF's troubles (`waiting/macos-client.md`).

## What it would cost

- **A complete rewrite,** of about 18,000 lines in `horda/`, for the same product: the same engine, with
  Chromium's network service and the GPU's work still in Horda's own process. Electron would at least
  move those out.
- **One maintainer:** GitHub names a single contributor to QtJambi. PySide is Qt's own.
- **QtJambi built by ourselves.** Its files on Maven Central don't load with Fedora 45's Qt, though both
  are 6.12.1: they want the symbol version `Qt_6_PRIVATE_API`, and Fedora's Qt has
  `Qt_6.12_PRIVATE_API`. Its docs say to build it for a distribution's Qt. That took 31 minutes on 4
  CPUs with most modules left out; its CMake build, the default, doesn't find Fedora's Qt and says
  itself that it is unverified on Linux, so it goes through qmake. Fedora has no package of it.
- **Tied to Qt's minor version:** each release of QtJambi is for one, the latest and the LTS ones.
- **Heavier:** the app's own process took 785 MB with the prototype's window, the same in PySide
  605 MB; it showed after 2 to 3 s, in PySide after 0.5 s, not counting Python's own start. QtJambi
  unpacks its native files at each start, unless `io.qt.deploymentdir` keeps them.
- **The promise "Reviewable before it runs"** says Python, installed as its source. What runs would be a
  build's jars, as a Flatpak's are allowed to be where it names its sources by hash (`D_reviewable`).
- **Licence:** QtJambi is LGPL 2.1 or GPL 3.

## Open questions

- `Q_worth_it`: what would make a rewrite for the language alone worth it? Claude's advice on
  2026-12-25: stay on Python, as the product wouldn't get better; functions can move into classes there.
- `Q_kotlin_or_java`: null safety, or no functions outside classes?
- `Q_flatpak`: does QtJambi build against the Qt of Flathub's BaseApp, 6.11.3, and does the patched
  sandbox for pages work from a JVM? 6.11.3 of QtJambi is out.
- `Q_not_tried`: drawing with the GPU, Chromium's sandbox, qtermwidget's hot spots, and days of real
  use, where the garbage collector and Qt's own deleting would have to agree.
- `Q_tests`: `tests/support/desktop.py` presses real keys in any window, as it did here, but most tests look
  into Horda's Python objects.
