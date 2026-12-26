"""What Projects and the preferences are made of: rows in rounded lists, as GNOME draws its
settings, labels and tooltips that never read markup, and buttons that Enter presses too."""

import html
import time

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeyEvent, QMouseEvent, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

ROW = "row"
"""The object name of a row, for the style sheet."""
CARD = "card"
ERROR = "error"

STYLE = f"""
#{CARD} {{
  border: 1px solid rgba(127, 127, 127, 0.35); border-radius: 12px; background: palette(base);
}}
#{ROW} {{ border: 2px solid transparent; border-radius: 10px; background: transparent; }}
#{ROW}[activatable="true"]:hover {{ background: rgba(127, 127, 127, 0.10); }}
#{ROW}:focus {{ border-color: palette(highlight); }}
QLabel#{ERROR} {{ color: #c01c28; }}
"""
"""Set on the window, so that every row and card in it looks the same."""

ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


def label(text: str = "", *, wrap: bool = False, error: bool = False) -> QLabel:
    """Plain text, never markup: it may come from a VM. An error is red."""
    shown = QLabel(text)
    shown.setTextFormat(Qt.TextFormat.PlainText)
    shown.setWordWrap(wrap)
    if error:
        shown.setObjectName(ERROR)
    return shown


def tooltip(text: str) -> str:
    """For `setToolTip`: `text` as it is, never markup, as it may come from a VM. Qt shows a
    tooltip as markup as soon as it starts like some, such as a folder named `<u>shop`, and has no
    switch for plain text; so this is markup that says the text, its spaces and lines kept."""
    return f'<p style="white-space:pre-wrap">{html.escape(text, quote=False)}</p>'


def heading(text: str, *, big: bool = False) -> QLabel:
    """Bold; `big` over a whole part of a tab, above the groups' own headings."""
    shown = label(text)
    font = shown.font()
    font.setWeight(QFont.Weight.Bold)
    if big:
        font.setPointSizeF(font.pointSizeF() * 1.3)
    shown.setFont(font)
    return shown


DESTRUCTIVE = "destructive"
"""The property of a button that `destructive` made red, for a style sheet that draws buttons."""


def destructive(button: QPushButton) -> None:
    """Red, as its press loses something for good, see D_buttons. By its palette, so that the
    desktop's style still draws it, and one that is disabled stays as grey as any other. A style
    sheet that sets a button's background goes over that, and needs a rule for `DESTRUCTIVE`."""
    button.setProperty(DESTRUCTIVE, True)
    palette = button.palette()
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        # Darker than it shall look: Fusion, Qt's own style, draws a button paler than its colour.
        palette.setColor(group, QPalette.ColorRole.Button, QColor("#8c0f18"))
        palette.setColor(group, QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
    button.setPalette(palette)


class Button(QPushButton):
    """A push button that Enter presses too, as Space does: Qt's own do so only in a dialog."""

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in ENTER and not event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            self.click()
            return
        super().keyPressEvent(event)


def tool_button(tip: str, *, text: str = "", icon: QIcon | None = None) -> QToolButton:
    """A flat button with a sign or an icon, which says what it does in its tooltip, plain text.
    It never takes the focus: a click leaves it where it was."""
    button = QToolButton()
    button.setText(text)
    if icon is not None:
        button.setIcon(icon)
    button.setToolTip(tooltip(tip))
    button.setAutoRaise(True)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return button


class MenuButton(QToolButton):
    """A flat button that opens `menu` under it as it is pressed, by the pointer or by the keys,
    and goes on at once. Not QToolButton's own menu, which waits in a loop of its own until the
    menu closes, with Qt 6.10 also when a key opened it (R_qt_menus): so would whatever pressed it.
    A press that Qt hands on as the menu closes, a click on the button while its menu is open,
    only closes it, as QToolButton's does."""

    def __init__(self, tip: str, menu: QMenu, *, text: str = "") -> None:
        super().__init__(autoRaise=True)
        self.setText(text)
        self.setToolTip(tooltip(tip))
        self._menu = menu
        self._closed = 0.0
        """When the menu closed, by time.monotonic()."""
        menu.aboutToHide.connect(self._close)
        self.pressed.connect(self._open)

    def menu(self) -> QMenu:
        """The menu it opens; Qt doesn't know it as the button's, see the class."""
        return self._menu

    def _close(self) -> None:
        self._closed = time.monotonic()

    def _open(self) -> None:
        # The menu takes the pointer or the key, so the button would stay down.
        self.setDown(False)
        clicked = QApplication.mouseButtons() != Qt.MouseButton.NoButton
        if not (clicked and time.monotonic() - self._closed < 0.2):
            self._menu.popup(self.mapToGlobal(QPoint(0, self.height())))


class Spinner(QProgressBar):
    """Says that something is under way, without saying how far it is."""

    def __init__(self) -> None:
        super().__init__()
        self.setRange(0, 0)
        self.setTextVisible(False)
        self.setFixedWidth(48)
        self.setFixedHeight(8)


class Row(QFrame):
    """A line of a list: a title, a subtitle under it, and widgets before and after them.

    It takes the focus, and Up and Down move it to the row above or below in the window; Up on the
    topmost row, to what Shift+Tab goes to, such as the search above the rows. An `activatable`
    row is `activated` by a click or by Enter. Texts are plain, never markup.
    """

    activated = Signal()

    def __init__(self, *, activatable: bool = False, selectable: bool = False) -> None:
        """`selectable`: the subtitle can be selected, as it may say what to type in a
        terminal."""
        super().__init__()
        self.setObjectName(ROW)
        self.setProperty("activatable", activatable)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, activatable)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._activatable = activatable
        self._title = label()
        self._subtitle = label(wrap=True)
        self._subtitle.setVisible(False)
        dim(self._subtitle)
        if selectable:
            self._subtitle.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(self._title)
        text.addWidget(self._subtitle)
        self._prefixes = QHBoxLayout()
        self._suffixes = QHBoxLayout()
        line = QHBoxLayout(self)
        line.setContentsMargins(10, 6, 10, 6)
        line.setSpacing(10)
        line.addLayout(self._prefixes)
        line.addLayout(text, 1)
        line.addLayout(self._suffixes)

    def title(self) -> str:
        return self._title.text()

    def set_title(self, text: str) -> None:
        self._title.setText(text)

    def dim_title(self, dimmed: bool) -> None:
        """Greys the title out, as for something that is off."""
        self._title.setEnabled(not dimmed)

    def subtitle(self) -> str:
        return self._subtitle.text()

    def set_subtitle(self, text: str) -> None:
        self._subtitle.setText(text)
        self._subtitle.setVisible(bool(text))

    def add_prefix(self, widget: QWidget) -> None:
        self._prefixes.addWidget(widget)

    def add_suffix(self, widget: QWidget) -> None:
        self._suffixes.addWidget(widget)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        held = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if held == Qt.KeyboardModifier.NoModifier:
            if event.key() in (*ENTER, Qt.Key.Key_Space) and self._activatable:
                self.activated.emit()
                return
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self._move(1 if event.key() == Qt.Key.Key_Down else -1)
                return
        super().keyPressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        inside = self.rect().contains(event.position().toPoint())
        if self._activatable and event.button() == Qt.MouseButton.LeftButton and inside:
            self.activated.emit()
            return
        super().mouseReleaseEvent(event)

    def _move(self, step: int) -> None:
        """To the row before or after, in the order `rows_in` reads them in the window: also in
        another list, and from the bottom of a column to the top of the next."""
        shown = rows_in(self.window())
        place = shown.index(self) + step
        if 0 <= place < len(shown):
            shown[place].setFocus(Qt.FocusReason.TabFocusReason)
            show(shown[place])
        elif place < 0:
            self.focusPreviousChild()


def rows_in(widget: QWidget) -> list[Row]:
    """The rows that are shown in the widget, as they read, also across lists: a column from the
    top, then the column to its right. Every row of a column starts at the same place, as a row
    is as wide as its list, and a list as its column."""

    def place(row: Row) -> tuple[int, int]:
        at = row.mapTo(widget, QPoint())
        return at.x(), at.y()

    shown = [row for row in widget.findChildren(Row) if row.isVisible()]
    shown.sort(key=place)
    return shown


class Group(QWidget):
    """Rows under a title, in a rounded card. Other widgets that it holds, such as what went
    wrong, come between the title and the card. The card is gone while there are no rows."""

    def __init__(self, title: str = "") -> None:
        super().__init__()
        self._title = heading(title)
        self._header = QHBoxLayout()
        self._header.setContentsMargins(4, 0, 0, 0)
        self._header.addWidget(self._title, 1)
        self._notes = QVBoxLayout()
        self._card = QFrame()
        self._card.setObjectName(CARD)
        self._list = QVBoxLayout(self._card)
        self._list.setContentsMargins(3, 3, 3, 3)
        self._list.setSpacing(0)
        self._card.setVisible(False)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(8)
        whole.addLayout(self._header)
        whole.addLayout(self._notes)
        whole.addWidget(self._card)
        self._title.setVisible(bool(title))

    def title(self) -> str:
        return self._title.text()

    def set_title(self, text: str) -> None:
        self._title.setText(text)
        self._title.setVisible(bool(text))

    def set_header_suffix(self, widget: QWidget) -> None:
        self._header.addWidget(widget)

    def add(self, widget: QWidget) -> None:
        """A row goes into the card, at its end; anything else above it."""
        if isinstance(widget, Row):
            self._list.addWidget(widget)
            self._card.setVisible(True)
        else:
            self._notes.addWidget(widget)

    def remove(self, widget: QWidget) -> None:
        """Takes the widget out, without deleting it: it may come back."""
        widget.hide()
        widget.setParent(None)
        self._card.setVisible(self._list.count() > 0)

    def rows(self) -> list[Row]:
        """In their order."""
        items = (self._list.itemAt(i) for i in range(self._list.count()))
        return [row for item in items if item is not None and isinstance(row := item.widget(), Row)]


class Clamp(QWidget):
    """Its child in the middle, at most `width` wide: rows wider than that are hard to read
    across."""

    def __init__(self, child: QWidget, width: int) -> None:
        super().__init__()
        child.setMaximumWidth(width)
        child.setSizePolicy(QSizePolicy.Policy.Expanding, child.sizePolicy().verticalPolicy())
        self._line = QHBoxLayout(self)
        self._line.setContentsMargins(0, 0, 0, 0)
        self._line.addStretch(1)
        self._line.addWidget(child, 1000)
        self._line.addStretch(1)

    def lean(self, edge: Qt.AlignmentFlag | None) -> None:
        """The child against the edge, `AlignLeft` or `AlignRight`, as a column is against the one
        beside it; None, back in the middle."""
        self._line.setStretch(0, 0 if edge == Qt.AlignmentFlag.AlignLeft else 1)
        self._line.setStretch(2, 0 if edge == Qt.AlignmentFlag.AlignRight else 1)


DIM = 0.65
"""How much of the text's colour a paler text has, as a subtitle's."""


def dim(widget: QWidget) -> None:
    """Its text paler, as a subtitle's is, but still selectable, unlike a disabled one's."""
    palette = widget.palette()
    colour = palette.color(QPalette.ColorRole.WindowText)
    colour.setAlphaF(DIM)
    palette.setColor(QPalette.ColorRole.WindowText, colour)
    widget.setPalette(palette)


def show(widget: QWidget) -> None:
    """Scrolls the area that holds the widget, if any, until the widget is in sight."""
    parent = widget.parentWidget()
    while parent is not None and not isinstance(parent, QScrollArea):
        parent = parent.parentWidget()
    if parent is not None:
        parent.ensureWidgetVisible(widget)
