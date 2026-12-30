"""Horda's menu, which Alt+T opens (horda.tab_keys)."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QHideEvent, QKeyEvent, QKeySequence, QWindow
from PySide6.QtWidgets import QMenu, QWidget

Run = Callable[[], object]
"""What an action does."""

KEYS_BACK = 1000
"""ms that a picked action waits at the most for the window to have the keyboard again."""

KEYS_COME = 1000
"""ms that a key waits at the most for the menu to have the keyboard, see U_qt_popup_focus."""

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
    """The keys that do it, as Qt writes them, such as `Alt+0`."""


class WhenKeysBack(QObject):
    """Runs an action once the window has the keyboard again after a menu over it closed, or after
    KEYS_BACK at the most, as when another app took the focus meanwhile.

    mutter gives the keyboard back a moment after the menu closed, and until then Qt's focus window
    is none, or one on its way out. A dialog shown in between asks for the focus from that, and Qt
    6.10 crashed once on such a window that had no platform window left; see R_qt_webengine.

    One for the window's whole life, with one timer: made anew for each action and deleted after it,
    either could crash Horda, see U_pyside_freed_wrapper."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window
        self._runs: list[Run] = []
        self._patience = QTimer(singleShot=True, interval=KEYS_BACK)
        self._patience.timeout.connect(self._go)
        app = QGuiApplication.instance()
        assert isinstance(app, QGuiApplication)
        app.focusWindowChanged.connect(self._focused)

    def run(self, run: Run) -> None:
        self._runs.append(run)
        self._patience.start()
        QTimer.singleShot(0, self, self._focused)

    def _focused(self, _window: QWindow | None = None) -> None:
        """Not at once: Qt says so in the middle of moving the focus."""
        if self._runs and QGuiApplication.focusWindow() is self._window.windowHandle():
            QTimer.singleShot(0, self, self._go)

    def _go(self) -> None:
        self._patience.stop()
        runs, self._runs = self._runs, []
        for run in runs:
            run()


class ActionMenu(QMenu):
    """A line for each action, with the keys that do it, so that the menu reminds of them.

    In the menu, the last of an action's keys does it, whatever is held with it, as 0 and Alt+0 do
    for Alt+0; and so do Enter on its line, and a click. Of two actions with the same last key, the
    one that is that key alone, as W beside Ctrl+Alt+W: the other then takes all of its keys. The
    first line that can be picked is chosen from the start. Any other key does what `elsewhere`
    says, if anything: the menu closes, and then the key does that. Escape or a click elsewhere
    closes the menu. A held key's repeats pick nothing, so that the key that opened the menu, held a
    moment too long, does no action of it.

    A key waits until Qt's focus window is the menu, KEYS_COME at the most: closed before that, the
    menu would leave the window without the keyboard for good, a bug of Qt's; see U_qt_popup_focus.
    Should mutter close the menu meanwhile, as it does where it refuses it the keyboard, the first
    key that does something still does it.

    What was picked runs once the menu is closed and the window has the keyboard again, see
    `WhenKeysBack`, so that it may move the focus, as a new tab does, or open a dialog.
    """

    def __init__(
        self,
        actions: list[Action],
        elsewhere: Callable[[QKeyEvent], Run | None],
        when_keys_back: WhenKeysBack,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self._elsewhere = elsewhere
        self._when_keys_back = when_keys_back
        self._picked: Run | None = None
        self._early: list[QKeyEvent] = []
        """The keys that wait for the menu to have the keyboard, see U_qt_popup_focus."""
        # Python's own, with no parent: deleted with the menu, by Qt, it could crash Horda, see
        # U_pyside_freed_wrapper.
        self._patience = QTimer(singleShot=True, interval=KEYS_COME)
        self._patience.timeout.connect(self._take_early)
        self._keys: dict[Qt.Key, Run] = {}
        self._whole: dict[tuple[Qt.Key, Qt.KeyboardModifier], Run | None] = {}
        """By all of an action's keys, for those with some to hold."""
        for action in actions:
            line = self.addAction(f"{action.title}\t{action.keys}")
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
        app = QGuiApplication.instance()
        assert isinstance(app, QGuiApplication)
        app.focusWindowChanged.connect(self._focused)

    def lines(self) -> list[tuple[str, str, bool]]:
        """Each line's title, its keys, and whether it can be picked."""
        split = (line.text().partition("\t") for line in self.actions())
        enabled = (line.isEnabled() for line in self.actions())
        return [(title, keys, on) for (title, _, keys), on in zip(split, enabled, strict=True)]

    def press(self, event: QKeyEvent) -> None:
        """A key that came to the window, as before the menu has the keyboard."""
        self.keyPressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Alt on its own would close a QMenu, as a menu bar's would, and the key after it, such as
        # the 0 of Alt+0, would go nowhere.
        if event.key() in MODIFIERS:
            return
        if self._has_keys() and not self._early:
            self._take(event)
            return
        if not self._early:
            self._patience.start()
        # A copy, as Qt's own is gone after this; whole, as Horda's keys go by the scan code too.
        copy = QKeyEvent(
            event.type(), event.key(), event.modifiers(), event.nativeScanCode(),
            event.nativeVirtualKey(), event.nativeModifiers(), event.text(), event.isAutoRepeat(),
        )  # fmt: skip
        self._early.append(copy)

    def _has_keys(self) -> bool:
        return QGuiApplication.focusWindow() is self.windowHandle()

    def _focused(self, _window: QWindow | None = None) -> None:
        """Not at once: Qt says so in the middle of moving the focus."""
        if self._early and self._has_keys():
            QTimer.singleShot(0, self, self._take_early)

    def _take_early(self) -> None:
        """The keys that waited, in their order, until one closes the menu."""
        early, self._early = self._early, []
        for event in early:
            if self.isVisible():
                self._take(event)

    def _take(self, event: QKeyEvent) -> None:
        if not self._pressed(event):
            super().keyPressEvent(event)  # such as Down and Enter; Escape closes the menu

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._patience.stop()
        early, self._early = self._early, []
        if self._picked is None:
            any(self._pressed(each) for each in early)  # hidden already, so it runs by itself
        picked, self._picked = self._picked, None
        if picked is not None:
            self._when_keys_back.run(picked)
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
            self._when_keys_back.run(run)
