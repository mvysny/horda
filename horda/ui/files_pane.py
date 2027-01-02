"""One pane of a Files tab: the list of what a folder holds, as a commander shows it."""

import os
import time
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QFocusEvent,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPalette,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from horda.files import Entry, Kind, inside, readable, split
from horda.ui.rows import ENTER, dim, heading, label, tool_button, tooltip
from horda.ui.tint import mix, rgba, text_colour

UP = Entry(b"..", Kind.FOLDER, opens=True)
"""The first line of every folder but the root."""

TURN = "\u21c4"
"""The sign on the button that turns the right pane."""

_FOLDER, _LINK, _BROKEN, _RUNS = "#3584e4", "#00b4c8", "#e01b24", "#26a269"
"""The hues that a name is tinted with, as `ls` and `eza` have them: blue, cyan, red and green."""

_TINT = 0.7
"""How much of the hue there is in the name's colour; the rest is the text's."""

_HEADERS = ("Name", "Size", "Modified")
_NOWHERE = QModelIndex()
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
_NO_MODIFIER = Qt.KeyboardModifier.NoModifier
_SHIFT = Qt.KeyboardModifier.ShiftModifier
_CTRL = Qt.KeyboardModifier.ControlModifier
_ALT = Qt.KeyboardModifier.AltModifier


class _Entries(QAbstractTableModel):
    """The lines of the list, and which of them are marked."""

    def __init__(self) -> None:
        super().__init__()
        self.entries: list[Entry] = []
        self.marked: set[bytes] = set()

    def fill(self, entries: list[Entry], marked: set[bytes]) -> None:
        self.beginResetModel()
        self.entries = entries
        self.marked = marked & {each.name for each in entries}
        self.endResetModel()

    def toggle(self, row: int) -> None:
        """Marks the line, or takes its mark away; `..` has none."""
        if not 0 <= row < len(self.entries) or self.entries[row] is UP:
            return
        self.marked ^= {self.entries[row].name}
        self._drawn_anew(row, row)

    def mark(self, rows: range) -> None:
        self.marked |= {self.entries[row].name for row in rows if self.entries[row] is not UP}
        self._drawn_anew(rows.start, rows.stop - 1)

    def unmark(self) -> None:
        self.marked = set()
        self._drawn_anew(0, len(self.entries) - 1)

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = _NOWHERE) -> int:
        return 0 if parent.isValid() else len(self.entries)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = _NOWHERE) -> int:
        return 0 if parent.isValid() else len(_HEADERS)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return _HEADERS[section]
        return None

    def data(
        self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        entry = self.entries[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            said = (said_name, said_size, said_time)[index.column()](entry)
            return f"{said}  ✓" if index.column() == 0 and entry.name in self.marked else said
        if role == Qt.ItemDataRole.TextAlignmentRole and index.column() == 1:
            return _RIGHT
        if role == Qt.ItemDataRole.FontRole and entry.name in self.marked:
            bold = QFont()
            bold.setBold(True)
            return bold
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == 0:
            return name_colour(entry)
        return None

    def _drawn_anew(self, first: int, last: int) -> None:
        if first <= last:
            self.dataChanged.emit(self.index(first, 0), self.index(last, len(_HEADERS) - 1))


class _List(QTreeView):
    """The list, with a commander's keys. One line has the cursor, and any number are marked, in
    bold with a `✓` after the name, which moving the cursor leaves alone."""

    entered = Signal()
    went_in = Signal()
    """Right: into a folder alone, where Enter shows a file too."""
    went_up = Signal()
    left = Signal()
    """Tab: the other pane's turn."""
    hidden_toggled = Signal()
    focused = Signal()
    marks_changed = Signal()

    def __init__(self, model: _Entries) -> None:
        super().__init__()
        self._entries = model
        self.setModel(model)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setUniformRowHeights(True)
        self.setAllColumnsShowFocus(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setFrameShape(QFrame.Shape.NoFrame)
        # Not by Qt's Tab: as the page of another tab hides, Qt hands its focus on to whatever Tab
        # would reach next, and the first list would take the keys from the pane that had them.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        header = self.header()
        header.setStretchLastSection(False)
        header.setSectionsClickable(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        self.doubleClicked.connect(lambda _index: self.entered.emit())
        self.fit_columns()

    def fit_columns(self) -> None:
        """The last two as wide as what they say at the most, in the font there is."""
        metrics = self.fontMetrics()
        self.header().resizeSection(1, metrics.horizontalAdvance("1000.0 MiB") + 16)
        self.header().resizeSection(2, metrics.horizontalAdvance("2000-00-00 00:00") + 16)

    def move_to(self, row: int) -> None:
        if 0 <= row < len(self._entries.entries):
            index = self._entries.index(row, 0)
            self.setCurrentIndex(index)
            self.scrollTo(index)

    def focusNextPrevChild(self, next: bool) -> bool:
        self.left.emit()
        return True

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.focused.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key, row = event.key(), self.currentIndex().row()
        held = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        up_down = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}
        if held == _NO_MODIFIER and key in ENTER:
            self.entered.emit()
        elif held == _NO_MODIFIER and key in (Qt.Key.Key_Backspace, Qt.Key.Key_Left):
            self.went_up.emit()
        elif held == _NO_MODIFIER and key == Qt.Key.Key_Right:
            self.went_in.emit()
        elif held == _NO_MODIFIER and key in (Qt.Key.Key_Insert, Qt.Key.Key_Space):
            self._toggle(row, 1)
        elif held == _SHIFT and key in up_down:
            self._toggle(row, up_down[Qt.Key(key)])
        elif held == _CTRL and key == Qt.Key.Key_A:
            self._entries.mark(range(len(self._entries.entries)))
            self.marks_changed.emit()
        elif held == _NO_MODIFIER and key == Qt.Key.Key_Escape:
            self._entries.unmark()
            self.marks_changed.emit()
        elif held == _ALT and key == Qt.Key.Key_Period:
            self.hidden_toggled.emit()
        elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12 or held & (_CTRL | _ALT):
            event.ignore()  # the tab's, if anybody's
        else:
            super().keyPressEvent(event)  # moves the cursor, or jumps to the name typed

    def mousePressEvent(self, event: QMouseEvent) -> None:
        row = self.indexAt(event.position().toPoint()).row()
        held = event.modifiers() & (_CTRL | _SHIFT)
        if event.button() != Qt.MouseButton.LeftButton or row < 0 or not held:
            super().mousePressEvent(event)
            return
        before = max(0, self.currentIndex().row())
        if held == _SHIFT:
            self._entries.mark(range(min(before, row), max(before, row) + 1))
        else:
            self._entries.toggle(row)
        self.move_to(row)
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.marks_changed.emit()

    def _toggle(self, row: int, step: int) -> None:
        self._entries.toggle(row)
        self.move_to(row + step)
        self.marks_changed.emit()


class _Path(QLabel):
    """A path, cut short at its start if it is too long, as its end says more."""

    def __init__(self) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setMinimumWidth(1)
        self.path = ""

    def say(self, path: str) -> None:
        self.path = path
        self.setToolTip(tooltip(path))
        self._fit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        cut = self.fontMetrics().elidedText(self.path, Qt.TextElideMode.ElideLeft, self.width())
        self.setText(cut)


class Pane(QWidget):
    """What the folder holds that `show_folder` gave it, under a title bar that says whose it is and
    where. `remote` says whether it is the VM's. It lists nothing itself: `wanted` says which folder
    the user goes to, and the name to put the cursor on there; `opened`, the file that Enter was
    pressed on. With `turns`, a button in the title bar asks for the other side, by `turned`.

    Files dropped on it while it is the VM's come with `dropped`, as paths of the client machine."""

    wanted = Signal(object, object)
    opened = Signal()
    turned = Signal()
    left = Signal()
    focused = Signal()
    dropped = Signal(list)

    def __init__(self, *, remote: bool, turns: bool) -> None:
        super().__init__()
        self.remote = remote
        self.folder = b""
        """Empty until the first one came."""
        self._held: list[Entry] = []
        self._hidden = True
        """Whether hidden files show."""
        self._note = ""
        self._home = b""
        self._colour: str | None = None
        self._active = False
        self._entries = _Entries()
        self.list = _List(self._entries)
        self._bar = QFrame()
        self._bar.setObjectName("pane_bar")
        self._who = heading("")
        self._path = _Path()
        line = QHBoxLayout(self._bar)
        line.setContentsMargins(10, 4, 4, 4)
        line.setSpacing(8)
        line.addWidget(self._who)
        line.addWidget(self._path, 1)
        turn = tool_button("This computer or the VM", text=TURN)
        turn.clicked.connect(self.turned)
        turn.setVisible(turns)
        line.addWidget(turn)
        # Its room in the other pane's bar too, so that the two lists start at the same height.
        room = turn.sizePolicy()
        room.setRetainSizeWhenHidden(True)
        turn.setSizePolicy(room)
        self._said = label(" ")
        self._said.setContentsMargins(10, 3, 10, 3)
        dim(self._said)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        whole.addWidget(self._bar)
        whole.addWidget(self.list, 1)
        whole.addWidget(self._said)
        self.setFocusProxy(self.list)
        self.setAcceptDrops(True)
        self.list.entered.connect(self._enter)
        self.list.went_in.connect(self._go_in)
        self.list.went_up.connect(self._go_up)
        self.list.left.connect(self.left)
        self.list.focused.connect(self.focused)
        self.list.hidden_toggled.connect(self._toggle_hidden)
        self.list.marks_changed.connect(self._count)

    @property
    def who(self) -> str:
        return self._who.text()

    @property
    def where(self) -> str:
        """The folder as the user reads it, `~/work/shop`."""
        return said_path(self.folder, self._home)

    @property
    def current(self) -> Entry | None:
        """The entry with the cursor; None on `..`, and in an empty folder."""
        row = self.list.currentIndex().row()
        entries = self._entries.entries
        return entries[row] if 0 <= row < len(entries) and entries[row] is not UP else None

    @property
    def chosen(self) -> list[Entry]:
        """The marked entries, or else the one with the cursor, if any."""
        marked = [each for each in self._entries.entries if each.name in self._entries.marked]
        if marked:
            return marked
        return [self.current] if self.current is not None else []

    def path(self, entry: Entry) -> bytes:
        return inside(self.folder, entry.name)

    def belongs_to(self, who: str, home: bytes, colour: str | None) -> None:
        """Whose files it shows, the home folder there, which shows as `~`, and the colour of the
        title bar: the VM's, or None where the user wants none for it. The client machine's is
        grey."""
        self._who.setText(who)
        self._home = home
        self._colour = colour
        self._path.say(self.where if self.folder else "")
        self._style()

    def activate(self, active: bool) -> None:
        """Whether it is the pane that the keys act on."""
        self._active = active
        self._style()

    def say(self, text: str) -> None:
        """Under the list, until the next folder comes, or a mark."""
        self._said.setText(text)

    def show_folder(
        self, folder: bytes, held: list[Entry], cursor: bytes | None = None, note: str = ""
    ) -> None:
        """What the folder holds now, with the cursor on this name, or where it was if the folder
        was shown already. Its marks stay, then. `note` is said under the list beside the count."""
        same = folder == self.folder
        row = self.list.currentIndex().row() if same else 0
        if cursor is None and same and self.current is not None:
            cursor = self.current.name
        marked = self._entries.marked if same else set()
        self.folder = folder
        self._held = held
        self._note = note
        self._path.say(self.where)
        self._fill(cursor, row, marked)

    def clear(self) -> None:
        """Nothing to show, as before the VM answered."""
        self.folder = b""
        self._held = []
        self._path.say("")
        self._entries.fill([], set())
        self.say("")

    def unmark(self) -> None:
        self._entries.unmark()
        self._count()

    def fit(self) -> None:
        """The font changed."""
        self.list.fit_columns()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        self._take_drag(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        self._take_drag(event)

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [each.toLocalFile() for each in event.mimeData().urls() if each.isLocalFile()]
        if self.remote and paths:
            # Copied, whatever the other app offers: it would delete what is said to have moved.
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.dropped.emit([os.fsencode(path) for path in paths])

    def _take_drag(self, event: QDragEnterEvent | QDragMoveEvent) -> None:
        if self.remote and any(each.isLocalFile() for each in event.mimeData().urls()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def _fill(self, cursor: bytes | None, row: int, marked: set[bytes]) -> None:
        shown = [each for each in self._held if self._hidden or not each.name.startswith(b".")]
        shown.sort(key=lambda each: (not each.opens, readable(each.name).casefold(), each.name))
        if self.folder != b"/":
            shown.insert(0, UP)
        self._entries.fill(shown, marked)
        place = next((i for i, each in enumerate(shown) if each.name == cursor), None)
        self.list.move_to(min(row, len(shown) - 1) if place is None else place)
        self._count()

    def _toggle_hidden(self) -> None:
        self._hidden = not self._hidden
        current = self.current
        row = self.list.currentIndex().row()
        self._fill(None if current is None else current.name, row, self._entries.marked)

    def _enter(self) -> None:
        current = self.current
        if current is None:
            self._go_up()
        elif current.opens:
            self.wanted.emit(self.path(current), None)
        else:
            self.opened.emit()

    def _go_in(self) -> None:
        """Into the folder with the cursor. Not by `..`, where the cursor is in a folder just
        entered: one Right too many would leave it again."""
        current = self.current
        if current is not None and current.opens:
            self.wanted.emit(self.path(current), None)

    def _go_up(self) -> None:
        """To the folder that holds this one, with the cursor on the one it comes from."""
        if self.folder not in (b"", b"/"):
            holder, name = split(self.folder)
            self.wanted.emit(holder, name)

    def _count(self) -> None:
        marked = [each for each in self._entries.entries if each.name in self._entries.marked]
        here = sum(each is not UP for each in self._entries.entries)
        if marked:
            size = said_bytes(sum(each.size for each in marked if each.kind is Kind.FILE))
            self.say(f"{len(marked)} of {here} marked, {size}")
            return
        hidden = len(self._held) - here
        said = many(here, "entry", "entries") + (f", {hidden} hidden" if hidden else "")
        self.say(f"{said}. {self._note}" if self._note else said)

    def _style(self) -> None:
        """The bar in the colour, deeper where the keys are, and with a line under it; only an
        outline where the VM has no colour, as a grey one is the client machine's. The cursor is
        grey in the other pane."""
        text = text_colour()
        if self._colour is not None:
            fill, line = rgba(self._colour, 0.45 if self._active else 0.20), rgba(self._colour, 1)
        elif self.remote:
            fill, line = "transparent", rgba(text, 0.8)
        else:
            fill, line = rgba(text, 0.22 if self._active else 0.10), rgba(text, 0.6)
        edge = line if self.remote and self._colour is None else "transparent"
        under = line if self._active else edge
        self._bar.setStyleSheet(
            f"#pane_bar {{ background: {fill}; border: 1px solid {edge};"
            f" border-bottom: 3px solid {under}; }}"
        )
        palette = QPalette()
        if not self._active:
            grey = palette.color(QPalette.ColorRole.WindowText)
            grey.setAlphaF(0.12)
            palette.setColor(QPalette.ColorRole.Highlight, grey)
            palette.setColor(
                QPalette.ColorRole.HighlightedText, palette.color(QPalette.ColorRole.Text)
            )
        self.list.setPalette(palette)


def many(count: int, one: str, more: str) -> str:
    return f"{count} {one if count == 1 else more}"


def said_path(path: bytes, home: bytes) -> str:
    if home and path == home:
        return "~"
    if home and path.startswith(home.rstrip(b"/") + b"/"):
        return "~/" + readable(path[len(home.rstrip(b"/")) + 1 :])
    return readable(path)


def said_name(entry: Entry) -> str:
    return readable(entry.name) + ("/" if entry.kind is Kind.FOLDER and entry is not UP else "")


def name_colour(entry: Entry) -> QColor | None:
    """What a name is drawn in, off the line with the cursor: the text's own colour with some of
    the hue of what it is, so that it reads as well in a dark style as in a light one; None for the
    text's own."""
    if entry.kind is Kind.LINK:
        hue = _BROKEN if entry.broken else _LINK
    elif entry.kind is Kind.FOLDER:
        hue = _FOLDER
    elif entry.kind is Kind.FILE and entry.permissions & 0o111:
        hue = _RUNS
    else:
        return None
    return mix(text_colour(), hue, _TINT)


def said_size(entry: Entry) -> str:
    if entry.kind is Kind.FILE:
        return said_bytes(entry.size)
    return {Kind.FOLDER: "", Kind.LINK: "link", Kind.OTHER: "no file"}[entry.kind]


def said_bytes(size: int) -> str:
    """`312 B`, `4.1 KiB`, `212 MiB`."""
    if size < 1024:
        return f"{size} B"
    amount = float(size)
    for unit in ("KiB", "MiB", "GiB", "TiB"):
        amount /= 1024
        if amount < 1000 or unit == "TiB":
            break
    return f"{amount:.1f} {unit}" if amount < 10 else f"{amount:.0f} {unit}"


def said_time(entry: Entry) -> str:
    if entry is UP:
        return ""
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(entry.modified))
    except (OverflowError, ValueError, OSError):
        return ""
