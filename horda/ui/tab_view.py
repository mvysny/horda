"""The pages behind the tabs, one shown at a time."""

from collections.abc import Callable, Hashable
from dataclasses import dataclass

import shiboken6
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QWindow
from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget

from horda.terminal import LASTING, Status


@dataclass(eq=False)
class Page:
    """A page, and what its tab shows: texts that are plain, never markup, as a title names a
    folder in a VM; and its VM's colour, `#rrggbb`, if any."""

    widget: QWidget
    title: str
    tooltip: str = ""
    subtitle: str = ""
    """In place of the title while there is one: a terminal's title, as the program in it set it;
    empty if none."""
    pinned: bool = False
    """Always first, and never closed; in no group."""
    group: Hashable = None
    """The group it is in, which it never leaves; see TabView."""
    rank: int = 0
    """Where it goes among its group's pages: before those of a higher rank, and among those of
    its own where `TabView.add` puts it."""
    changing: bool = False
    """Its subtitle changes, maybe many times a second, as a program sets it: its tab is as wide
    whatever it says."""
    icon: QIcon | None = None
    colour: str | None = None
    closing: Callable[[Callable[[bool], None]], None] | None = None
    """Asked before the page closes, if anything: it calls back, now or later, whether the page
    may close, as a terminal does once its session ended, or once the user said to leave it."""
    rang: bool = False
    """It rang the bell since it was last seen, so its tab shows one: see `TabView.ring`."""
    status: Status | None = None
    """What the program in it says it does, as its tab shows it: see `TabView.report`."""


class TabView(QStackedWidget):
    """The pages in their order, the pinned ones first, and the one that is shown.

    The others come in groups, each page's for good: a group's pages together, by their rank, and
    those of a rank where `add` put them. The groups in the order `arrange` puts them in, which
    gets them in the order they came; again at `regroup`. Nothing else moves a page.

    Showing a page gives the focus back to where it was in it, as a browser does, or else to the
    page itself. `changed` says that a page came, went or moved, or that the groups changed;
    `retabbed` that a page's tab changed, which a terminal's title may do many times a second;
    `shown` that another page is shown; `emptied` that `close_page` closed the last page of a
    group, this one.
    """

    changed = Signal()
    retabbed = Signal(Page)
    shown = Signal()
    emptied = Signal(Page)

    def __init__(
        self, arrange: Callable[[list[Hashable]], list[Hashable]] = lambda groups: groups
    ) -> None:
        super().__init__()
        self._arrange = arrange
        self._pages: list[Page] = []
        self._came = 0
        """How many pages came so far."""
        self._group_came: dict[Hashable, int] = {}
        """When each group's first page came, while it has any: closing that one moves no group."""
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

    def groups(self) -> list[tuple[Hashable, list[Page]]]:
        """Each group in its order, with its pages in theirs; the pinned pages in none."""
        found: dict[Hashable, list[Page]] = {}
        for page in self._pages:
            if not page.pinned:
                found.setdefault(page.group, []).append(page)
        return list(found.items())

    def pages_of(self, group: Hashable) -> list[Page]:
        """The group's pages in their order; none if it has none."""
        return [page for page in self._pages if not page.pinned and page.group == group]

    def add(self, page: Page, after: Page | None = None) -> Page:
        """In its place: after the pinned pages, in its group, and among its rank right after
        `after` if that is of its group and its rank allows, as a new tab comes after the one it
        was opened from; or else after those that came before it. See D_tab_groups."""
        self._came += 1
        if not page.pinned:
            self._group_came.setdefault(page.group, self._came)
        kin = [] if page.pinned else self.pages_of(page.group)
        if after is not None and after in kin:
            self._pages.insert(self._pages.index(after) + 1, page)
        else:
            self._pages.append(page)
        self._sort()
        self.addWidget(page.widget)
        self.changed.emit()
        return page

    def regroup(self) -> None:
        """The groups in the order `arrange` puts them now, or what is told of them changed."""
        self._sort()
        self.changed.emit()

    def _sort(self) -> None:
        pinned = [page for page in self._pages if page.pinned]
        others = [page for page in self._pages if not page.pinned]
        came = self._group_came
        order = self._arrange(sorted(came, key=lambda group: came[group]))
        place = {group: i for i, group in enumerate(order)}
        # Stable, so that a rank's pages keep the order `add` gave them.
        others.sort(key=lambda page: (place.get(page.group, len(place)), page.rank))
        self._pages = pinned + others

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

    def report(self, page: Page, status: Status | None) -> None:
        """What the program in the page says it does now, which its tab shows: that it works, or
        waits for the user, for as long as it says so; that it is done, or failed, until the page
        is seen, as the bell. Nothing while it is idle, nor once it is done while the page is
        seen. See D_program_status."""
        if page not in self._pages:
            return
        if status is not None and (
            status.state == "idle" or (status.state in LASTING and self._seen(page))
        ):
            status = None
        if status != page.status:
            page.status = status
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

    def select_previous(self) -> None:
        shown = self.selected()
        if shown is not None and self.position(shown) > 0:
            self.select(self._pages[self.position(shown) - 1])

    def select_next(self) -> None:
        shown = self.selected()
        if shown is not None and self.position(shown) + 1 < len(self._pages):
            self.select(self._pages[self.position(shown) + 1])

    def close_page(self, page: Page) -> None:
        """Closes the page's widget, never a pinned one, once its `closing` says it may. If it was
        shown, its heir is shown now, see `_heir`."""
        if page.pinned or page not in self._pages:
            return

        def close(may: bool) -> None:
            if not may or page not in self._pages:
                return
            self._close(page)
            if not self.pages_of(page.group):
                self.emptied.emit(page)

        if page.closing is None:
            close(True)
        else:
            page.closing(close)

    def drop_page(self, page: Page) -> None:
        """Closes a page that is over by itself, without asking its `closing`, nor saying that its
        group is `emptied`: the user did nothing."""
        self._close(page)

    def close_group(self, group: Hashable) -> None:
        """Closes every page of the group at once, without asking any `closing`. The one that is
        shown goes last, so that none of the others is shown in between."""
        shown = self.selected()
        for page in sorted(self.pages_of(group), key=lambda page: page is shown):
            self._close(page)

    def _close(self, page: Page) -> None:
        if page not in self._pages:
            return  # closed meanwhile, as with the window
        if page is self.selected():
            heir = self._heir(page)
            if heir is not None:
                self.select(heir)
        self._pages.remove(page)
        if not self.pages_of(page.group):
            self._group_came.pop(page.group, None)
        self._focus.pop(page.widget, None)
        self.removeWidget(page.widget)
        page.widget.close()
        page.widget.deleteLater()
        self.changed.emit()

    def _heir(self, page: Page) -> Page | None:
        """What is shown once the page that is shown closes: the page before it in its group, or
        the one after it there if it was the first, as code-server is, so that the project stays
        in sight; with the group's last, the page before the group, a pinned one at the least.
        None if no other page is left. See D_tab_groups."""
        kin = self.pages_of(page.group)
        place = kin.index(page)
        if place > 0:
            return kin[place - 1]
        if len(kin) > 1:
            return kin[1]
        place = self.position(page)
        if place > 0:
            return self._pages[place - 1]
        return self._pages[1] if len(self._pages) > 1 else None

    def _page_of(self, widget: QWidget | None) -> Page | None:
        return next((page for page in self._pages if page.widget is widget), None)

    def _seen(self, page: Page) -> bool:
        """Shown while the window, or a dialog or menu of it, has the focus."""
        window = self.window().windowHandle()
        return page is self.selected() and window is not None and window.isActive()

    def _unring(self) -> None:
        """The page that is shown loses its bell, and that its program is done or failed, if it
        is seen now."""
        shown = self.selected()
        if shown is None or not self._seen(shown):
            return
        lasting = shown.status is not None and shown.status.state in LASTING
        if shown.rang or lasting:
            shown.rang = False
            if lasting:
                shown.status = None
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
