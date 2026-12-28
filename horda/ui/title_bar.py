"""The window's title bar, which holds the tabs."""

from collections.abc import Callable, Hashable
from dataclasses import dataclass
from functools import cache, partial

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import (
    QFont,
    QFontMetrics,
    QIcon,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
)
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

from horda.terminal import Status
from horda.ui.rows import DIM, dim, heading, tool_button, tooltip
from horda.ui.tab_view import Page, TabView
from horda.ui.tint import mix, rgba, symbolic, text_colour, window_colour
from horda.ui.wheel import Wheel

TAB_HEIGHT = 34
"""As tall as a button in a header bar; taller if the font needs it, see `tab_height`."""

TITLE_WIDTH = 320
"""The most a tab's title takes; a longer one loses its start, and keeps the folder's own name."""

CHANGING_WIDTH = 120
"""How wide the title of a tab whose title changes is, whatever it says, so that a new one moves
no tab: a terminal's, as its program sets it. `✳ Claude Code` takes about 107 pixels."""

UNDER_WIDTH = 120
"""The most that the second line of a group's label takes, the name of a folder inside a project."""

UNDER_SCALE = 0.8
"""The size of the second line's font, to the first's."""

UNDERLINE = 3
"""How thick the line under the tab that is shown is."""

BAND_SPACING = 6
"""Between two groups; their tabs are closer, see `Band`."""

BAND_TINT = 0.22
"""How deep a group's band is in its VM's colour."""

GREY_BAND = 0.10
"""How deep it is in the text's colour, for a VM without a colour: as the pill on its folders in
Projects is, see `tint.Pill`."""

TAB_COVER = 0.90
"""How much of its own colour a group's tab has over its band, which shows through the rest; the tab
that is shown has all of the window's colour."""

TAB_TINT = 0.15
"""How much of its VM's colour a group's tab has mixed into the window's, in every group; none in
the tab that is shown. See D_title_bar."""

SHOWN_TINT = 0.15
"""How deep a layer of its colour lies over the band of the group whose tab is shown, which shows
through its tabs as through any group's. See D_title_bar."""

UNFOCUSED_VEIL = 0.5
"""How much of the window's colour lies over the whole bar while another window has the focus, as
libadwaita fades a header bar there. See D_title_bar."""

TAB_GAP = 3
"""Between a group's label and its first tab, between two of its tabs and after the last, where the
band shows, so that it wraps them."""

RADIUS = 10
"""Of a band's ends."""

KEYED = 10
"""How many tabs, from the first, show the digit that Alt takes to them, Projects' 0 among them: see
horda.tab_keys."""


def under_font(font: QFont) -> QFont:
    """The first line's font, smaller."""
    smaller = QFont(font)
    if font.pointSizeF() > 0:
        smaller.setPointSizeF(font.pointSizeF() * UNDER_SCALE)
    else:
        smaller.setPixelSize(max(1, round(font.pixelSize() * UNDER_SCALE)))
    return smaller


def tab_height(font: QFont) -> int:
    """TAB_HEIGHT, or more if a group's label of two lines needs more in this font, as GNOME's 11
    points do; the same for every tab and label, so that the bar doesn't grow when a worktree's
    group comes."""
    lines = QFontMetrics(font).height() + QFontMetrics(under_font(font)).height()
    return max(TAB_HEIGHT, lines + UNDERLINE)


BELL = "🔔"
"""The bell, should the icon theme have none."""


@cache
def bell_icon() -> QIcon:
    """Adwaita's bell, among its legacy icons, which versions 50 and 51 have, in the colour of the
    window's text."""
    return symbolic(QIcon.fromTheme("preferences-system-notifications-symbolic").pixmap(32, 32))


STATUS_ICONS = {
    "blocked": ("dialog-question-symbolic", "?"),
    "done": ("object-select-symbolic", "✓"),
    "error": ("dialog-error-symbolic", "!"),
}
"""For what the program in a tab says it is, see TabView.report: Adwaita's icon, in the colour of
the window's text as the bell is, and the text should the icon theme have none. While it is
`working`, a Wheel turns instead."""

_WAITING = {
    "permission": "Waiting for your permission",
    "question": "Waiting for your answer",
    "auth": "Waiting for you to log in",
}
_SAID = {"working": "Working", "blocked": "Waiting for you", "done": "Done", "error": "Failed"}


@cache
def status_icon(state: str) -> QIcon:
    """The icon for one of STATUS_ICONS' states; empty should the icon theme have none."""
    return symbolic(QIcon.fromTheme(STATUS_ICONS[state][0]).pixmap(32, 32))


def said_status(status: Status) -> str:
    """What a tab's tooltip says of the status, after the program's own message, if any: the
    VM's words, which it never reads."""
    said = _WAITING.get(status.kind, _SAID[status.state])
    return f"{said}: {status.message}" if status.message else said


@cache
def close_icon() -> QIcon:
    """Adwaita's cross in the colour of the window's text, as the bell is: Qt draws the file's own
    dark grey, which a dark style hides. The style's own, should the icon theme have none."""
    fallback = QApplication.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton)
    return symbolic(QIcon.fromTheme("window-close-symbolic", fallback).pixmap(32, 32))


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
    computer's icon comes before its name."""

    name: str
    under: str = ""
    vm: bool = False


class TitleBar(QWidget):
    """Horda's name, the tabs of the pinned pages, then each group of the view on a band of its
    own, its label first; and the window's buttons. The bands take what width their tabs need, and
    wrap onto more rows, a band at a time, when they don't fit; the window's buttons stay beside
    the first row. See D_title_bar.

    `describe` says what a group's label says, and `go` is what a click on it does. A click shows
    a tab's page, its close button or the middle button closes it. A right click shows the page
    too, and then calls `menu`, for the page's menu rather than the window's, see D_title_bar. The
    rest of the bar moves the window, and a double click there maximizes it, as a title bar does.
    While the window doesn't have the focus the bar is paler, see `mark_focused`.
    """

    def __init__(
        self,
        view: TabView,
        menu: Callable[[], None],
        describe: Callable[[Hashable], Label],
        go: Callable[[Hashable], None],
    ) -> None:
        super().__init__()
        self._view = view
        self._menu = menu
        self._describe = describe
        self._go = go
        self._tabs: dict[Page, Tab] = {}
        """A tab keeps its widget, as long as its page is there."""
        self._bands: dict[Hashable, Band] = {}
        """And a group its band."""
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
        self._veil = _Veil(self)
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

    def mark_focused(self, focused: bool) -> None:
        """Whether the window has the focus; without it, all of the bar fades into the window's
        colour."""
        self._veil.setVisible(not focused)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._veil.setGeometry(self.rect())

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
        """A tab for each pinned page, then a band for each group, in the view's order, each with
        its label as `describe` has it now; the first KEYED tabs with their digit, by their place
        in that order."""
        pages = self._view.pages()
        groups = self._view.groups()
        for page in self._tabs.keys() - set(pages):
            gone = self._tabs.pop(page)
            if page.pinned:
                self._flow.take(gone)
            gone.hide()
            gone.deleteLater()
        for page in pages:
            if page not in self._tabs:
                self._tabs[page] = Tab(self._view, page, self._menu)
        for group in self._bands.keys() - {group for group, _ in groups}:
            band = self._bands.pop(group)
            self._flow.take(band)
            band.deleteLater()
        items: list[QWidget] = [self._tabs[page] for page in pages if page.pinned]
        for group, members in groups:
            if group not in self._bands:
                self._bands[group] = Band(partial(self._go, group))
            band = self._bands[group]
            band.fill(self._describe(group), [self._tabs[page] for page in members])
            items.append(band)
        for place, item in enumerate(items):
            self._flow.put(item, place)
        for place, page in enumerate(pages):
            self._tabs[page].place = place
            self._tabs[page].refresh()
        self._show()

    def _retab(self, page: Page) -> None:
        """What one tab says now, and its group's colour; the others stay as they are."""
        tab = self._tabs.get(page)
        if tab is not None:
            tab.refresh()
        band = None if page.pinned else self._bands.get(page.group)
        if band is not None:
            band.refresh()

    def _show(self) -> None:
        """Which tab is shown, and which group has it, if any."""
        shown = self._view.selected()
        for tab in self._tabs.values():
            tab.mark_shown(tab.page is shown)
        for group, band in self._bands.items():
            band.mark_active(shown is not None and not shown.pinned and shown.group == group)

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


class Tab(QFrame):
    """One line: the digit that Alt takes to it, if any, paler, as `1:`, by its `place` among
    the tabs, Projects' `0:`; a page's icon, and its title, or its subtitle while it has one, an
    icon for what the program in it says it is, if anything, a bell if the page rang one since it
    was seen, and a button to close it. A pinned page has only its icon, or its title if there is no
    icon, and it can't be closed. A page without a title, as lazygit's, has only its icon.

    Under the title of a page whose subtitle changes, smaller and paler, is the message that comes
    with what the program says it is, if any, such as the step that an agent is at.

    The subtitle ends its tooltip too, and then what the program says it is. A page whose subtitle
    changes, a terminal's, has a title as
    wide as CHANGING_WIDTH whatever it says, so that a program changing it many times a second
    moves no tab.

    A pinned tab looks like a flat button in a header bar, and the one that is shown like a
    pressed one, on a line of the text's colour. A group's tab is in the window's colour with
    TAB_TINT of its VM's, or of the text's for a VM without one, over its group's band, which shows
    through it faintly, less under the pointer; the one that is shown is in the window's own colour,
    on a line of its VM's: the band and its label say the VM, see Band. The band of the group whose
    tab is shown is deeper, and so faintly are the others of its tabs.
    """

    def __init__(self, view: TabView, page: Page, menu: Callable[[], None]) -> None:
        super().__init__()
        self.setObjectName("tab")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFixedHeight(tab_height(self.font()))
        self.page = page
        self.place = 0
        """Where it is among the tabs, the first 0; the title bar keeps it so."""
        self._view = view
        self._menu = menu
        self._shown = False
        self._key = QLabel()
        dim(self._key)
        self._icon = QLabel()
        self._title = QLabel()
        self._title.setTextFormat(Qt.TextFormat.PlainText)
        self._under = QLabel()
        self._under.setTextFormat(Qt.TextFormat.PlainText)
        # In a style sheet, as GroupLabel's.
        self._under.setStyleSheet(f"color: {rgba(text_colour(), DIM)};")
        self._under.setFont(under_font(self._under.font()))
        self._under.setFixedWidth(CHANGING_WIDTH)
        self._under.hide()
        self._wheel = Wheel()
        self._wheel.setContentsMargins(6, 0, 0, 0)
        self._wheel.hide()
        self._status = QLabel()
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setContentsMargins(6, 0, 0, 0)
        self._status.hide()
        self._status_shown = ""
        """The state that `_wheel`, or `_status` with an icon, shows; empty if none."""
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
        # The gaps are the icon's margins, as each depends on what is beside it: see refresh.
        line.setSpacing(0)
        line.addWidget(self._key)
        line.addWidget(self._icon)
        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(0)
        titles.addStretch(1)
        titles.addWidget(self._title)
        titles.addWidget(self._under)
        titles.addStretch(1)
        line.addLayout(titles)
        line.addWidget(self._wheel)
        line.addWidget(self._status)
        line.addWidget(self._bell)
        if not page.pinned:
            close = tool_button("Close Tab", icon=close_icon())
            close.setFixedSize(24, 24)
            close.clicked.connect(lambda: view.close_page(page))
            line.addSpacing(6)
            line.addWidget(close)
        self.refresh()

    @property
    def title(self) -> str:
        return self.page.title

    @property
    def text(self) -> str:
        """What it says, shortened with `…` if need be; empty if only its icon shows."""
        return self._title.text() if not self._title.isHidden() else ""

    @property
    def text_width(self) -> int:
        return self._title.width()

    @property
    def key(self) -> str:
        """The digit before its icon and title, as `1:`; empty past the KEYED first tabs."""
        return self._key.text()

    @property
    def tint(self) -> str | None:
        """The colour of its VM, which its band has, and the line under it while it is shown."""
        return self.page.colour

    @property
    def rings(self) -> bool:
        """Whether it shows the bell."""
        return self._bell.isVisibleTo(self)

    @property
    def status(self) -> str:
        """The state that it shows, as `working`; empty if none."""
        shows = self._status.isVisibleTo(self) or self._wheel.isVisibleTo(self)
        return self._status_shown if shows else ""

    @property
    def turns(self) -> bool:
        """Whether its wheel turns."""
        return self._wheel.turns

    @property
    def under(self) -> str:
        """What it says under its title, shortened with `…` if need be; empty if nothing."""
        return self._under.text() if self._under.isVisibleTo(self) else ""

    def refresh(self) -> None:
        """Shows what the page's tab says now."""
        page = self.page
        keyed = self.place < KEYED
        self._key.setText(f"{self.place}:" if keyed else "")
        self._key.setVisible(keyed)
        icon = page.icon is not None and not page.icon.isNull()
        if icon:
            assert page.icon is not None
            self._icon.setPixmap(page.icon.pixmap(16, 16))
        self._icon.setVisible(icon)
        said = page.subtitle or page.title
        metrics = self._title.fontMetrics()
        if page.changing:
            self._title.setText(
                metrics.elidedText(said, Qt.TextElideMode.ElideRight, CHANGING_WIDTH)
            )
            self._title.setFixedWidth(CHANGING_WIDTH)
        else:
            self._title.setText(metrics.elidedText(said, Qt.TextElideMode.ElideLeft, TITLE_WIDTH))
        titled = bool(said) and not (page.pinned and icon)
        self._title.setVisible(titled)
        doing = page.status.message if page.status is not None and page.changing else ""
        self._under.setText(
            self._under.fontMetrics().elidedText(doing, Qt.TextElideMode.ElideRight, CHANGING_WIDTH)
        )
        self._under.setVisible(bool(doing))
        # `1:IDE` reads as one, but an icon needs room on both sides.
        self._icon.setContentsMargins(4 if keyed else 0, 0, 6 if titled else 0, 0)
        self._show_status(page.status)
        self._bell.setVisible(page.rang)
        lines = [page.tooltip or page.title, page.subtitle]
        if page.status is not None:
            lines.append(said_status(page.status))
        self.setToolTip(tooltip("\n".join(line for line in lines if line)))
        self._style()

    def _show_status(self, status: Status | None) -> None:
        state = "" if status is None else status.state
        if state == self._status_shown:
            return
        self._status_shown = state
        works = state == "working"
        self._wheel.setVisible(works)
        if state and not works:
            icon = status_icon(state)
            if icon.isNull():
                self._status.setText(STATUS_ICONS[state][1])
            else:
                self._status.setPixmap(icon.pixmap(16, 16))
        self._status.setVisible(bool(state) and not works)

    def mark_shown(self, shown: bool) -> None:
        """Whether this is the tab whose page is shown."""
        if shown != self._shown:
            self._shown = shown
            self._style()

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

    def _style(self) -> None:
        text = text_colour()
        if self.page.pinned:
            normal, hover, shown = "transparent", rgba(text, 0.07), rgba(text, 0.12)
            line = rgba(text, 1)
        else:
            window = window_colour()
            colour = text if self.page.colour is None else self.page.colour
            tinted = mix(window, colour, TAB_TINT)
            normal, hover = rgba(tinted, TAB_COVER), rgba(tinted, (TAB_COVER + 1) / 2)
            shown = rgba(window, 1)
            line = rgba(colour, 1)
        background = shown if self._shown else normal
        under = line if self._shown else "transparent"
        sheet = (
            f"#tab {{ background: {background}; border: none;"
            f" border-bottom: {UNDERLINE}px solid {under};"
            " border-top-left-radius: 9px; border-top-right-radius: 9px;"
            " border-bottom-left-radius: 4px; border-bottom-right-radius: 4px; }"
            f" #tab:hover {{ background: {shown if self._shown else hover}; }}"
        )
        # Not again when only the title changed: a style sheet costs.
        if sheet != self.styleSheet():
            self.setStyleSheet(sheet)


class GroupLabel(QWidget):
    """A group's label, as a Label says it: a computer's icon for a VM's own group; the name in
    semibold, and under it, smaller and paler, cut at UNDER_WIDTH, the name of a folder inside that
    project. On its band, in the text's colour. A click calls `go`.

    No tab: it has no page, and the tabs after it on its band are the group's."""

    def __init__(self, go: Callable[[], None]) -> None:
        super().__init__()
        self.setFixedHeight(tab_height(self.font()))
        self.said = Label("")
        self._go = go
        self._icon = QLabel()
        self._icon.setContentsMargins(0, 0, 6, 0)
        text = text_colour()
        # In style sheets: a palette set before the band is shown is lost (R_qt_style_sheets).
        self._name = QLabel()
        self._name.setTextFormat(Qt.TextFormat.PlainText)
        self._name.setStyleSheet(f"color: {rgba(text, 1)};")
        bold = self._name.font()
        bold.setWeight(QFont.Weight.DemiBold)
        self._name.setFont(bold)
        self._under = QLabel()
        self._under.setTextFormat(Qt.TextFormat.PlainText)
        self._under.setStyleSheet(f"color: {rgba(text, DIM)};")
        self._under.setFont(under_font(self._under.font()))
        lines = QVBoxLayout()
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(0)
        lines.addStretch(1)
        lines.addWidget(self._name)
        lines.addWidget(self._under)
        lines.addStretch(1)
        line = QHBoxLayout(self)
        line.setContentsMargins(10, 0, 10, 0)
        line.setSpacing(0)
        line.addWidget(self._icon)
        line.addLayout(lines)

    def show_label(self, said: Label) -> None:
        if said == self.said:
            return
        self.said = said
        icon = computer_icon()
        shows = said.vm and not icon.isNull()
        if shows:
            self._icon.setPixmap(icon.pixmap(16, 16))
        self._icon.setVisible(shows)
        self._name.setText(said.name)
        metrics = self._under.fontMetrics()
        self._under.setText(
            metrics.elidedText(said.under, Qt.TextElideMode.ElideRight, UNDER_WIDTH)
        )
        self._under.setVisible(bool(said.under))
        self.setToolTip(tooltip(f"{said.name}\n{said.under}" if said.under else said.name))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._go()
        else:
            super().mousePressEvent(event)


class Band(QFrame):
    """A group's label and its tabs, on a band of the VM's colour, faint, with rounded ends, which
    shows between the tabs and after the last, so that it wraps them; of the text's colour, fainter
    still, for a VM without one. While one of its tabs is shown, it lies under a layer of that
    colour, SHOWN_TINT deep. One item of the flow, so that the bar wraps between groups.

    Its colour is its tabs' pages', which are all of one VM. See D_title_bar."""

    def __init__(self, go: Callable[[], None]) -> None:
        super().__init__()
        self.setObjectName("band")
        self.label = GroupLabel(go)
        self._line = QHBoxLayout(self)
        self._line.setContentsMargins(0, 0, TAB_GAP, 0)
        self._line.setSpacing(TAB_GAP)
        self._line.addWidget(self.label)
        self._tabs: list[Tab] = []
        self.active = False
        """Whether one of its tabs is shown."""
        self.tint: str | None = None
        """The colour it is in, its VM's; None for the text's."""
        self.refresh()

    def fill(self, said: Label, tabs: list["Tab"]) -> None:
        """The label as it says, and these tabs after it, in this order."""
        self.label.show_label(said)
        if tabs != self._tabs:
            for tab in self._tabs:
                self._line.removeWidget(tab)
            for tab in tabs:
                self._line.addWidget(tab)
                tab.show()
            self._tabs = tabs
        self.refresh()

    def mark_active(self, active: bool) -> None:
        """Whether one of its tabs is shown."""
        if active != self.active:
            self.active = active
            self.refresh()

    def refresh(self) -> None:
        """In the colour that its tabs' pages have now, deeper while one of its tabs is shown."""
        self.tint = self._tabs[0].page.colour if self._tabs else None
        colour = text_colour() if self.tint is None else self.tint
        depth = GREY_BAND if self.tint is None else BAND_TINT
        if self.active:
            depth = 1 - (1 - depth) * (1 - SHOWN_TINT)
        sheet = f"#band {{ background: {rgba(colour, depth)}; border-radius: {RADIUS}px; }}"
        # Not again when only a tab's title changed: a style sheet costs.
        if sheet != self.styleSheet():
            self.setStyleSheet(sheet)


class _Flow(QLayout):
    """Widgets in a row, each as wide as it wants, onto the next row when one is full."""

    SPACING = BAND_SPACING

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
