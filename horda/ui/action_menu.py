"""Horda's menu, which Alt+T opens, ⌥⌘T on a Mac (horda.tab_keys)."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QHideEvent, QKeyEvent, QKeySequence, QWindow
from PySide6.QtWidgets import QMenu, QWidget

Run = Callable[[], object]
"""What an action does."""

KEYS_BACK = 1000
"""ms that a picked action waits at the most for the window to have the keyboard again."""

MODIFIERS = (
    Qt.Key.Key_Alt,
    Qt.Key.Key_AltGr,
    Qt.Key.Key_Control,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Meta,
)


@dataclass(frozen=True)
class Action:
    """A line of the menu."""

    title: str
    run: Run | None
    """None where the tab that is shown has nothing to do it to: the line is greyed out."""
    keys: str
    """The keys that do it, as Qt writes them, such as `Alt+0`, whatever the system."""


def written(keys: str) -> str:
    """Keys as Qt writes them, such as `Ctrl+Alt+W`, as the system's own apps write them: the same
    on Linux, `⌥⌘W` on a Mac."""
    return QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)


class ActionMenu(QMenu):
    """A line for each action, with the keys that do it, so that the menu reminds of them.

    In the menu, the last of an action's keys does it, whatever is held with it, as 0 and Alt+0 do
    for Alt+0; and so do Enter on its line, and a click. Of two actions with the same last key, the
    one that is that key alone, as W beside Ctrl+Alt+W: the other then takes all of its keys. The
    first line that can be picked is chosen from the start. Any other key does what `elsewhere`
    says, if anything: the menu closes, and then the key does that. Escape or a click elsewhere
    closes the menu. A held key's repeats pick nothing, so that the key that opened the menu, held a
    moment too long, does no action of it.

    What was picked runs once the menu is closed and the window has the keyboard again, see
    `_WhenKeysBack`, so that it may move the focus, as a new tab does, or open a dialog.
    """

    def __init__(
        self,
        actions: list[Action],
        elsewhere: Callable[[QKeyEvent], Run | None],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self._window = parent.window()
        self._elsewhere = elsewhere
        self._picked: Run | None = None
        self._keys: dict[Qt.Key, Run] = {}
        self._whole: dict[tuple[Qt.Key, Qt.KeyboardModifier], Run | None] = {}
        """By all of an action's keys, for those with some to hold."""
        for action in actions:
            line = self.addAction(f"{action.title}\t{written(action.keys)}")
            line.setEnabled(action.run is not None)
            # PySide's type stubs lack QKeySequence's [], which PySide has.
            keys = QKeySequence(action.keys)[0]  # type: ignore[index]
            alone = keys.keyboardModifiers() == Qt.KeyboardModifier.NoModifier
            if not alone:
                self._whole[keys.key(), keys.keyboardModifiers()] = action.run
            if action.run is not None:
                run = action.run
                line.triggered.connect(lambda _checked=False, run=run: self._pick(run))
                if alone or keys.key() not in self._keys:
                    self._keys[keys.key()] = run
        first = next((line for line in self.actions() if line.isEnabled()), None)
        if first is not None:
            self.setActiveAction(first)

    def lines(self) -> list[tuple[str, str, bool]]:
        """Each line's title, its keys, and whether it can be picked."""
        split = (line.text().partition("\t") for line in self.actions())
        enabled = (line.isEnabled() for line in self.actions())
        return [(title, keys, on) for (title, _, keys), on in zip(split, enabled, strict=True)]

    def press(self, event: QKeyEvent) -> None:
        """A key that came to the window, as before the menu has the keyboard."""
        if not self._pressed(event) and event.key() == Qt.Key.Key_Escape:
            self.close()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Alt on its own would close a QMenu, as a menu bar's would, and the key after it, such as
        # the 0 of Alt+0, would go nowhere.
        if event.key() in MODIFIERS:
            return
        if not self._pressed(event):
            super().keyPressEvent(event)  # such as Down and Enter; Escape closes the menu

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        picked, self._picked = self._picked, None
        if picked is not None:
            _WhenKeysBack(self._window, picked)
        self.deleteLater()

    def _pressed(self, event: QKeyEvent) -> bool:
        if event.isAutoRepeat():
            return False
        key = Qt.Key(event.key())
        held = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        run = self._whole[key, held] if (key, held) in self._whole else self._keys.get(key)
        run = run or self._elsewhere(event)
        if run is None:
            return False
        self._pick(run)
        return True

    def _pick(self, run: Run) -> None:
        """Runs once the menu is closed. A click or Enter on a line closes it before Qt says
        which line it was."""
        if self.isVisible():
            self._picked = run
            self.close()
        else:
            _WhenKeysBack(self._window, run)


class _WhenKeysBack(QObject):
    """Runs an action once the window has the keyboard again after a menu over it closed, or after
    KEYS_BACK at the most, as when another app took the focus meanwhile.

    mutter gives the keyboard back a moment after the menu closed, and until then Qt's focus window
    is none, or one on its way out. A dialog shown in between asks for the focus from that, and Qt
    6.10 crashed once on such a window that had no platform window left; see R_qt_webengine."""

    def __init__(self, window: QWidget, run: Run) -> None:
        super().__init__(window)  # goes with the window
        self._window = window
        self._run: Run | None = run
        app = QGuiApplication.instance()
        assert isinstance(app, QGuiApplication)
        self._app = app
        app.focusWindowChanged.connect(self._focused)
        QTimer.singleShot(0, self, self._focused)
        QTimer.singleShot(KEYS_BACK, self, self._go)

    def _focused(self, _window: QWindow | None = None) -> None:
        """Not at once: Qt says so in the middle of moving the focus."""
        if QGuiApplication.focusWindow() is self._window.windowHandle():
            QTimer.singleShot(0, self, self._go)

    def _go(self) -> None:
        run, self._run = self._run, None
        if run is None:
            return
        self._app.focusWindowChanged.disconnect(self._focused)
        self.deleteLater()
        run()
