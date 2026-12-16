"""The pages behind the tabs, one shown at a time."""

from collections.abc import Callable
from dataclasses import dataclass

import shiboken6
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QWindow
from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget


@dataclass(eq=False)
class Page:
    """A page, and what its tab shows: texts that are plain, never markup, as a title names a
    folder in a VM; and its VM's colour, `#rrggbb`, if any."""

    widget: QWidget
    title: str
    tooltip: str = ""
    subtitle: str = ""
    """Under the title, smaller: a terminal's title, as the program in it set it; empty if none."""
    pinned: bool = False
    """Always first, and never closed."""
    icon: QIcon | None = None
    colour: str | None = None
    closing: Callable[[Callable[[bool], None]], None] | None = None
    """Asked before the page closes, if anything: it calls back, now or later, whether the page
    may close, as a terminal does once its session ended, or once the user said to leave it."""
    rang: bool = False
    """It rang the bell since it was last seen, so its tab shows one: see `TabView.ring`."""


class TabView(QStackedWidget):
    """The pages in their order, the pinned ones first, and the one that is shown.

    Showing a page gives the focus back to where it was in it, as a browser does, or else to the
    page itself. `changed` says that a page came, went or moved; `retabbed` that a page's tab
    changed, which a terminal's title may do many times a second; `shown` that another page is
    shown.
    """

    changed = Signal()
    retabbed = Signal(Page)
    shown = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._pages: list[Page] = []
        self._focus: dict[QWidget, QWidget] = {}
        """Where the focus was last in each page."""
        app = QApplication.instance()
        assert isinstance(app, QApplication)
        app.focusChanged.connect(self._focused)
        app.focusWindowChanged.connect(self._window_focused)

    def pages(self) -> list[Page]:
        return list(self._pages)

    def selected(self) -> Page | None:
        return self._page_of(self.currentWidget())

    def position(self, page: Page) -> int:
        return self._pages.index(page)

    def n_pinned(self) -> int:
        return sum(page.pinned for page in self._pages)

    def add(self, page: Page, position: int | None = None) -> Page:
        """At the end, or at `position`; never before a pinned page, unless it is one."""
        last = self.n_pinned() if page.pinned else len(self._pages)
        place = last if position is None else min(position, len(self._pages))
        self._pages.insert(place if page.pinned else max(place, self.n_pinned()), page)
        self.addWidget(page.widget)
        self.changed.emit()
        return page

    def retab(self, page: Page) -> None:
        """Its title, tooltip, subtitle, icon or colour changed."""
        if page in self._pages:
            self.retabbed.emit(page)

    def ring(self, page: Page) -> None:
        """The page rang the bell: its tab shows one until the page is seen, which is when it is
        shown while the window, or a dialog or menu of it, has the focus. Not at all if it is seen
        already, as a terminal is where the user types. See D_bell."""
        if page in self._pages and not page.rang and not self._seen(page):
            page.rang = True
            self.retabbed.emit(page)

    def select(self, page: Page) -> None:
        if page not in self._pages:
            return
        self.setCurrentWidget(page.widget)
        focus = self._focus.get(page.widget)
        if focus is not None and shiboken6.isValid(focus) and focus.isVisible():
            focus.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            page.widget.setFocus(Qt.FocusReason.OtherFocusReason)
        self.shown.emit()
        self._unring()

    def select_nth(self, nth: int) -> None:
        if 0 <= nth < len(self._pages):
            self.select(self._pages[nth])

    def select_previous(self) -> None:
        shown = self.selected()
        if shown is not None and self.position(shown) > 0:
            self.select(self._pages[self.position(shown) - 1])

    def select_next(self) -> None:
        shown = self.selected()
        if shown is not None:
            self.select_nth(self.position(shown) + 1)

    def reorder(self, page: Page, position: int) -> None:
        """To `position`, but never before a pinned page; a pinned page stays."""
        if page.pinned or page not in self._pages:
            return
        place = max(self.n_pinned(), min(position, len(self._pages) - 1))
        if place != self.position(page):
            self._pages.remove(page)
            self._pages.insert(place, page)
            self.changed.emit()

    def close_page(self, page: Page) -> None:
        """Closes the page's widget, never a pinned one, once its `closing` says it may. If it was
        shown, the one after it is shown now, or else the one before."""
        if page.pinned or page not in self._pages:
            return
        if page.closing is None:
            self._close(page)
        else:
            page.closing(lambda may: self._close(page) if may else None)

    def _close(self, page: Page) -> None:
        if page not in self._pages:
            return  # closed meanwhile, as with the window
        if page is self.selected():
            place = self.position(page)
            self.select(self._pages[place + 1 if place + 1 < len(self._pages) else place - 1])
        self._pages.remove(page)
        self._focus.pop(page.widget, None)
        self.removeWidget(page.widget)
        page.widget.close()
        page.widget.deleteLater()
        self.changed.emit()

    def _page_of(self, widget: QWidget | None) -> Page | None:
        return next((page for page in self._pages if page.widget is widget), None)

    def _seen(self, page: Page) -> bool:
        """Shown while the window, or a dialog or menu of it, has the focus."""
        window = self.window().windowHandle()
        return page is self.selected() and window is not None and window.isActive()

    def _unring(self) -> None:
        """The page that is shown loses its bell, if it is seen now."""
        shown = self.selected()
        if shown is not None and shown.rang and self._seen(shown):
            shown.rang = False
            self.retabbed.emit(shown)

    def _focused(self, old: QWidget | None, new: QWidget | None) -> None:
        if new is None:
            return
        for page in self._pages:
            if page.widget.isAncestorOf(new):
                self._focus[page.widget] = new

    def _window_focused(self, window: QWindow | None) -> None:
        """Another window has the focus, or none: Horda's may have got it back."""
        self._unring()
