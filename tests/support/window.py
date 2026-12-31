"""What a test sees in the window, and how it gets to a folder."""

import contextlib
import http.client
import os
import re
import sys
import time
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import shiboken6
from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QImage, QPalette, Qt, QTextDocument
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QColorDialog,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QToolButton,
    QWidget,
)

from horda import process, themes
from horda.shell import Program
from horda.ui.about import About
from horda.ui.action_menu import ActionMenu
from horda.ui.code_tab import CodeTab
from horda.ui.files_tab import FilesTab
from horda.ui.folder_list import FolderRow
from horda.ui.orca_tab import OrcaTab
from horda.ui.preferences import Preferences
from horda.ui.projects_tab import NEW_HOST
from horda.ui.qterm_view import MARGIN, QTermView
from horda.ui.rows import Group, Row, Spinner
from horda.ui.tab_tree import Band, GroupLabel, Label, Mark, Tab, TabTree
from horda.ui.tab_view import Page
from horda.ui.terminal_tab import TerminalTab
from horda.ui.toasts import Toast
from horda.ui.vm_row import STATUS, VMRow
from horda.ui.window import Window
from tests.support.desktop import Desktop, wait_until


def close(window: Window) -> None:
    """As the user closes it, and then gone, as Python may hold it for long."""
    if shiboken6.isValid(window):
        window.close()
        window.deleteLater()
        wait_until(lambda: not shiboken6.isValid(window))


def widgets(parent: QWidget) -> Iterator[QWidget]:
    """Everything visible below a widget, also in its dialogs and menus."""
    for child in parent.findChildren(QWidget):
        if child.isVisible():
            yield child


def _top(widget: QWidget) -> tuple[int, int]:
    """Where a widget is, for the order things are read in: top to bottom, left to right."""
    at = widget.mapToGlobal(QPoint())
    return at.y(), at.x()


def _rows(window: Window) -> list[Row]:
    return sorted((w for w in widgets(window) if isinstance(w, Row)), key=_top)


def rows(window: Window) -> dict[str, str]:
    """The VMs or the folders, whichever are shown, top to bottom, with what is said about each: a
    VM's starts with its state, from its sign's tooltip, a folder's ends with its VM's name in
    brackets, from its pill."""
    return {row.title(): _about(row) for row in _rows(window)}


def _about(row: Row) -> str:
    said = row.subtitle()
    if isinstance(row, FolderRow):
        return f"{said} [{row.pill.text()}]"
    status = next((w for w in widgets(row) if w.objectName() == STATUS), None)
    if status is not None:
        state = tip(status)
        return f"{state} · {said}" if said else state
    return said


def pills(window: Window) -> dict[str, str | None]:
    """The folders that are shown, by name, with the colour of each one's pill."""
    return {row.title(): row.pill.tint for row in _rows(window) if isinstance(row, FolderRow)}


def groups(window: Window) -> list[tuple[str, list[str]]]:
    """The groups of rows that are shown, each with its title and the titles of its rows."""
    shown = sorted((w for w in widgets(window) if isinstance(w, Group)), key=_top)
    return [
        (group.title(), [row.title() for row in group.rows() if row.isVisible()]) for group in shown
    ]


def labels(window: Window) -> str:
    return "\n".join(labels_in(window))


def labels_in(widget: QWidget) -> list[str]:
    """What each visible label below the widget says."""
    return [w.text() for w in widgets(widget) if isinstance(w, QLabel)]


def meters(window: Window) -> str:
    shown = (w for w in widgets(window) if isinstance(w, QProgressBar))
    return " ".join(w.text() for w in shown if not isinstance(w, Spinner))


def waiting(window: Window) -> bool:
    """Whether a spinner is shown, as for a VM that starts or shuts down."""
    return any(isinstance(w, Spinner) for w in widgets(window))


def search(window: Window) -> QLineEdit:
    found = window.findChildren(QLineEdit)
    return next(w for w in found if w.placeholderText().startswith("Type to find"))


def searched(window: Window) -> str:
    """What is in the search."""
    return search(window).text()


def new_host(window: Window) -> QLineEdit:
    return next(w for w in window.findChildren(QLineEdit) if w.placeholderText() == NEW_HOST)


def focus() -> QWidget | None:
    return QApplication.focusWidget()


def has_keys(window: Window) -> bool:
    """Whether mutter gives the keys to the window. Not yet for a moment after a menu or a dialog
    over it closed, whatever Qt's focus widget says: a key then goes to what is gone. See
    R_qt_webengine."""
    return QGuiApplication.focusWindow() is window.windowHandle()


def row(window: Window, title: str) -> Row:
    """The VM or the folder of this name."""
    return next(w for w in _rows(window) if w.title() == title)


def button(window: Window, name: str) -> QAbstractButton:
    """A visible button with this text or tooltip."""
    buttons = (w for w in widgets(window) if isinstance(w, QAbstractButton))
    return next(b for b in buttons if name in b.text() or name in tip(b))


def buttons(window: Window) -> list[str]:
    """Those of the dialog or card that `Cancel` or `Skip` is in, left to right, the red ones in
    exclamation marks, as they are drawn."""
    found = [each for each in widgets(window) if isinstance(each, QPushButton)]
    last = next(each for each in found if each.text() in ("Cancel", "Skip"))
    beside = [each for each in found if each.parent() is last.parent()]
    beside.sort(key=lambda each: each.x())
    return [f"!{each.text()}!" if _is_red(each) else each.text() for each in beside]


def _is_red(button: QPushButton) -> bool:
    image = button.grab().toImage()
    # Between the edge and the words.
    colour = image.pixelColor(image.width() // 2, image.height() // 5)
    return colour.red() > 2 * max(colour.green(), colour.blue())


def tip(widget: QWidget) -> str:
    """The widget's tooltip as Qt shows it: as markup if it looks like some, as `QToolTip` does,
    else as it is."""
    said = widget.toolTip()
    document = QTextDocument()
    if Qt.mightBeRichText(said):
        document.setHtml(said)
    else:
        document.setPlainText(said)
    return document.toPlainText()


def toasts(window: Window) -> list[str]:
    """What the toasts that show say, the oldest first."""
    return [w.text for w in widgets(window) if isinstance(w, Toast)]


def shown(window: Window, text: str) -> bool:
    """Whether a button with this text is shown."""
    return any(isinstance(w, QAbstractButton) and w.text() == text for w in widgets(window))


def _tabs(window: Window) -> list[Tab]:
    """The tabs in the tree or the strip, in their order."""
    return sorted((w for w in widgets(window) if isinstance(w, Tab)), key=_top)


def tabs(window: Window) -> list[tuple[str, str | None]]:
    """The tabs of folders and terminals in their order: what each says, see `said`, and the
    colour of its group's band."""
    return [(said(tab.page), _band(tab).tint) for tab in _tabs(window) if not tab.page.pinned]


def _band(tab: Tab) -> Band:
    band = tab.parentWidget()
    assert isinstance(band, Band), band
    return band


def shown_group(window: Window) -> str | None:
    """The group whose tab is shown, which lies deeper in its colour, named as `bands` names it;
    None if none is."""
    shown = [_named(w.label.said) for w in widgets(window) if isinstance(w, Band) and w.active]
    assert len(shown) <= 1, shown
    return shown[0] if shown else None


def label_inks(window: Window, group: str) -> tuple[float, float]:
    """How deep in the text's colour the label of the group, named as `bands` names it, is at most
    on its first line and on its second, as it is on the window: 1 for the text's own colour, 0
    for its band's."""
    labels = (w for w in widgets(window) if isinstance(w, GroupLabel))
    label = next(label for label in labels if _named(label.said) == group)
    image = window.grab().toImage()
    text = QApplication.palette().color(QPalette.ColorRole.WindowText)
    first, second = (rect.translated(label.mapTo(window, QPoint())) for rect in label.lines_at())
    return _depth(image, first, text), _depth(image, second, text)


def tinge(window: Window, group: str, text: str) -> float:
    """How deep in its group's colour the tab that says `text`, in the group named as `bands`
    names it, is just under its top edge, as it is on the window: 0 for the window's own colour,
    1 for the group's."""
    grouped = (tab for tab in _tabs(window) if not tab.page.pinned and tab.text == text)
    tab = next(tab for tab in grouped if _named(_band(tab).label.said) == group)
    return _tinge_at(window, _band(tab), tab.mapTo(window, QPoint(tab.width() // 2, 3)))


def band_tinge(window: Window, group: str) -> float:
    """How deep in its colour the band of the group named as `bands` names it is, before its
    label's name, as it is on the window: 0 for the window's own colour, 1 for the group's."""
    labels = (w for w in widgets(window) if isinstance(w, GroupLabel))
    label = next(label for label in labels if _named(label.said) == group)
    band = label.parentWidget()
    assert isinstance(band, Band), band
    return _tinge_at(window, band, label.mapTo(window, QPoint(4, label.height() // 2)))


def _tinge_at(window: Window, band: Band, at: QPoint) -> float:
    colour = QApplication.palette().color(QPalette.ColorRole.WindowText)
    if band.tint is not None:
        colour = QColor(band.tint)
    image = window.grab().toImage()
    ratio = image.devicePixelRatio()
    found = image.pixelColor(round(at.x() * ratio), round(at.y() * ratio))
    base = QApplication.palette().color(QPalette.ColorRole.Window)
    return _along(found, base, colour)


def _depth(image: QImage, line: QRect, text: QColor) -> float:
    """How deep in the text's colour a line of text is at most, over the colour that most of
    the line has, its band's; 0 for a line that isn't there."""
    ratio = image.devicePixelRatio()
    pixels = [
        image.pixelColor(round((line.x() + x) * ratio), round((line.y() + y) * ratio))
        for x in range(line.width())
        for y in range(line.height())
    ]
    if not pixels:
        return 0
    band = QColor.fromRgb(Counter(pixel.rgb() for pixel in pixels).most_common(1)[0][0])
    return max(_along(pixel, band, text) for pixel in pixels)


def _along(colour: QColor, start: QColor, end: QColor) -> float:
    """Where the colour is on the way from `start`, 0, to `end`, 1."""
    way = [end.redF() - start.redF(), end.greenF() - start.greenF(), end.blueF() - start.blueF()]
    went = [
        colour.redF() - start.redF(),
        colour.greenF() - start.greenF(),
        colour.blueF() - start.blueF(),
    ]
    return sum(a * b for a, b in zip(way, went, strict=True)) / sum(a * a for a in way)


def titles(window: Window) -> list[str]:
    """Of the folders' and terminals' tabs, in their order."""
    return [title for title, _ in tabs(window)]


def tab_keys(window: Window) -> list[str]:
    """The digit that each tab shows, `0` on Projects; empty if none."""
    return [tab.key for tab in _tabs(window)]


def label_of(window: Window, name: str) -> GroupLabel:
    """The label of the group that names this folder or VM first."""
    shown = (w for w in widgets(window) if isinstance(w, GroupLabel))
    found = next((label for label in shown if label.said.name == name), None)
    if found is None:
        raise AssertionError(f"no group {name!r}")
    return found


def bands(window: Window) -> list[str]:
    """Each group of tabs, in its order: its label, as `shop`, `🖥 web` for a VM's own group, or
    `shop/x` for a folder inside the project `shop`; then, after `|`, what each of its tabs says,
    after `>_ ` for a terminal, `✳ ` for Claude Code and `⎇` alone for lazygit, the one that is
    shown in brackets. In the order they are on the screen."""
    shown = window.tabs.selected()
    found = []
    for label in sorted((w for w in widgets(window) if isinstance(w, GroupLabel)), key=_top):
        name = _named(label.said)
        band = label.parentWidget()
        texts = []
        for each in sorted((w for w in widgets(band) if isinstance(w, Tab)), key=_top):
            text, widget = each.text, each.page.widget
            if isinstance(widget, TerminalTab):
                sign = _SIGNS[widget.program]
                text = sign if widget.program is Program.LAZYGIT else f"{sign} {text}"
            texts.append(f"[{text}]" if each.page is shown else text)
        found.append(f"{name} | {' '.join(texts)}")
    return found


_SIGNS = {None: ">_", Program.LAZYGIT: "⎇", Program.CLAUDE: "✳"}


def _named(said: Label) -> str:
    """A group's label as `bands` writes it."""
    name = f"{said.name}/{said.under}" if said.under else said.name
    return f"🖥 {name}" if said.vm else name


def said(page: Page) -> str:
    """Which page it is: its folder's own name, after `>_ ` for a terminal, `⎇ ` for lazygit or
    `✳ ` for Claude Code. Its tab says less, as its group's label names the folder: see `bands`."""
    widget = page.widget
    if isinstance(widget, TerminalTab):
        assert page.icon is widget.tab_icon
        return f"{_SIGNS[widget.program]} {widget.name}"
    if isinstance(widget, CodeTab | FilesTab | OrcaTab):
        assert page.icon is widget.tab_icon
    if isinstance(widget, CodeTab):
        return widget.folder.name
    return page.title


def tab(window: Window, title: str) -> Tab:
    """The first tab that says this, see `said`."""
    found = next((tab for tab in _tabs(window) if said(tab.page) == title), None)
    if found is None:
        raise AssertionError(f"no tab {title!r}")
    return found


def ringing(window: Window) -> list[str]:
    """The tabs that show a bell, in their order, as `said` has them."""
    return [said(tab.page) for tab in _tabs(window) if tab.rings]


def tree(window: Window) -> TabTree:
    return next(w for w in widgets(window) if isinstance(w, TabTree))


def marks(window: Window) -> list[str]:
    """Which tabs, as `said` has them, the marks at the top and the bottom of the tabs are for."""
    shown = (w for w in widgets(window) if isinstance(w, Mark))
    return [said(mark.tab.page) for mark in sorted(shown, key=_top) if mark.tab is not None]


def in_sight(window: Window, title: str) -> bool:
    """Whether all of the tab that says this, see `said`, is where the tabs show, and not scrolled
    out of there."""
    shown = tab(window, title)
    return shown.visibleRegion().boundingRect() == shown.rect()


def crossed(window: Window) -> list[str]:
    """The tabs that show their close button, as `said` has them, in their order."""
    return [
        said(tab.page)
        for tab in _tabs(window)
        if any(isinstance(w, QToolButton) for w in widgets(tab))
    ]


def drawn(window: Window, tab: Tab, part: QRect) -> bool:
    """Whether anything is drawn in this part of the tab, on what it is on, as it is on the window:
    whether the part has more than one colour."""
    image = window.grab().toImage()
    ratio, at = image.devicePixelRatio(), tab.mapTo(window, part.topLeft())
    colours = {
        image.pixel(round((at.x() + x) * ratio), round((at.y() + y) * ratio))
        for x in range(part.width())
        for y in range(part.height())
    }
    return len(colours) > 1


def close_with_x(window: Window, desktop: Desktop, title: str) -> None:
    """Points at the tab that says this, see `said`, and clicks the button that then shows."""
    shown = tab(window, title)
    point_at(window, desktop, shown)
    wait_until(lambda: any(isinstance(w, QToolButton) for w in widgets(shown)))
    click(window, desktop, next(w for w in widgets(shown) if isinstance(w, QToolButton)))


def tab_order(window: Window) -> list[str]:
    """The tabs in their order, as `said` has them, the one that is shown in brackets."""
    shown = window.tabs.selected()
    pages = window.tabs.pages()
    return [f"[{said(page)}]" if page is shown else said(page) for page in pages]


def menu(window: Window) -> list[str]:
    """The lines of Alt+T's menu, if it is open: each action's title and its keys, and whether it
    is greyed out."""
    shown = next((w for w in widgets(window) if isinstance(w, ActionMenu)), None)
    if shown is None:
        return []
    return [f"{title} {keys}" + ("" if on else " (greyed)") for title, keys, on in shown.lines()]


def menu_closed(window: Window) -> None:
    """Waits until Alt+T's menu is closed and the window has the keys again: until then, the next
    key would go to the menu, or nowhere."""
    wait_until(lambda: not menu(window) and has_keys(window))


def preferences_closed(window: Window) -> None:
    """Waits until the preferences are closed and the window has the keys again."""
    wait_until(lambda: preferences_dialog(window) is None and has_keys(window))


def menu_points_at(window: Window, title: str) -> bool:
    """Whether Alt+T's menu is right beside the tab that says this, its top at the tab's top, to a
    pixel: with the Flatpak's Qt
    6.11.3, it shows one further to the right than Horda asked for, and not with 6.12."""
    shown = next(w for w in widgets(window) if isinstance(w, ActionMenu))
    beside = tab(window, title)
    off = shown.pos() - beside.mapToGlobal(QPoint(beside.width(), 0))
    return off.manhattanLength() <= 1


def dots(window: Window) -> dict[str, str | None]:
    """The VMs by name, with the colour of each one's dot."""
    return {
        vm.title(): colour(button)
        for vm in _rows(window)
        if isinstance(vm, VMRow)
        for button in widgets(vm)
        if isinstance(button, QToolButton) and button.menu() is not None
    }


def colour(button: QToolButton) -> str | None:
    """`#rrggbb` in the middle of a button's dot; None if there is nothing there, as in a ring."""
    image = button.icon().pixmap(64, 64).toImage()
    middle = image.pixelColor(image.width() // 2, image.height() // 2)
    return middle.name() if middle.alpha() else None


def pick_colour(window: Window, desktop: Desktop, vm: str, item: str) -> None:
    """Picks an item of the VM's colour menu, with the keys."""
    pick(window, desktop, f"The colour of {vm}'s tabs", item)


def pick(window: Window, desktop: Desktop, opener_name: str, item: str) -> None:
    """Picks an item of the menu of the button with this text or tooltip, with the keys."""
    wait_until(lambda: has_keys(window))  # not at once after a menu or a dialog
    opener = button(window, opener_name)
    assert isinstance(opener, QToolButton)
    opener.setFocus()
    wait_until(lambda: focus() is opener)
    shown = opener.menu()
    assert shown is not None
    # Until it has the keyboard: see Desktop.press, and closed before that, it would leave the
    # window without: see U_qt_popup_focus.
    desktop.press(
        " ",
        until=lambda: shown.isVisible() and QGuiApplication.focusWindow() is shown.windowHandle(),
    )

    def active() -> str:
        line = shown.activeAction()
        return "" if line is None else line.text()

    for _ in range(4):
        if active() == item:
            desktop.press("Enter")
            # The item may take the menu away with its button, as Forget does a host's.
            wait_until(lambda: not shiboken6.isValid(shown) or not shown.isVisible())
            return
        before = active()
        desktop.press("Down")
        wait_until(lambda before=before: active() != before)
    raise AssertionError(f"no {item} in the menu")


def colour_dialog() -> QColorDialog:
    """The one that is open, once it has the keyboard."""
    found: list[QColorDialog] = []

    def find() -> bool:
        windows = QApplication.topLevelWidgets()
        found[:] = [w for w in windows if isinstance(w, QColorDialog) and w.isActiveWindow()]
        return bool(found)

    wait_until(find)
    return found[0]


def preferences_dialog(window: Window) -> Preferences | None:
    return next((w for w in widgets(window) if isinstance(w, Preferences)), None)


def about_dialog(window: Window) -> About | None:
    return next((w for w in widgets(window) if isinstance(w, About)), None)


def _web(window: Window) -> QWebEngineView | None:
    return next((w for w in widgets(window) if isinstance(w, QWebEngineView)), None)


def page(window: Window) -> str:
    """The title of the web page that is shown."""
    web = _web(window)
    return "" if web is None else web.page().title()


def loaded(window: Window) -> bool:
    """Whether the page that is shown has loaded: its title may come before."""
    web = _web(window)
    return web is not None and not web.page().isLoading()


def takes_keys(window: Window) -> bool:
    """Whether the page that is shown has loaded and takes what is typed, which its title says too:
    see tests.code_server.PAGE."""
    return loaded(window) and _ask_pages(window, "drawn") == [True]


def listeners() -> list[int]:
    """The programs that listen here for a port in a VM, see horda/listen.py."""
    running = [each for each in process._running if each.program() == sys.executable]
    return [each.processId() for each in running]


def page_process(window: Window) -> int:
    """The pid of the process that runs the page that is shown; 0 while there is none."""
    web = _web(window)
    return 0 if web is None else web.page().renderProcessPid()


def zoom(window: Window) -> float:
    """How far the page that is shown is zoomed, as the page itself sees it: it is narrower."""
    web = _web(window)
    assert web is not None
    width = int(_ask_pages(window, "innerWidth")[0] or 0)
    return round(web.width() / width, 2) if width else 0  # 0 until the page is laid out


def wheeled(window: Window) -> float:
    """The clicks of the wheel that the page shown has seen, as VS Code reads them; down is
    negative. See tests.code_server.PAGE."""
    return float(_ask_pages(window, "wheeled")[0])


def shown_terminal(window: Window) -> QTermView | None:
    shown = window.tabs.selected()
    if shown is None or not isinstance(shown.widget, TerminalTab):
        return None
    views = (w for w in widgets(shown.widget) if isinstance(w, QTermView))
    return next(views, None)


def terminal(window: Window) -> str:
    """What the terminal that is shown shows; nothing if a terminal isn't shown."""
    shown = shown_terminal(window)
    return "" if shown is None else shown.text()


def open_menu(window: Window, desktop: Desktop) -> None:
    """Alt+T, held until the menu has the keyboard, as a hand holds it: let go of earlier, mutter
    may not have seen yet that the menu asks for it, and refuse; see Desktop.press. Not over a page
    that still loads, where the window may not get the keyboard back: see "Flakes" in
    design/testing.md."""
    wait_until(lambda: _web(window) is None or loaded(window), 10)
    desktop.press("Alt+t", until=lambda: _menu_has_keys(window))


def _menu_has_keys(window: Window) -> bool:
    shown = next((w for w in widgets(window) if isinstance(w, ActionMenu)), None)
    return shown is not None and QGuiApplication.focusWindow() is shown.windowHandle()


def from_menu(window: Window, desktop: Desktop, key: str) -> None:
    """Alt+T and then the key, as a hand types them; waits until the menu is closed."""
    open_menu(window, desktop)
    desktop.press(key)
    menu_closed(window)


def seen(window: Window) -> str:
    """What the window shows and who has the keyboard, for the report of a test that failed."""
    web = _web(window)
    focused = focus()
    said = {
        "tabs": tab_order(window),
        "menu": menu(window),
        "keys": f"window {has_keys(window)}, Qt's {QGuiApplication.focusWindow()}, "
        f"active {window.isActiveWindow()}, widget {focused}",
        "windows": [w for w in QApplication.topLevelWidgets() if w.isVisible()],
        "page": None if web is None else (web.page().title(), web.page().isLoading()),
        "toasts": toasts(window),
        "labels": labels_in(window),
        "terminal": terminal(window),
    }
    return "\n".join(f"{name}: {what}" for name, what in said.items())


def new_terminal(window: Window, desktop: Desktop) -> None:
    """Alt+T and then T, as a hand types them; waits until a new tab is shown and the window has
    the keys: until then, the next key would go to the menu, or to the tab before."""
    before = {id(page.widget) for page in window.tabs.pages()}
    open_menu(window, desktop)
    desktop.press("t")

    def shown() -> bool:
        selected = window.tabs.selected()
        return selected is not None and id(selected.widget) not in before

    wait_until(lambda: shown() and not menu(window) and has_keys(window))


def open_terminal(window: Window, desktop: Desktop) -> None:
    """Alt+T and then T, and waits until the new terminal's program printed something."""
    new_terminal(window, desktop)
    wait_until(lambda: bool(terminal(window)), 10)


def prompted(window: Window) -> bool:
    """Whether bash, as the stand-in for ssh starts it, waits for a command; `#` if root runs it."""
    return terminal(window).rstrip().endswith(("$", "#"))


def open_folder(window: Window, desktop: Desktop, name: str) -> None:
    """Types its name and Enter at once, also before the VMs have answered."""
    desktop.type(name)
    desktop.press("Enter")


def open_tabs(window: Window, desktop: Desktop, *names: str) -> None:
    """Opens these folders of the VM web, in this order, and goes back to Projects."""
    for name in names:
        open_folder(window, desktop, name)
        wait_until(lambda name=name: page(window) == f"/home/work/{name}:")
        desktop.press("Alt+Home")
        wait_until(lambda: "web" in rows(window))


def fetch(address: str) -> bytes:
    """What the normal browser would get at the address, without any proxy of the environment's."""
    url = urlsplit(address)
    connection = http.client.HTTPConnection(url.netloc, timeout=5)
    try:
        connection.request("GET", f"{url.path}?{url.query}")
        return connection.getresponse().read()
    finally:
        connection.close()


def text(window: Window) -> str:
    """Everything there is to read, in the web page too."""
    words = "document.title + '\\n' + (document.body?.innerText ?? '')"
    return "\n".join([labels(window), meters(window), *map(str, _ask_pages(window, words))])


def click(window: Window, desktop: Desktop, widget: QWidget, button: str = "left") -> None:
    """Clicks the middle of the widget with the pointer, with a button of `desktop.BUTTONS`."""
    point_at(window, desktop, widget)
    desktop.button(True, button)
    desktop.button(False, button)


def hold(window: Window, desktop: Desktop, widget: QWidget) -> None:
    """Presses the left button over the middle of the widget, and leaves it down."""
    point_at(window, desktop, widget)
    desktop.button(True)


def scroll(window: Window, desktop: Desktop, widget: QWidget, pixels: int) -> None:
    """Scrolls this far down with two fingers on a touchpad, over the middle of the widget."""
    point_at(window, desktop, widget)
    desktop.scroll(pixels)


def scrolled(window: Window) -> int:
    """How far down the list shown in Projects is scrolled, in pixels."""
    areas = (w for w in widgets(window) if isinstance(w, QScrollArea))
    area = next(area for area in areas if not isinstance(area.parentWidget(), TabTree))
    return area.verticalScrollBar().value()


def point_at_text(window: Window, desktop: Desktop, text: str) -> QTermView:
    """Moves the pointer to the middle of the text, which the terminal shown shows once, on one
    line, and returns the terminal."""
    shown = shown_terminal(window)
    assert shown is not None
    lines = [line for line in enumerate(shown.text().splitlines()) if text in line[1]]
    assert len(lines) == 1, f"{text!r} is on {len(lines)} lines of {shown.text()!r}"
    line, words = lines[0]
    column = words.index(text) + len(text) / 2
    width, height = cell_size(shown)
    at = QPoint(int(MARGIN + column * width), int(MARGIN + (line + 0.5) * height))
    point_at(window, desktop, drawing(shown), at)
    return shown


def drawing(shown: QTermView) -> QWidget:
    """The widget that draws the terminal's cells and takes the mouse, and shows the pointer:
    qtermwidget's own display."""
    native = shown.focusProxy()
    assert native is not None
    display = native.focusProxy()
    assert display is not None
    return display


def underlined(shown: QTermView) -> tuple[str, int] | None:
    """The text that the terminal shows a line under, drawn over it rather than printed, and how
    far below the top of its cells that is, in pixels; None if there is none, or not one."""
    image = shown.grab().toImage()
    assert image.devicePixelRatio() == 1
    width, height = int(shown.cell_width), shown.cell_height
    colour = themes.read(themes.DEFAULT).foreground
    found = []
    for y in range(image.height()):
        inked = "".join(
            "#" if image.pixelColor(x, y).name() == colour else " " for x in range(image.width())
        )
        found += [(y, *run.span()) for run in re.finditer("#" * 3 * width + "+", inked)]
    if len(found) != 1:
        return None
    y, start, end = found[0]
    line, below = divmod(y - MARGIN, height)
    columns = slice(round((start - MARGIN) / width), round((end - MARGIN) / width))
    return shown.text().splitlines()[line][columns], below


def pointer(shown: QTermView) -> Qt.CursorShape:
    """The pointer's shape over the terminal."""
    return drawing(shown).cursor().shape()


def cell_size(shown: QTermView) -> tuple[float, float]:
    """A cell's width and height. qtermwidget keeps its own: about its display's, less its margin
    all round, shared out, as less than a cell is left over."""
    columns, lines = shown.screen_size
    display = drawing(shown)
    return (display.width() - 2 * MARGIN) / columns, (display.height() - 2 * MARGIN) / lines


def point_at(window: Window, desktop: Desktop, widget: QWidget, at: QPoint | None = None) -> QPoint:
    """Moves the pointer to the middle of the widget, or to `at` in it, and says where that is in
    the window.

    Where the pointer is in the window, Qt has from the compositor's last move, as the test can't
    know where the window is on the screen; and again after each move. See R_headless_keys."""
    desktop.point()
    centre = _centre(window, widget) if at is None else widget.mapTo(window, at)
    for moves in range(6):
        pointer = window.mapFromGlobal(QCursor.pos())
        x, y = centre.x() - pointer.x(), centre.y() - pointer.y()
        if abs(x) < 1 and abs(y) < 1:
            break
        if moves == 5:
            raise AssertionError(f"the pointer stays at {pointer}, not at {centre}")
        desktop.move(x, y, 1)
    return centre


def _centre(window: Window, widget: QWidget) -> QPoint:
    """Where the middle of the widget is in the window."""
    return widget.mapTo(window, widget.rect().center())


def save_png(window: Window, path: Path) -> None:
    """A picture of the window as it is now."""
    # The page is drawn a moment after it has its text.
    later = time.monotonic() + 1
    wait_until(lambda: time.monotonic() > later)
    assert window.grab().save(str(path)), f"can't write {path}"


def web_processes() -> set[int]:
    """The processes that run pages for this test, Chromium's renderers, but not those that just
    ended. Children of its zygote, so they are looked for among all of this process's
    descendants."""
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            with contextlib.suppress(OSError, ValueError, IndexError):
                stat = (entry / "stat").read_text()
                parent = int(stat[stat.rindex(")") + 2 :].split()[1])
                children.setdefault(parent, []).append(int(entry.name))
    found, todo = set(), [os.getpid()]
    while todo:
        for child in children.get(todo.pop(), []):
            todo.append(child)
            with contextlib.suppress(OSError):
                if b"--type=renderer" in Path("/proc", str(child), "cmdline").read_bytes():
                    found.add(child)
    return found


def _ask_pages(window: Window, expression: str) -> list[object]:
    """What a JavaScript expression comes to in the page that is shown, if one is."""
    web = _web(window)
    if web is None:
        return []
    answers: list[object] = []
    web.page().runJavaScript(expression, 0, answers.append)
    wait_until(lambda: answers, 10)
    return answers
