"""The list that picks the terminals' colours."""

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QKeyEvent, QPainter, QPixmap, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from horda import themes
from horda.themes import Theme
from horda.ui.rows import ENTER

SWATCH = QSize(56, 20)

_SHIFT = Qt.KeyboardModifier.ShiftModifier

_THEME = Qt.ItemDataRole.UserRole
"""Where an item keeps its theme."""


class ThemeList(QWidget):
    """Every theme, each with a swatch of its colours, under a search.

    The theme that is chosen in the list is picked at once, also with the arrow keys, so the
    terminals show it; typing searches, as every word typed is in the name, and picks the first
    match. The list opens at `theme`, in its middle, and takes the focus for the widget. Enter
    closes the dialog it is in, and so does Escape, as any dialog's.

    `on_pick` gets the theme.
    """

    def __init__(self, theme: Theme, on_pick: Callable[[Theme], None]) -> None:
        super().__init__()
        self._on_pick = on_pick
        self._search = QLineEdit()
        self._search.setPlaceholderText("Search themes")
        self._search.setClearButtonEnabled(True)
        self._list = _Themes(self._search)
        self._list.setIconSize(SWATCH)
        for theme_id in themes.ids():
            shown = theme if theme_id == theme.id else themes.read(theme_id)
            item = QListWidgetItem(_swatch(shown), shown.name)
            item.setData(_THEME, shown)
            self._list.addItem(item)
            if shown is theme:
                self._list.setCurrentItem(item)
        self._list.currentItemChanged.connect(self._chosen)
        self._search.textChanged.connect(self._searched)
        self._search.returnPressed.connect(self._close)
        self._list.done.connect(self._close)
        lines = QVBoxLayout(self)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.addWidget(self._search)
        lines.addWidget(self._list, 1)
        # The focus stays in the list, so the arrows go on from the theme; letters go to the search.
        self.setFocusProxy(self._list)

    def _chosen(self, item: QListWidgetItem | None) -> None:
        if item is not None:
            self._on_pick(item.data(_THEME))

    def _searched(self, searched: str) -> None:
        """Picks the first match, so the terminals show it at once."""
        first = None
        for row in range(self._list.count()):
            item = self._list.item(row)
            found = _matches(item.data(_THEME), searched)
            item.setHidden(not found)
            if found and first is None:
                first = item
        if searched and first is not None:
            self._list.setCurrentItem(first)
        self._list.in_sight()

    def _close(self) -> None:
        dialog = self.window()
        if isinstance(dialog, QDialog):
            dialog.accept()


class _Themes(QListWidget):
    """The themes, which hand what is typed to `search`, and Enter to `done`."""

    done = Signal()

    def __init__(self, search: QLineEdit) -> None:
        super().__init__()
        self._search = search
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setUniformItemSizes(True)
        self.setSpacing(2)

    def in_sight(self) -> None:
        """Scrolls the theme that is chosen to the middle of the list."""
        chosen = self.currentItem()
        if chosen is not None and not chosen.isHidden():
            self.scrollToItem(chosen, QAbstractItemView.ScrollHint.PositionAtCenter)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.in_sight()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keeps the theme that is chosen whole in sight: the page settles its size after the
        list is shown, and the preview's with the font's."""
        super().resizeEvent(event)
        chosen = self.currentItem()
        if chosen is not None and not chosen.isHidden():
            self.scrollToItem(chosen, QAbstractItemView.ScrollHint.EnsureVisible)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        held = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in ENTER and not held:
            self.done.emit()
            return
        typed = event.text()
        searching = bool(self._search.text())
        letter = bool(typed) and typed.isprintable() and not held & ~_SHIFT
        letter = letter and bool(typed.strip() or searching)  # a space only between words
        if letter or (event.key() == Qt.Key.Key_Backspace and searching):
            copy = QKeyEvent(event.type(), event.key(), event.modifiers(), typed)
            QCoreApplication.sendEvent(self._search, copy)
            return
        super().keyPressEvent(event)


def _swatch(theme: Theme) -> QIcon:
    """A theme at a glance: its background, a line of text in its foreground, and its red, green,
    yellow, blue, magenta and cyan, in a frame that shows on any background. The same when the
    theme is chosen, where Qt would tint it."""
    width, height = SWATCH.width(), SWATCH.height()
    pixmap = QPixmap(width * 2, height * 2)
    pixmap.setDevicePixelRatio(2)
    painter = QPainter(pixmap)
    marks = [(theme.background, 0, 0, width, height), (theme.foreground, 5, 8, 14, 4)]
    marks += [(colour, 24 + i * 5, 5, 4, 10) for i, colour in enumerate(theme.palette[1:7])]
    for colour, x, y, w, h in marks:
        painter.fillRect(QRectF(x, y, w, h), QColor(colour))
    painter.setPen(QColor(128, 128, 128, 102))
    painter.drawRect(QRectF(0.5, 0.5, width - 1, height - 1))
    painter.end()
    icon = QIcon()
    for mode in (QIcon.Mode.Normal, QIcon.Mode.Selected, QIcon.Mode.Active):
        icon.addPixmap(pixmap, mode)
    return icon


def _matches(theme: Theme, searched: str) -> bool:
    """Every word searched is in the name, case ignored."""
    name = theme.name.casefold()
    return all(word in name for word in searched.casefold().split())
