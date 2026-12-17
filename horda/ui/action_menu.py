"""The menu that Alt+T opens."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QHideEvent, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QMenu, QWidget

Run = Callable[[], object]
"""What an action does."""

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


class ActionMenu(QMenu):
    """A line for each action, with the keys that do it, so that the menu reminds of them.

    In the menu, the last of an action's keys does it, whatever is held with it, as 0 and Alt+0 do
    for Alt+0; and so do Enter on its line, and a click. The first line that can be picked is
    chosen from the start. Any other key does what `elsewhere` says, if anything: the menu closes,
    and then the key does that. Escape or a click elsewhere closes the menu. A held key's repeats
    pick nothing, so that the key that opened the menu, held a moment too long, does no action of
    it.

    What was picked runs once the menu is closed and the focus is back where it was, so that it
    may move the focus, as a new tab does.
    """

    def __init__(
        self,
        actions: list[Action],
        elsewhere: Callable[[QKeyEvent], Run | None],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self._elsewhere = elsewhere
        self._picked: Run | None = None
        self._keys: dict[Qt.Key, Run] = {}
        for action in actions:
            line = self.addAction(f"{action.title}\t{action.keys}")
            line.setEnabled(action.run is not None)
            if action.run is not None:
                run = action.run
                line.triggered.connect(lambda _checked=False, run=run: self._pick(run))
                # PySide's type stubs lack QKeySequence's [], which PySide has.
                self._keys[QKeySequence(action.keys)[0].key()] = run  # type: ignore[index]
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
            QTimer.singleShot(0, picked)
        self.deleteLater()

    def _pressed(self, event: QKeyEvent) -> bool:
        if event.isAutoRepeat():
            return False
        run = self._keys.get(Qt.Key(event.key())) or self._elsewhere(event)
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
            QTimer.singleShot(0, run)
