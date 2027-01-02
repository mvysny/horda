"""The window's tabs, as a tree at its left side, which a key collapses to a strip."""

import time
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from functools import cache, partial
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QEnterEvent,
    QFont,
    QFontMetrics,
    QHideEvent,
    QIcon,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLayout,
    QMenu,
    QScrollArea,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from horda import tab_keys
from horda.state import Saved
from horda.tab_groups import monogram
from horda.terminal import Status
from horda.ui.rows import DIM, heading, tool_button, tooltip
from horda.ui.tab_view import Page, TabView
from horda.ui.tint import rgba, symbolic, text_colour, window_colour
from horda.ui.wheel import Wheel

TREE_WIDTH = Saved.tabs_width
"""How wide the tree is until its edge is dragged. See D_tab_tree."""

STRIP_WIDTH = 48
"""How wide it is collapsed, as the strip."""

MARGIN = 6
"""Beside the tree's rows; at the right, that is where its edge is dragged."""

DRAG_GAP = 12
"""Under the strip's button, besides BAND_SPACING, to drag the window by: there is hardly another
place once the strip is full of tabs."""

ROW_HEIGHT = 28
"""Of a tab or a label in the tree with one line; more if the font needs it."""

MOST_UNDER = 2
"""The lines under a tab's title that what its program is at may take."""

CELL_HEIGHT, MONOGRAM_HEIGHT = 34, 22
"""Of a tab in the strip, and of a group's two letters."""

UNDER_SCALE = 0.8
"""The size of the font under the first line, to the first's."""

ICON = 16
STRIP_ICON = 20
"""An icon in the strip, where it is all that a tab has."""

BAND_SPACING, TAB_SPACING = 6, 2
"""Between two groups, and between the tabs of one."""

BAND_TINT = 0.22
"""How deep a group's band is in its VM's colour."""

GREY_BAND = 0.10
"""How deep it is in the text's colour, for a VM without a colour: as the pill on its folders in
Projects is, see `tint.Pill`."""

SHOWN_TINT = 0.15
"""How deep a layer of its colour lies over the band of the group whose tab is shown. See
D_tab_tree."""

PAPER, PAPER_HOVER = 0.45, 0.75
"""How deep in the window's colour a tab that isn't shown is on its light band, so that it looks
like a tab, and how deep under the pointer. See D_tab_tree."""

SHADE, SHADE_HOVER, PRESSED = 0.07, 0.14, 0.12
"""The same in the text's colour, on a dark band, and for Projects, which has no band, in any
window; and Projects while it is shown."""

UNFOCUSED_VEIL = 0.5
"""How much of the window's colour lies over the whole tree while another window has the focus, as
libadwaita fades a header bar there. See D_tab_tree."""

LINE = 3
"""How thick the line at the left edge of the tab that is shown is."""

RADIUS, BAND_MARGIN = 10, 3
"""Of a band's corners, and between its edge and its tabs, whose corners are smaller by as much."""

KEYED = 10
"""How many tabs, from the first, show the digit that Alt takes to them, Projects' 0 among them: see
horda.tab_keys."""

MOST_DRAWN = 300
"""The characters of a text that are looked at to draw it: a VM's may be thousands long."""

MARK_HEIGHT = 26
"""Of the mark at an end of the tabs, see `Mark`."""


def under_font(font: QFont) -> QFont:
    """The first line's font, smaller, and never bold."""
    smaller = QFont(font)
    smaller.setWeight(QFont.Weight.Normal)
    if font.pointSizeF() > 0:
        smaller.setPointSizeF(font.pointSizeF() * UNDER_SCALE)
    else:
        smaller.setPixelSize(max(1, round(font.pixelSize() * UNDER_SCALE)))
    return smaller


BELL = "🔔"
"""The bell, should the icon theme have none."""


@cache
def bell_icon() -> QIcon:
    """Adwaita's bell, among its legacy icons, which versions 50 and 51 have, in the colour of the
    window's text."""
    return symbolic(QIcon.fromTheme("preferences-system-notifications-symbolic").pixmap(32, 32))


WAITING = Path(__file__).parent / "waiting-symbolic.svg"

STATUS_ICONS = {
    "done": ("object-select-symbolic", "✓"),
    "error": ("dialog-error-symbolic", "!"),
}
"""For what the program in a tab says it is, see TabView.report: Adwaita's icon, in the colour of
the window's text as the bell is, and the text should the icon theme have none. While it is
`working`, a Wheel turns instead, and while it is `blocked`, it is WAITING, Horda's own."""

_WAITING = {
    "permission": "Waiting for your permission",
    "question": "Waiting for your answer",
    "auth": "Waiting for you to log in",
}
_SAID = {"working": "Working", "blocked": "Waiting for you", "done": "Done", "error": "Failed"}


@cache
def status_icon(state: str) -> QIcon:
    """The icon for `blocked`, or for one of STATUS_ICONS' states; empty should the icon theme have
    none for that."""
    icon = QIcon(str(WAITING)) if state == "blocked" else QIcon.fromTheme(STATUS_ICONS[state][0])
    return symbolic(icon.pixmap(32, 32))


def said_status(status: Status) -> str:
    """What a tab's tooltip says of the status, after the program's own message, if any: the
    VM's words, which it never reads."""
    said = _WAITING.get(status.kind, _SAID[status.state])
    return f"{said}: {status.message}" if status.message else said


@cache
def window_icon(does: str, own: QStyle.StandardPixmap) -> QIcon:
    """Adwaita's icon for what a window's button does, as `minimize`, in the colour of the window's
    text, as the bell is: Qt draws the file's own dark grey, which a dark style hides. The style's
    `own`, whose colours are as fixed, should the icon theme have none."""
    fallback = QApplication.style().standardIcon(own)
    return symbolic(QIcon.fromTheme(f"window-{does}-symbolic", fallback).pixmap(32, 32))


def close_icon() -> QIcon:
    """The cross, a tab's and the window's, see `window_icon`."""
    return window_icon("close", QStyle.StandardPixmap.SP_TitleBarCloseButton)


@cache
def computer_icon() -> QIcon:
    """Adwaita's computer, before a VM's name on its own group, in the colour of the window's
    text; empty should the icon theme have none."""
    return symbolic(QIcon.fromTheme("computer-symbolic").pixmap(32, 32))


@dataclass(frozen=True)
class Label:
    """What a group's label says, as plain text: the VM's.

    `name` on the first line; `under`, on a second line, smaller and paler, if it has one: the name
    of a folder inside the project `name` names. With `vm`, it is a VM's own group, and a
    computer's icon comes before its name. In the strip, two letters of the folder's own name."""

    name: str
    under: str = ""
    vm: bool = False


class TabTree(QWidget):
    """The tabs of the pinned pages, then each group of the view on a band of its own, its label
    first, one under the other; above them the header, with Horda's name and the window's buttons.
    Collapsed, it is the strip: the tabs' icons alone, and of the header the button that expands it
    again, see `fold`. See D_tab_tree.

    `describe` says what a group's label says, and `go` is what a click on it does. A click shows
    a tab's page, its close button or the middle button closes it. A right click shows the page
    too, and then calls `menu`, for the page's menu. `toggle` is what the header's button does,
    which is to call `fold`. The rest of the tree moves the window, and a double click there
    maximizes it, as a title bar does. While the window doesn't have the focus the tree is paler,
    see `mark_focused`.

    A drag of its right edge sets its width, and a double click there gives it TREE_WIDTH again:
    `widened` says the new one once the button is let go. The layout that it is in says how much of
    the window it may take, see `BesideTree`.

    More tabs than fit scroll with the wheel, under the header. The tab whose page is shown is
    scrolled into sight as it is shown, and stays there until the user scrolls it out; at an end
    beyond which a tab wants the user is a Mark.
    """

    widened = Signal(int)

    def __init__(
        self,
        view: TabView,
        menu: Callable[[], None],
        describe: Callable[[Hashable], Label],
        go: Callable[[Hashable], None],
        toggle: Callable[[], None],
    ) -> None:
        super().__init__()
        # Or it would show the window's, still the edge's as the pointer comes from there.
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._view = view
        self._menu = menu
        self._describe = describe
        self._go = go
        self.collapsed = False
        self._wide = self._most = TREE_WIDTH
        """How wide the user wants it, and how wide it may be, as `fit` was last told."""
        self._tabs: dict[Page, Tab] = {}
        """A tab keeps its widget, as long as its page is there."""
        self._bands: dict[Hashable, Band] = {}
        """And a group its band."""
        self._in_sight = True
        """Whether the tab that is shown is, as the user last scrolled."""
        self._slid = 0.0
        """When showing a tab last scrolled the others, or `fold` moved all, by the monotonic clock:
        a second click at the same place soon after would be on something else."""
        self._name = heading("Horda")
        self._toggle = tool_button("")
        icon = symbolic(QIcon.fromTheme("sidebar-show-symbolic").pixmap(32, 32))
        self._toggle.setIcon(icon)
        self._toggle.clicked.connect(toggle)
        self._controls = self._window_buttons()
        self._header = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._header.setSpacing(0)
        self._header.addWidget(self._name)
        self._header.addStretch(1)
        self._header.addWidget(self._toggle, 0, Qt.AlignmentFlag.AlignCenter)
        for button in self._controls:
            button.setFixedSize(30, 30)
            self._header.addWidget(button, 0, Qt.AlignmentFlag.AlignCenter)
        self._content = QWidget()
        self._items = QVBoxLayout(self._content)
        self._items.setContentsMargins(0, 0, 0, 0)
        self._items.setSpacing(BAND_SPACING)
        self._items.addStretch(1)
        self._area = QScrollArea()
        self._area.setFrameShape(QFrame.Shape.NoFrame)
        self._area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._area.setWidgetResizable(True)
        self._area.setWidget(self._content)
        # The window's shows through: theirs would stay as it is when the desktop turns dark.
        self._area.viewport().setAutoFillBackground(False)
        self._content.setAutoFillBackground(False)
        self._whole = QVBoxLayout(self)
        self._whole.setSpacing(BAND_SPACING)
        self._whole.addLayout(self._header)
        self._whole.addWidget(self._area, 1)
        self._marks = {side: Mark(self._area, self._reveal) for side in (-1, 1)}
        """By the end they are at, as `_side` has it."""
        self._edge = _Edge(self, self._drag, lambda: self.widened.emit(self._wide))
        self._veil = _Veil(self)
        bar = self._area.verticalScrollBar()
        bar.valueChanged.connect(self._scrolled)
        bar.rangeChanged.connect(self._resized)
        view.changed.connect(self._list)
        view.retabbed.connect(self._retab)
        view.currentChanged.connect(lambda _: self._show())
        view.shown.connect(self._reveal_shown)
        self.fold(False)
        self._list()

    def fold(self, collapsed: bool) -> None:
        """Collapses the tree to the strip, or expands it: no buttons of the window's, each group's
        label as two letters, and each tab as its icon."""
        self.collapsed = collapsed
        self._slid = time.monotonic()
        directions = QBoxLayout.Direction
        # Expanded, no narrower than its header, as its layout says.
        self.setMinimumWidth(STRIP_WIDTH if collapsed else 0)
        self._header.setDirection(directions.TopToBottom if collapsed else directions.LeftToRight)
        self._header.setContentsMargins(0, 0, 0, DRAG_GAP if collapsed else 0)
        self._toggle.setFixedSize(*((34, 24) if collapsed else (30, 30)))
        self._toggle.setText("»" if collapsed else "«")
        self._toggle.setToolTip(tooltip(f"{self.toggles} ({tab_keys.COLLAPSE})"))
        self._whole.setContentsMargins(*((0, 4, 0, 4) if collapsed else (MARGIN, 4, MARGIN, 6)))
        # Between margins and rows, as Qt lays all out here, and a row's height goes by its width.
        self._edge.setVisible(not collapsed)
        for widget in (self._name, *self._controls):
            widget.setVisible(not collapsed)
        for band in self._bands.values():
            band.fold(collapsed)
        for tab in self._tabs.values():
            tab.fold(collapsed)
        self._reveal_shown()

    def widen(self, width: int) -> None:
        """As wide as this, or as near to it as there is room; not the strip."""
        self._wide = width
        self.updateGeometry()

    def fit(self, most: int) -> int:
        """How wide it is where it may take so much, for the layout."""
        self._most = most
        return STRIP_WIDTH if self.collapsed else self._within(self._wide)

    def _within(self, width: int) -> int:
        return max(self.minimumSizeHint().width(), min(width, self._most))

    def _drag(self, width: int | None) -> None:
        """Its edge is dragged to there, None for a double click. Past the most, `_wide` stays."""
        if width is None:
            self.widen(TREE_WIDTH)
        elif self._within(width) != self._within(self._wide):
            self.widen(self._within(width))

    @property
    def toggles(self) -> str:
        """What the button does, and the key: `fold` the other way."""
        return "Expand Tabs" if self.collapsed else "Collapse Tabs"

    def pop_up(self, menu: QMenu, page: Page) -> None:
        """Shows the menu beside the page's tab, its top at the tab's, until it closes; once. The
        compositor moves it up, as far as it must, where it would reach below the screen."""
        self._reveal(page)
        tab = self._tabs[page]
        menu.popup(tab.mapToGlobal(QPoint(tab.width(), 0)))

    def mark_focused(self, focused: bool) -> None:
        """Whether the window has the focus; without it, all of the tree fades into the window's
        colour."""
        self._veil.setVisible(not focused)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._veil.setGeometry(self.rect())
        self._edge.setGeometry(self.width() - MARGIN, 0, MARGIN, self.height())
        if event.size().width() != event.oldSize().width():  # so the rows' heights may be others
            self._settle()
            self._resized()
            self._point()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        window = self.window().windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and window is not None:
            window.startSystemMove()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """On a tab or a label too, which leave it to this: as another press there, but for the one
        after a click that scrolled the tabs, or expanded them, which would be on whatever came
        under the pointer: Horda's name, where the strip has its button."""
        at = self._row_at(event.position().toPoint())
        left = event.button() == Qt.MouseButton.LeftButton
        if left and time.monotonic() - self._slid < QApplication.doubleClickInterval() / 1000:
            return
        if at is not None:
            at.mousePressEvent(event)
        elif left:
            self._maximize()

    def leaveEvent(self, event: QEvent) -> None:
        self._point()

    def _list(self) -> None:
        """A tab for each pinned page, then a band for each group, in the view's order, each with
        its label as `describe` has it now; the first KEYED tabs with their digit, by their place
        in that order."""
        pages = self._view.pages()
        groups = self._view.groups()
        for page in self._tabs.keys() - set(pages):
            gone = self._tabs.pop(page)
            gone.hide()
            gone.deleteLater()
        for page in pages:
            if page not in self._tabs:
                self._tabs[page] = Tab(self._view, page, self._menu)
                self._tabs[page].fold(self.collapsed)
        for group in self._bands.keys() - {group for group, _ in groups}:
            band = self._bands.pop(group)
            self._items.removeWidget(band)
            band.hide()
            band.deleteLater()
        items: list[QWidget] = [self._tabs[page] for page in pages if page.pinned]
        for group, members in groups:
            if group not in self._bands:
                self._bands[group] = Band(partial(self._go, group))
                self._bands[group].fold(self.collapsed)
            band = self._bands[group]
            band.fill(self._describe(group), [self._tabs[page] for page in members])
            items.append(band)
        for place, item in enumerate(items):
            if self._items.indexOf(item) != place:
                self._items.insertWidget(place, item)
        for place, page in enumerate(pages):
            self._tabs[page].place = place
            self._tabs[page].refresh()
        self._show()
        self._settle()
        self._point()
        self._mark()

    def _retab(self, page: Page) -> None:
        """What one tab says now, and its group's colour; the others stay as they are."""
        tab = self._tabs.get(page)
        if tab is None:
            return
        height = tab.height()
        tab.refresh()
        if tab.height() != height:
            self._settle()
            self._point()
        if not page.pinned:
            self._bands[page.group].refresh()
        if tab.wants or any(mark.tab is tab for mark in self._marks.values()):
            self._mark()

    def _show(self) -> None:
        """Which tab is shown, and which group has it, if any."""
        shown = self._view.selected()
        for tab in self._tabs.values():
            tab.mark_shown(tab.page is shown)
        for group, band in self._bands.items():
            band.mark_active(shown is not None and not shown.pinned and shown.group == group)

    def _settle(self) -> None:
        """Lays the tabs out now, rather than once Qt's loop runs: until then, each is where it was
        before one came or grew."""
        for band in self._bands.values():
            band.settle()
        self._items.activate()
        self._whole.activate()
        QCoreApplication.sendEvent(self._area, QEvent(QEvent.Type.LayoutRequest))

    def _reveal(self, page: Page) -> None:
        """Scrolls until the page's tab is in sight, and not under a mark."""
        self._settle()
        bar = self._area.verticalScrollBar()
        before = bar.value()
        self._bring(self._tabs[page])
        if bar.value() != before:
            self._slid = time.monotonic()
        self._scrolled()

    def _reveal_shown(self) -> None:
        shown = self._view.selected()
        if shown in self._tabs:
            self._reveal(shown)

    def _scrolled(self) -> None:
        shown = self._view.selected()
        self._in_sight = shown not in self._tabs or self._side(self._tabs[shown]) == 0
        self._point()
        self._mark()

    def _point(self) -> None:
        """The tabs moved under a pointer that didn't: Qt tells the one under it now only once it
        does, and a click at the same place is to close the next tab, not to show it. And as the
        pointer leaves, a tab that knew of it from here alone gets no word of that from Qt."""
        at = self._row_at(self.mapFromGlobal(QCursor.pos())) if self.underMouse() else None
        for tab in self._tabs.values():
            tab.hover(tab is at)

    def _row_at(self, at: QPoint) -> "Tab | GroupLabel | None":
        """The tab or label that is seen there, also at its button."""
        found: QWidget | None = self.childAt(at)
        if found is not None and isinstance(found.parentWidget(), Tab):
            found = found.parentWidget()
        return found if isinstance(found, (Tab, GroupLabel)) else None

    def _resized(self) -> None:
        """There are more tabs, or there is less room for them: the one that is shown stays in
        sight, if it was."""
        shown = self._view.selected()
        if self._in_sight and shown in self._tabs:
            self._bring(self._tabs[shown])
        self._mark()

    def _bring(self, tab: "Tab") -> None:
        """Scrolls until the tab is in sight, and not under a mark, no further than that takes."""
        top = tab.mapTo(self._content, QPoint()).y()
        for side, y in ((1, top + tab.height()), (-1, top)):
            margin = MARK_HEIGHT + BAND_SPACING if self._beyond(side) else 0
            self._area.ensureVisible(0, y, 0, margin)

    def _side(self, tab: "Tab") -> int:
        """Beyond which end the tab is out of sight: -1 above, 1 below; 0 in sight."""
        middle = tab.mapTo(self._content, QPoint(0, tab.height() // 2)).y()
        middle -= self._area.verticalScrollBar().value()
        return -1 if middle < 0 else int(middle >= self._area.viewport().height())

    def _beyond(self, side: int) -> "list[Tab]":
        """The tabs beyond that end, see `_side`, that want the user, in their order."""
        found = [tab for tab in self._tabs.values() if tab.wants and self._side(tab) == side]
        return sorted(found, key=lambda tab: tab.place)

    def _mark(self) -> None:
        """At each end, the nearest tab beyond it that wants the user."""
        for side, mark in self._marks.items():
            beyond = self._beyond(side)
            mark.point_at(beyond[-1 if side < 0 else 0] if beyond else None)
            top = 0 if side < 0 else self._area.height() - mark.height()
            mark.move((self._area.width() - mark.width()) // 2, top)

    def _window_buttons(self) -> list[QToolButton]:
        minimize = window_icon("minimize", QStyle.StandardPixmap.SP_TitleBarMinButton)
        maximize = window_icon("maximize", QStyle.StandardPixmap.SP_TitleBarMaxButton)
        buttons = []
        for tip, icon, act in (
            ("Minimize", minimize, self._minimize),
            ("Maximize", maximize, self._maximize),
            ("Close", close_icon(), lambda: self.window().close()),
        ):
            button = tool_button(tip, icon=icon)
            button.clicked.connect(act)
            buttons.append(button)
        return buttons

    def _minimize(self) -> None:
        self.window().showMinimized()

    def _maximize(self) -> None:
        window = self.window()
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()


class BesideTree(QHBoxLayout):
    """The tree, as wide as it wants to be, but no wider than half of the window or than what is
    beside it leaves, and `page` beside it. Not by a fixed width, which would keep the window from
    getting narrower."""

    def __init__(self, window: QWidget, tree: TabTree, page: QLayout) -> None:
        super().__init__(window)
        self._tree, self._page = tree, page
        self.setSpacing(0)
        self.addWidget(tree)
        self.addLayout(page, 1)

    def setGeometry(self, rect: QRect) -> None:
        QLayout.setGeometry(self, rect)  # not QHBoxLayout's, which lays both out its own way
        room = rect.marginsRemoved(self.contentsMargins())
        most = min(rect.width() // 2, room.width() - self._page.minimumSize().width())
        width = self._tree.fit(most)
        self._tree.setGeometry(room.x(), room.y(), width, room.height())
        self._page.setGeometry(room.adjusted(width, 0, 0, 0))


class _Edge(QWidget):
    """The tree's right edge, in the margin there. With each move, `drag` gets how wide the tree is
    to be, and None for a double click; `let_go` is called once the button is up, or the edge gone,
    if there was any."""

    def __init__(
        self, tree: QWidget, drag: Callable[[int | None], None], let_go: Callable[[], None]
    ) -> None:
        super().__init__(tree)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self._drag, self._let_go = drag, let_go
        self._right: int | None = None
        """How far right of the pointer the tree ends, while the button is held."""
        self._dragged = False

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._right = self.width() - event.position().toPoint().x()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._right is not None:
            self._dragged = True
            self._drag(self.mapToParent(event.position().toPoint()).x() + self._right)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragged = True
            self._drag(None)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._end()

    def hideEvent(self, event: QHideEvent) -> None:
        self._end()

    def _end(self) -> None:
        dragged, self._right, self._dragged = self._dragged, None, False
        if dragged:
            self._let_go()


class _Veil(QWidget):
    """The window's colour, UNFOCUSED_VEIL deep, over all that its parent shows; the pointer goes
    through it. Hidden at first."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setOpacity(UNFOCUSED_VEIL)
        painter.fillRect(self.rect(), window_colour())
        painter.end()


class Mark(QToolButton):
    """At the top or the bottom of the tabs, over them: that a tab out of sight there rang the bell
    or waits for the user, with that tab's icon for it and its tooltip. A click calls `reveal` with
    the tab's page. Hidden while there is none."""

    def __init__(self, area: QWidget, reveal: Callable[[Page], None]) -> None:
        super().__init__(area)
        self.tab: Tab | None = None
        self._wants: tuple[QIcon, str] | None = None
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(36, MARK_HEIGHT)
        self.setStyleSheet(
            f"QToolButton {{ background: {rgba(window_colour(), 1)}; border-radius: {RADIUS}px;"
            f" border: 1px solid {rgba(text_colour(), 0.4)}; }}"
        )
        self.clicked.connect(lambda: None if self.tab is None else reveal(self.tab.page))
        self.hide()

    def point_at(self, tab: "Tab | None") -> None:
        self.tab = tab
        if tab is not None:
            if tab.wants != self._wants:  # else a new title of the tab would draw this anew
                self._wants = tab.wants
                icon, text = tab.wants or (QIcon(), "")
                self.setIcon(icon)
                self.setText(text)
            self.setToolTip(tab.toolTip())
        self.setVisible(tab is not None)


class Tab(QWidget):
    """One row: a page's icon, its title, or its subtitle while it has one, a wheel or an icon for
    what the program in it says it is, if anything, a bell if the page rang one since it was seen, a
    button to close it, and at the right end the digit that Alt takes to it, if any, by its `place`
    among the tabs. A pinned page can't be closed.

    Under all that, smaller and paler, is the message that comes with what the program says it is,
    such as the step that an agent is at, on MOST_UNDER lines at the most. While the program works
    or waits for the user, the row only grows, to the most lines that its messages took so far, so
    that the tabs under it don't move with every step; once it does neither, or at another width of
    the tree, the row is as tall as it needs to be then. In the row nothing moves: its first line
    stays at the top, and the button, which shows on the tab that is shown and on the one under the
    pointer, keeps its place in it.

    In the strip, its icon alone, or two letters of its title should it have none, with the digit
    and what the program says it is small at its corners.

    It paints itself, without style sheets, and what is too long for its width is cut as it is
    painted: a new title, of which a program may set many a second, redoes this row alone, and
    nothing if what is seen of it is the same. On its
    group's band, it is in the window's own colour while it is shown, with a line of its VM's at its
    left edge, and else fainter, see PAPER. A pinned tab is in the text's colour, faint.
    """

    def __init__(self, view: TabView, page: Page, menu: Callable[[], None]) -> None:
        super().__init__()
        self.page = page
        self.place = 0
        """Where it is among the tabs, the first 0; the tree keeps it so."""
        self._view = view
        self._menu = menu
        self._shown = False
        self._hovered = False
        self._collapsed = False
        self._room = self._measured = 0
        """The most lines under its title since its program is busy and it is so wide, and how wide
        that is."""
        self._under: list[str] = []
        """Those that it has now."""
        self._looks: object = None
        """What `refresh` last had it draw."""
        self._wheel = Wheel()
        self._wheel.setParent(self)
        self._wheel.hide()
        self._cross = tool_button("Close Tab", icon=close_icon())
        self._cross.setParent(self)
        self._cross.setFixedSize(20, 20)
        self._cross.clicked.connect(lambda: view.close_page(page))
        self._cross.hide()
        self.refresh()

    @property
    def text(self) -> str:
        """What it says, shortened with `…` if need be."""
        return _cut(self._said, self.font(), self._titles_at().width())

    @property
    def under(self) -> str:
        """What it says under its title, a line each, shortened so too; empty if nothing."""
        return "\n".join(self._under)

    @property
    def key(self) -> str:
        """The digit that Alt takes to it; empty past the KEYED first tabs."""
        return str(self.place) if self.place < KEYED else ""

    @property
    def rings(self) -> bool:
        """Whether it shows the bell."""
        return self.page.rang

    @property
    def status(self) -> str:
        """The state that it shows, as `working`; empty if none."""
        return "" if self.page.status is None else self.page.status.state

    @property
    def turns(self) -> bool:
        """Whether its wheel turns."""
        return self._wheel.turns

    @property
    def wants(self) -> tuple[QIcon, str] | None:
        """The icon that says it wants the user, and the text in its place should the icon theme
        have none; None if it doesn't."""
        if self.status == "blocked":
            return status_icon("blocked"), ""
        return (bell_icon(), BELL) if self.page.rang else None

    @property
    def _said(self) -> str:
        return self.page.subtitle or self.page.title

    def refresh(self) -> None:
        """Shows what the page's tab says now."""
        page = self.page
        self._grow()
        self._wheel.setVisible(self.status == "working")
        lines = [*(page.tooltip or page.title).split("\n"), page.subtitle]
        if self._collapsed and self._said not in lines:
            lines.append(self._said)
        if page.status is not None:
            lines.append(said_status(page.status))
        self.setToolTip(tooltip("\n".join(line for line in lines if line)))
        # The strip has neither its title nor its message.
        texts = None if self._collapsed else (self.text, self._under)
        looks = texts, page.icon, self.status, page.rang, self.key, page.colour
        if looks != self._looks:  # each time it is drawn, Qt puts the whole window together anew
            self._looks = looks
            self._arrange()
            self.update()

    def fold(self, collapsed: bool) -> None:
        """Its icon alone, for the strip, or all of it."""
        self._collapsed = collapsed
        self.refresh()

    def mark_shown(self, shown: bool) -> None:
        """Whether this is the tab whose page is shown."""
        if shown != self._shown:
            self._shown = shown
            self._arrange()
            self.update()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._grow()
        self._arrange()

    def _grow(self) -> None:
        """As tall as it needs to be now, and while its program works or waits for the user, never
        less than before at this width. Just expanded, it is as narrow as in the strip for a moment,
        where no message has room."""
        if self.status not in ("working", "blocked"):
            self._room = 0
        if self._collapsed:
            self.setFixedHeight(CELL_HEIGHT)
            return
        if self.width() > STRIP_WIDTH:
            doing = "" if self.page.status is None else self.page.status.message
            width = self._right - 6 - self._titles_at().left()
            self._under = _wrapped(doing, under_font(self.font()), width)
            before = self._room if self.width() == self._measured else 0
            self._room, self._measured = max(before, len(self._under)), self.width()
        self.setFixedHeight(_row_height(self.font(), self._room))

    def enterEvent(self, event: QEnterEvent) -> None:
        self.hover(True)

    def leaveEvent(self, event: QEvent) -> None:
        self.hover(False)

    def hover(self, hovered: bool) -> None:
        """Whether the pointer is over it."""
        if hovered != self._hovered:
            self._hovered = hovered
            self._arrange()
            self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        event.ignore()  # the tree's

    def mousePressEvent(self, event: QMouseEvent) -> None:
        button = event.button()
        if button == Qt.MouseButton.LeftButton:
            self._view.select(self.page)
        elif button == Qt.MouseButton.RightButton:
            self._view.select(self.page)
            self._menu()
        elif button == Qt.MouseButton.MiddleButton:
            self._view.close_page(self.page)
        else:
            super().mousePressEvent(event)

    def _arrange(self) -> None:
        """The wheel and the close button, which are widgets of their own, in their places."""
        self._wheel.setGeometry(self._status_at())
        self._cross.move(self._right - 42, self._middle(self._cross.height()))
        closes = not self.page.pinned and not self._collapsed
        self._cross.setVisible(closes and (self._shown or self._hovered))

    @property
    def _right(self) -> int:
        """Its right edge, or where a group's tab has it, as a pinned one is as wide as a band."""
        return self.width() - (BAND_MARGIN if self.page.pinned else 0)

    def _middle(self, height: int) -> int:
        """The top of what is so tall and in the middle of the first line."""
        return (_row_height(self.font(), 0) - height) // 2

    def _status_at(self) -> QRect:
        if self._collapsed:
            return QRect(self.width() // 2 + 4, self.height() - 17, 15, 15)
        left = self._right - 44 - ICON - (ICON + 2 if self.page.rang else 0)
        return QRect(left, self._middle(ICON), ICON, ICON)

    def _bell_at(self) -> QRect:
        if not self._collapsed:
            return QRect(self._right - 44 - ICON, self._middle(ICON), ICON, ICON)
        # The status, if any, has the corner at the right.
        left = self.width() // 2 + (-19 if self.status else 4)
        return QRect(left, self.height() - 17, 15, 15)

    def _icon_at(self) -> QRect:
        if self._collapsed:
            top = (self.height() - STRIP_ICON) // 2
            return QRect(self.width() // 2 - 13, top, STRIP_ICON, STRIP_ICON)
        left = BAND_MARGIN + 8 if self.page.pinned else 20
        return QRect(left, self._middle(ICON), ICON, ICON)

    def _digit_at(self) -> QRect:
        if self._collapsed:
            return QRect(self.width() // 2 + 7, 1, 12, 14)
        return QRect(self._right - 20, 0, 14, _row_height(self.font(), 0))

    def _titles_at(self) -> QRect:
        left = self._icon_at().left() + (0 if _missing(self.page.icon) else ICON + 6)
        right = self._right - 44
        if self.status:
            right = self._status_at().left()
        elif self.page.rang:
            right = self._bell_at().left()
        return QRect(left, 0, right - 4 - left, self.height())

    def paintEvent(self, event: QPaintEvent) -> None:
        page, text = self.page, text_colour()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        radius = RADIUS - BAND_MARGIN
        if self._shown:
            fill = _faint(text, PRESSED) if page.pinned else window_colour()
            painter.setBrush(fill)
            painter.drawRoundedRect(self.rect(), radius, radius)
            painter.setBrush(text if page.colour is None else QColor(page.colour))
            painter.drawRoundedRect(QRect(0, 5, LINE, self.height() - 10), 1, 1)
        else:
            if page.pinned or _dark():
                fill = _faint(text, SHADE_HOVER if self._hovered else SHADE)
            else:
                fill = _faint(window_colour(), PAPER_HOVER if self._hovered else PAPER)
            painter.setBrush(fill)
            painter.drawRoundedRect(self.rect(), radius, radius)
        icon = page.icon or QIcon()
        if self._collapsed:
            _draw(painter, self._icon_at().adjusted(-3, 0, 3, 0), icon, monogram(page.title))
        else:
            icon.paint(painter, self._icon_at())
            _draw_lines(painter, self._titles_at(), self._said, self._under)
        if self.status and self.status != "working":
            _, text_instead = STATUS_ICONS.get(self.status, ("", ""))
            _draw(painter, self._status_at(), status_icon(self.status), text_instead)
        if page.rang:
            _draw(painter, self._bell_at(), bell_icon(), BELL)
        painter.setPen(_faint(text, DIM))
        if self._collapsed:
            painter.setFont(under_font(self.font()))
        painter.drawText(self._digit_at(), Qt.AlignmentFlag.AlignCenter, self.key)
        painter.end()


class GroupLabel(QWidget):
    """A group's label, as a Label says it: a computer's icon for a VM's own group; the name in
    semibold, and under it, smaller and paler, the name of a folder inside that project. In the
    strip, two letters of the folder's own name, see `monogram`. On its band, in the text's colour.
    A click calls `go`.

    No tab: it has no page, and the tabs under it on its band are the group's."""

    def __init__(self, go: Callable[[], None]) -> None:
        super().__init__()
        self.said = Label("")
        self._go = go
        self._collapsed = False
        bold = self.font()
        bold.setWeight(QFont.Weight.DemiBold)
        self.setFont(bold)

    @property
    def text(self) -> str:
        """What it says in the strip."""
        return monogram(self.said.under or self.said.name)

    def show_label(self, said: Label, collapsed: bool) -> None:
        self.said, self._collapsed = said, collapsed
        height = _row_height(self.font(), int(bool(said.under)))
        self.setFixedHeight(MONOGRAM_HEIGHT if collapsed else height)
        self.setToolTip(tooltip(f"{said.name}\n{said.under}" if said.under else said.name))
        self.update()

    def lines_at(self) -> tuple[QRect, QRect]:
        """Where its first line is in the tree, and its second."""
        first, second = _lines_at(self._lines_in(), self.font())
        return first, second if self.said.under else QRect()

    def _lines_in(self) -> QRect:
        left = 8 + (ICON + 6 if self.said.vm and not computer_icon().isNull() else 0)
        return QRect(left, 0, self.width() - left - 8, self.height())

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        event.ignore()  # the tree's

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._go()
        else:
            super().mousePressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        if self._collapsed:
            _draw(painter, self.rect(), QIcon(), self.text)
        else:
            if self.said.vm:
                computer_icon().paint(painter, 8, (self.height() - ICON) // 2, ICON, ICON)
            whole = self._lines_in()
            under = _cut(self.said.under, under_font(self.font()), whole.width())
            _draw_lines(painter, whole, self.said.name, [under])
        painter.end()


class Band(QWidget):
    """A group's label and its tabs, on a band of the VM's colour, faint, with rounded corners; of
    the text's colour, fainter still, for a VM without one. While one of its tabs is shown, it lies
    under a layer of that colour, SHOWN_TINT deep.

    Its colour is its tabs' pages', which are all of one VM. See D_tab_tree."""

    def __init__(self, go: Callable[[], None]) -> None:
        super().__init__()
        self.label = GroupLabel(go)
        self._rows = QVBoxLayout(self)
        self._rows.setContentsMargins(BAND_MARGIN, 0, BAND_MARGIN, BAND_MARGIN)
        self._rows.setSpacing(TAB_SPACING)
        self._rows.addWidget(self.label)
        self._tabs: list[Tab] = []
        self._collapsed = False
        self.active = False
        """Whether one of its tabs is shown."""
        self.tint: str | None = None
        """The colour it is in, its VM's; None for the text's."""

    def fill(self, said: Label, tabs: list[Tab]) -> None:
        """The label as it says, and these tabs under it, in this order."""
        if said != self.label.said:
            self.label.show_label(said, self._collapsed)
        if tabs != self._tabs:
            for tab in self._tabs:
                self._rows.removeWidget(tab)
            for tab in tabs:
                self._rows.addWidget(tab)
                tab.show()
            self._tabs = tabs
        self.refresh()

    def fold(self, collapsed: bool) -> None:
        """Its label as two letters, for the strip, or all of it."""
        self._collapsed = collapsed
        self.label.show_label(self.label.said, collapsed)

    def settle(self) -> None:
        """Lays its tabs out now, see TabTree."""
        self._rows.activate()

    def mark_active(self, active: bool) -> None:
        """Whether one of its tabs is shown."""
        if active != self.active:
            self.active = active
            self.update()

    def refresh(self) -> None:
        """In the colour that its tabs' pages have now."""
        tint = self._tabs[0].page.colour if self._tabs else None
        if tint != self.tint:
            self.tint = tint
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Deeper while one of its tabs is shown."""
        depth = GREY_BAND if self.tint is None else BAND_TINT
        if self.active:
            depth = 1 - (1 - depth) * (1 - SHOWN_TINT)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_faint(text_colour() if self.tint is None else QColor(self.tint), depth))
        painter.drawRoundedRect(self.rect(), RADIUS, RADIUS)
        painter.end()


def _dark() -> bool:
    """Whether the window is dark, going by its palette, as all that is painted here does."""
    return window_colour().lightnessF() < text_colour().lightnessF()


def _faint(colour: QColor, alpha: float) -> QColor:
    faint = QColor(colour)
    faint.setAlphaF(alpha)
    return faint


def _missing(icon: QIcon | None) -> bool:
    """Whether there is no icon to draw, as the icon theme may have none."""
    return icon is None or icon.isNull()


def _row_height(font: QFont, under: int) -> int:
    """Of a row with so many lines under its first, which is where it is in a row of its own."""
    height = QFontMetrics(font).height()
    alone = max(ROW_HEIGHT, height + 6)
    if not under:
        return alone
    return (alone + height) // 2 + under * QFontMetrics(under_font(font)).height() + 4


def _cut(text: str, font: QFont, width: int) -> str:
    """The text, or as much of it as fits, with `…`."""
    end = Qt.TextElideMode.ElideRight
    return QFontMetrics(font).elidedText(text[:MOST_DRAWN], end, max(0, width))


def _wrapped(text: str, font: QFont, width: int) -> list[str]:
    """The text on MOST_UNDER lines at the most, the last one cut with `…` if there is more: a line
    ends at a word's end, or inside a word that is longer than a line. None for no text."""
    lines: list[str] = []
    rest = text[:MOST_DRAWN].strip()
    while rest and len(lines) < MOST_UNDER - 1:
        layout = QTextLayout(rest, font)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        line = layout.createLine()
        line.setLineWidth(max(1, width))
        layout.endLayout()
        # Qt counts in UTF-16.
        units, end = rest.encode("utf-16-le", "surrogatepass"), line.textLength() * 2
        lines.append(_cut(units[:end].decode("utf-16-le", "surrogatepass").strip(), font, width))
        rest = units[end:].decode("utf-16-le", "surrogatepass").strip()
    return [*lines, _cut(rest, font, width)] if rest else lines


def _lines_at(whole: QRect, font: QFont) -> tuple[QRect, QRect]:
    """Where in a row the first line of a text goes, `whole` being the row's part for it, and where
    the one under it, as high as every further one."""
    height = QFontMetrics(font).height()
    first = QRect(whole.left(), (_row_height(font, 0) - height) // 2, whole.width(), height)
    under = QFontMetrics(under_font(font)).height()
    return first, QRect(whole.left(), first.bottom() + 1, whole.width(), under)


def _draw_lines(painter: QPainter, whole: QRect, text: str, under: list[str]) -> None:
    """A text in the painter's font, cut to `whole`'s width, and under it, smaller and paler, more
    lines, as they are. As plain text: a painter reads no markup."""
    font = painter.font()
    first, below = _lines_at(whole, font)
    line = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine
    line |= Qt.TextFlag.TextDontClip
    painter.setPen(text_colour())
    painter.drawText(first, line, _cut(text, font, whole.width()))
    painter.setPen(_faint(text_colour(), DIM))
    painter.setFont(under_font(font))
    for each in under:
        painter.drawText(below, line, each)
        below.translate(0, below.height())
    painter.setFont(font)


def _draw(painter: QPainter, at: QRect, icon: QIcon, text: str) -> None:
    """The icon, or the text in its place should the icon theme have none."""
    if icon.isNull():
        painter.setPen(text_colour())
        painter.drawText(at, Qt.AlignmentFlag.AlignCenter, _cut(text, painter.font(), at.width()))
    else:
        icon.paint(painter, at)
