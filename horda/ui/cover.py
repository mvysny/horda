"""What a Files tab says and asks over its panes: modal for that tab alone, where a QDialog would
hold up every tab of the window. See D_files_tab."""

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QFontDatabase, QKeyEvent, QTextOption
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from horda.copying import Progress
from horda.ui.rows import DESTRUCTIVE, Button, destructive, heading, label

WIDTH = 460
"""How wide a question is."""

DRAWN_EVERY = 100
"""ms between two looks at how far a copy is."""


class Card(QFrame):
    """Something said over the panes. Escape does what `escaped` says."""

    def __init__(self, title: str, escaped: Callable[[], None]) -> None:
        super().__init__()
        self.setObjectName("cover_card")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._escaped = escaped
        self.title = heading(title)
        self.title.setWordWrap(True)
        self.lines = QVBoxLayout(self)
        self.lines.setContentsMargins(24, 20, 24, 18)
        self.lines.setSpacing(12)
        self.lines.addWidget(self.title)

    def first(self) -> QWidget:
        """What gets the keys as the card comes."""
        return self

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._escaped()
        # Any other key ends here, rather than in the panes below.


class Question(Card):
    """A title, a text, and buttons. The first has the keys, so Enter does it, and Escape does the
    last. With `name`, a line to type one in, which Enter in it hands to the first button; with
    `tick`, a box to tick. `red` names the button that loses something for good. The texts may be a
    VM's words: plain."""

    def __init__(
        self,
        title: str,
        text: str,
        buttons: list[tuple[str, Callable[[], None]]],
        *,
        name: str | None = None,
        tick: str = "",
        red: str = "",
    ) -> None:
        super().__init__(title, buttons[-1][1])
        self.setFixedWidth(WIDTH)
        if text:
            said = label(text, wrap=True)
            said.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.lines.addWidget(said)
        self._name = QLineEdit(name or "")
        self._name.setVisible(name is not None)
        self._name.selectAll()
        self._name.returnPressed.connect(buttons[0][1])
        self._asks_name = name is not None
        self._tick = QCheckBox(tick)
        self._tick.setVisible(bool(tick))
        self.lines.addWidget(self._name)
        self.lines.addWidget(self._tick)
        line = QHBoxLayout()
        line.addStretch(1)
        self._buttons = []
        for words, act in buttons:
            button = Button(words)
            if words == red:
                destructive(button)
            button.clicked.connect(lambda _checked=False, act=act: act())
            line.addWidget(button)
            self._buttons.append(button)
        self.lines.addLayout(line)

    @property
    def name(self) -> str:
        return self._name.text()

    @property
    def ticked(self) -> bool:
        return self._tick.isChecked()

    def first(self) -> QWidget:
        return self._name if self._asks_name else self._buttons[0]


class Underway(Card):
    """How far a copy is, and a button to stop it, as Escape does. Enter doesn't: pressed once more
    than needed at the question before, it would stop what it had just started."""

    def __init__(self, title: str, progress: Progress, stop: Callable[[], None]) -> None:
        super().__init__(title, self._stop)
        self.setFixedWidth(WIDTH)
        self._progress = progress
        self._on_stop = stop
        self._name = label(" ")
        self._bar = QProgressBar()
        self._button = Button("Stop")
        self._button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._button.clicked.connect(self._stop)
        self.lines.addWidget(self._name)
        self.lines.addWidget(self._bar)
        line = QHBoxLayout()
        line.addStretch(1)
        line.addWidget(self._button)
        self.lines.addLayout(line)
        timer = QTimer(self)
        timer.timeout.connect(self._look)
        timer.start(DRAWN_EVERY)
        self._look()

    def _look(self) -> None:
        progress = self._progress
        metrics = self._name.fontMetrics()
        width = WIDTH - 60
        shown = metrics.elidedText(progress.name, Qt.TextElideMode.ElideMiddle, width)
        self._name.setText(shown or " ")
        if progress.total > 0:
            self._bar.setRange(0, 1000)
            self._bar.setValue(min(1000, progress.done * 1000 // progress.total))
        else:
            self._bar.setRange(0, 0)  # moves, without saying how far it is

    def _stop(self) -> None:
        if self._button.isEnabled():
            self._button.setEnabled(False)
            self.title.setText("Stopping…")
            self._on_stop()


class Viewer(Card):
    """The start of a text file: plain, whatever is in it. Escape, F3 and Enter close it."""

    def __init__(self, title: str, text: str, note: str, close: Callable[[], None]) -> None:
        super().__init__(title, close)
        self._close = close
        self._text = QPlainTextEdit()
        self._text.setReadOnly(True)
        self._text.setWordWrapMode(QTextOption.WrapMode.NoWrap)
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self._text.setFont(QFont(font.family()))
        self._text.setPlainText(text)
        self.lines.addWidget(self._text, 1)
        line = QHBoxLayout()
        line.addWidget(label(note), 1)
        button = Button("Close")
        button.clicked.connect(lambda: close())
        line.addWidget(button)
        self.lines.addLayout(line)

    @property
    def text(self) -> str:
        return self._text.toPlainText()

    def first(self) -> QWidget:
        return self._text

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_F3, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._close()
            return
        super().keyPressEvent(event)


class Cover(QFrame):
    """Lies over a widget while there is a card to show, and keeps the pointer and the keys from
    what is under it, which is to be disabled meanwhile."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("cover")
        self.setStyleSheet(
            "#cover { background: rgba(0, 0, 0, 0.35); }"
            " #cover_card { background: palette(window); border-radius: 12px;"
            " border: 1px solid rgba(127, 127, 127, 0.5); }"
            # Which button Enter presses has to be plain to see, above all before a file goes.
            " #cover_card QPushButton { padding: 6px 18px; border-radius: 6px;"
            " border: 1px solid rgba(127, 127, 127, 0.5); background: palette(button); }"
            " #cover_card QPushButton:focus { padding: 5px 17px;"
            " border: 2px solid palette(highlight); }"
            " #cover_card QPushButton:hover { background: palette(midlight); }"
            f' #cover_card QPushButton[{DESTRUCTIVE}="true"] {{'
            " background: #c01c28; color: white; }"
            f' #cover_card QPushButton[{DESTRUCTIVE}="true"]:hover {{ background: #d4303c; }}'
        )
        self.card: Card | None = None
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(24, 24, 24, 24)
        self.hide()

    def put(self, card: Card) -> None:
        """In the place of the card before, if any; a Viewer takes all the room."""
        self._take_away()
        self.card = card
        if isinstance(card, Viewer):
            self._grid.addWidget(card, 0, 0)
        else:
            self._grid.addWidget(card, 0, 0, Qt.AlignmentFlag.AlignCenter)
        self.show()
        self.raise_()
        self.focus_card()

    def clear(self) -> None:
        self._take_away()
        self.hide()

    def focus_card(self) -> None:
        """Not while another tab is shown: the keys would go from there into what nobody sees."""
        if self.card is not None and self.isVisible():
            self.card.first().setFocus(Qt.FocusReason.OtherFocusReason)

    def _take_away(self) -> None:
        if self.card is not None:
            self._grid.removeWidget(self.card)
            self.card.hide()
            self.card.deleteLater()
            self.card = None
