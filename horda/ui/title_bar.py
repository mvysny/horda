"""The window's title bar, which holds the tabs."""

from collections.abc import Callable
from functools import cache

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QFont, QFontMetrics, QIcon, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QMenu,
    QStyle,
    QVBoxLayout,
    QWidget,
    QWidgetItem,
)

from horda.ui.rows import dim, heading, tool_button, tooltip
from horda.ui.tab_view import Page, TabView
from horda.ui.tint import rgba, symbolic, text_colour

TAB_HEIGHT = 34
"""As tall as a button in a header bar; taller if the font needs it, see `tab_height`."""

TITLE_WIDTH = 320
"""The most a tab's title takes; a longer one loses its start, and keeps the folder's own name."""

SUBTITLE_WIDTH = 170
"""How wide a tab's subtitle is, whatever it says, so that a new one moves no tab: the most it
takes, and the least. Unless the line above it, the digit, the icon and the title, is wider: then
as wide as that."""

SUBTITLE_SCALE = 0.8
"""The size of the subtitle's font, to the title's."""

UNDERLINE = 3
"""How thick the line under the tab that is shown is."""


def subtitle_font(font: QFont) -> QFont:
    """The title's font, smaller."""
    smaller = QFont(font)
    if font.pointSizeF() > 0:
        smaller.setPointSizeF(font.pointSizeF() * SUBTITLE_SCALE)
    else:
        smaller.setPixelSize(max(1, round(font.pixelSize() * SUBTITLE_SCALE)))
    return smaller


def tab_height(font: QFont) -> int:
    """TAB_HEIGHT, or more if a title and a subtitle under it need more in this font, as GNOME's
    11 points do; the same for every tab, with a subtitle or not, so that the tabs never grow."""
    lines = QFontMetrics(font).height() + QFontMetrics(subtitle_font(font)).height()
    return max(TAB_HEIGHT, lines + UNDERLINE)


KEYED = 10
"""How many tabs, from the first, Alt and a digit show, Alt+0 Projects: see Window._alt_keys."""

BELL = "🔔"
"""The bell, should the icon theme have none."""


@cache
def bell_icon() -> QIcon:
    """Adwaita's bell, among its legacy icons, which versions 50 and 51 have, in the colour of the
    window's text."""
    return symbolic(QIcon.fromTheme("preferences-system-notifications-symbolic").pixmap(32, 32))


@cache
def close_icon() -> QIcon:
    """Adwaita's cross in the colour of the window's text, as the bell is: Qt draws the file's own
    dark grey, which a dark style hides. The style's own, should the icon theme have none."""
    fallback = QApplication.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton)
    return symbolic(QIcon.fromTheme("window-close-symbolic", fallback).pixmap(32, 32))


class TitleBar(QWidget):
    """Horda's name, a tab for each page of the view, and the window's buttons. The tabs take what
    width their titles need, and wrap onto more rows when they don't fit; the window's buttons stay
    beside the first row. See D_title_bar.

    A click shows a tab's page, its close button or the middle button closes it, and dragging it
    onto another tab moves it to that one's place. A right click shows the page too, and then
    calls `menu`, for the page's menu rather than the window's, see D_title_bar. The rest of the
    bar moves the window, and a double click there maximizes it, as a title bar does.
    """

    def __init__(self, view: TabView, menu: Callable[[], None]) -> None:
        super().__init__()
        self._view = view
        self._menu = menu
        self._tabs: dict[Page, Tab] = {}
        """A tab keeps its widget when it moves."""
        self._strip = QWidget()
        self._flow = _Flow(self._strip)
        height = tab_height(self.font())
        name = heading("Horda")
        name.setFixedHeight(height)
        name.setContentsMargins(6, 0, 6, 0)
        bar = QHBoxLayout(self)
        bar.setContentsMargins(6, 4, 4, 4)
        bar.setSpacing(6)
        bar.addWidget(name, 0, Qt.AlignmentFlag.AlignTop)
        bar.addWidget(self._strip, 1)
        bar.addLayout(self._controls(height), 0)
        view.changed.connect(self._list)
        view.retabbed.connect(self._retab)
        view.currentChanged.connect(lambda _: self._show())
        self._list()

    def pop_up(self, menu: QMenu, page: Page) -> None:
        """Shows the menu under the page's tab, until it closes; once."""
        tab = self._tabs[page]
        menu.popup(tab.mapToGlobal(QPoint(0, tab.height())))

    def tab_of(self, page: Page) -> "Tab":
        return self._tabs[page]

    def mousePressEvent(self, event: QMouseEvent) -> None:
        window = self.window().windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and window is not None:
            window.startSystemMove()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._maximize()

    def _list(self) -> None:
        """A tab for each page, in the view's order."""
        pages = self._view.pages()
        for page in self._tabs.keys() - set(pages):
            gone = self._tabs.pop(page)
            self._flow.take(gone)
            gone.deleteLater()
        for place, page in enumerate(pages):
            tab = self._tabs.get(page)
            if tab is None:
                tab = self._tabs[page] = Tab(self._view, page, self._drop, self._menu)
            self._flow.put(tab, place)
            tab.refresh(place)
        self._show()

    def _retab(self, page: Page) -> None:
        """What one tab says now; the others stay as they are."""
        tab = self._tabs.get(page)
        if tab is not None:
            tab.refresh(self._view.position(page))

    def _show(self) -> None:
        shown = self._view.selected()
        for tab in self._tabs.values():
            tab.mark_shown(tab.page is shown)

    def _drop(self, page: Page, at: QPoint) -> None:
        """Puts the page in the place of the tab it was dropped on, but never before a pinned
        one; dropped elsewhere, it stays where it was."""
        found = self._strip.childAt(self._strip.mapFromGlobal(at))
        while found is not None and not isinstance(found, Tab):
            found = found.parentWidget()
        if found is not None and found.page is not page:
            self._view.reorder(page, self._view.position(found.page))

    def _controls(self, height: int) -> QHBoxLayout:
        """The window's buttons, in the middle of the first row of tabs, which are `height` tall."""
        controls = QHBoxLayout()
        controls.setContentsMargins(0, (height - TAB_HEIGHT) // 2, 0, 0)
        controls.setSpacing(2)
        style = self.style()
        for tip, icon, act in (
            ("Minimize", QStyle.StandardPixmap.SP_TitleBarMinButton, self._minimize),
            ("Maximize", QStyle.StandardPixmap.SP_TitleBarMaxButton, self._maximize),
            ("Close", QStyle.StandardPixmap.SP_TitleBarCloseButton, lambda: self.window().close()),
        ):
            button = tool_button(tip, icon=style.standardIcon(icon))
            button.setFixedSize(TAB_HEIGHT, TAB_HEIGHT)
            button.clicked.connect(act)
            controls.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        return controls

    def _minimize(self) -> None:
        self.window().showMinimized()

    def _maximize(self) -> None:
        window = self.window()
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()


class Tab(QFrame):
    """The digit that Alt takes to it, if any, paler, as `1:`; a page's icon and title, a bell if
    the page rang one since it was seen, and a button to close it. A pinned page has only its icon,
    or its title if there is no icon, and it can be neither closed nor dragged.

    A page's subtitle, a terminal's title, goes under the digit, the icon and the title, smaller
    and paler, and ends its tooltip. While there is one, the tab is as wide as SUBTITLE_WIDTH
    needs, whatever it says, so that the subtitle a program changes many times a second moves no
    tab.

    A tab looks like a flat button in a header bar, and the one that is shown like a pressed one,
    on a line of the text's colour; a tinted tab is in its VM's colour, deeper under the pointer
    and deeper still when it is shown, on a line of the full colour.
    """

    def __init__(
        self,
        view: TabView,
        page: Page,
        drop: Callable[[Page, QPoint], None],
        menu: Callable[[], None],
    ) -> None:
        super().__init__()
        self.setObjectName("tab")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFixedHeight(tab_height(self.font()))
        self.page = page
        self._view = view
        self._drop = drop
        self._menu = menu
        self._shown = False
        self._pressed_at: QPoint | None = None
        self._dragging = False
        self._key = QLabel()
        dim(self._key)
        self._icon = QLabel()
        self._title = QLabel()
        self._title.setTextFormat(Qt.TextFormat.PlainText)
        self._subtitle = QLabel()
        self._subtitle.setTextFormat(Qt.TextFormat.PlainText)
        self._subtitle.setFont(subtitle_font(self._subtitle.font()))
        dim(self._subtitle)
        self._subtitle.hide()
        # The digit and the title on one line, as tall as each other, so that they share a
        # baseline; the icon in the middle of it; the subtitle under all three.
        first = QHBoxLayout()
        first.setContentsMargins(0, 0, 0, 0)
        # The gaps are the icon's margins, as each depends on what is beside it: see refresh.
        first.setSpacing(0)
        first.addWidget(self._key)
        first.addWidget(self._icon)
        first.addWidget(self._title)
        first.addStretch(1)
        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(0)
        titles.addStretch(1)
        titles.addLayout(first)
        titles.addWidget(self._subtitle)
        titles.addStretch(1)
        self._bell = QLabel()
        bell = bell_icon()
        if bell.isNull():
            self._bell.setText(BELL)
        else:
            self._bell.setPixmap(bell.pixmap(16, 16))
        self._bell.setContentsMargins(6, 0, 0, 0)
        self._bell.hide()
        line = QHBoxLayout(self)
        line.setContentsMargins(9 if page.pinned else 8, 0, 9 if page.pinned else 2, 0)
        line.setSpacing(0)
        line.addLayout(titles)
        line.addWidget(self._bell)
        if not page.pinned:
            close = tool_button("Close Tab", icon=close_icon())
            close.setFixedSize(24, 24)
            close.clicked.connect(lambda: view.close_page(page))
            line.addSpacing(6)
            line.addWidget(close)

    @property
    def title(self) -> str:
        return self.page.title

    @property
    def key(self) -> str:
        """The digit before its icon and title, as `1:`; empty past the tenth tab."""
        return self._key.text()

    @property
    def subtitle(self) -> str:
        """What it shows under its title, shortened with `…` if need be; empty if nothing."""
        return self._subtitle.text() if not self._subtitle.isHidden() else ""

    @property
    def subtitle_width(self) -> int:
        return self._subtitle.width()

    @property
    def tint(self) -> str | None:
        """The colour of its VM."""
        return self.page.colour

    @property
    def rings(self) -> bool:
        """Whether it shows the bell."""
        return self._bell.isVisibleTo(self)

    def refresh(self, place: int) -> None:
        """Shows what the page's tab says now, at this place among the tabs, the first 0."""
        page = self.page
        self._key.setText(f"{place}:" if place < KEYED else "")
        self._key.setVisible(place < KEYED)
        icon = page.icon is not None and not page.icon.isNull()
        if icon:
            assert page.icon is not None
            self._icon.setPixmap(page.icon.pixmap(16, 16))
        self._icon.setVisible(icon)
        metrics = self._title.fontMetrics()
        self._title.setText(metrics.elidedText(page.title, Qt.TextElideMode.ElideLeft, TITLE_WIDTH))
        titled = not (page.pinned and icon)
        self._title.setVisible(titled)
        # `1:api` reads as one, but an icon needs room on both sides.
        self._icon.setContentsMargins(4 if place < KEYED else 0, 0, 6 if titled else 0, 0)
        subtitle = page.subtitle if titled else ""
        if subtitle:
            above = (self._key, self._icon, self._title)
            line = sum(shown.sizeHint().width() for shown in above if not shown.isHidden())
            width = max(SUBTITLE_WIDTH, line)
            small = self._subtitle.fontMetrics()
            self._subtitle.setText(small.elidedText(subtitle, Qt.TextElideMode.ElideRight, width))
            self._subtitle.setFixedWidth(width)
        self._subtitle.setVisible(bool(subtitle))
        self._bell.setVisible(page.rang)
        said = page.tooltip or page.title
        self.setToolTip(tooltip(f"{said}\n{subtitle}" if subtitle else said))
        self._style()

    def mark_shown(self, shown: bool) -> None:
        """Whether this is the tab whose page is shown."""
        if shown != self._shown:
            self._shown = shown
            self._style()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        button = event.button()
        if button == Qt.MouseButton.LeftButton:
            self._view.select(self.page)
            self._pressed_at = event.globalPosition().toPoint()
        elif button == Qt.MouseButton.RightButton:
            self._view.select(self.page)
            self._menu()
        elif button == Qt.MouseButton.MiddleButton:
            self._view.close_page(self.page)
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._pressed_at is None or self.page.pinned:
            return
        moved = (event.globalPosition().toPoint() - self._pressed_at).manhattanLength()
        if not self._dragging and moved >= QApplication.startDragDistance():
            self._dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self.unsetCursor()
            self._drop(self.page, event.globalPosition().toPoint())
        self._pressed_at = None
        self._dragging = False

    def _style(self) -> None:
        colour = self.page.colour
        text = text_colour(self)
        if colour is None:
            normal, hover, shown, line = "transparent", rgba(text, 0.07), rgba(text, 0.12), text
            line_colour = rgba(line, 1)
        else:
            normal, hover, shown = rgba(colour, 0.16), rgba(colour, 0.24), rgba(colour, 0.34)
            line_colour = rgba(colour, 1)
        background = shown if self._shown else normal
        under = line_colour if self._shown else "transparent"
        sheet = (
            f"#tab {{ background: {background}; border: none;"
            f" border-bottom: {UNDERLINE}px solid {under};"
            " border-top-left-radius: 9px; border-top-right-radius: 9px;"
            " border-bottom-left-radius: 4px; border-bottom-right-radius: 4px; }"
            f" #tab:hover {{ background: {shown if self._shown else hover}; }}"
        )
        # Not again when only the subtitle changed: a style sheet costs.
        if sheet != self.styleSheet():
            self.setStyleSheet(sheet)


class _Flow(QLayout):
    """Widgets in a row, each as wide as it wants, onto the next row when one is full."""

    SPACING = 3

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self._items: list[QLayoutItem] = []

    def put(self, widget: QWidget, place: int) -> None:
        """At `place`, whether it was in here already or not."""
        found = next((item for item in self._items if item.widget() is widget), None)
        if found is not None:
            if self._items.index(found) == place:
                return
            self._items.remove(found)
        else:
            self.addChildWidget(widget)
            found = QWidgetItem(widget)
        self._items.insert(place, found)
        self.invalidate()

    def take(self, widget: QWidget) -> None:
        self._items = [item for item in self._items if item.widget() is not widget]
        widget.hide()
        self.invalidate()

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._lay_out(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._lay_out(rect, apply=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _lay_out(self, rect: QRect, *, apply: bool) -> int:
        """Places the widgets, if `apply`; returns how high they take."""
        x, y, row_height = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and row_height > 0:
                x, y, row_height = rect.x(), y + row_height + self.SPACING, 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self.SPACING
            row_height = max(row_height, hint.height())
        return y + row_height - rect.y()
