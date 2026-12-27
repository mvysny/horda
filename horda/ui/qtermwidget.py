"""qtermwidget, LXQt's terminal widget, which draws in C++: the library as Fedora and Ubuntu ship
it, reached through ctypes, with nothing built (D_qtermwidget). Neither ships Python bindings for
it, and the methods Horda needs are no slots, so Qt can't call them by name (R_qtermwidget).

A call goes to the method's own symbol, its C++ name as the compiler mangles it, which a library
keeps for as long as its soname, `libqtermwidget6.so.2`. Its arguments are pointers and numbers
alone: a QFont is PySide's own object, and a QString is laid out here as Qt 6 lays out one that
holds text it doesn't own, `QString::fromRawData`'s. A QTermWidget is made by qtermwidget's own
factory, so Horda needs no size of it.
"""

import ctypes
import functools
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

import shiboken6
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QScrollBar, QWidget

LIBRARY = "libqtermwidget6.so.2"

_P = ctypes.c_void_p
_INT = ctypes.c_int
_INT_AT = ctypes.POINTER(ctypes.c_int)
"""An `int&`, which the C++ ABI passes as a pointer."""
_BOOL = ctypes.c_bool

_SIGNATURES: dict[str, tuple[str, Any, list[Any]]] = {
    "create": ("_ZNK11QTermWidget12createWidgetEi", _P, [_P, _INT]),
    "slave_fd": ("_ZNK11QTermWidget13getPtySlaveFdEv", _INT, [_P]),
    "set_font": ("_ZN11QTermWidget15setTerminalFontERK5QFont", None, [_P, _P]),
    "set_colour_scheme": ("_ZN11QTermWidget14setColorSchemeERK7QString", None, [_P, _P]),
    "set_history_size": ("_ZN11QTermWidget14setHistorySizeEi", None, [_P, _INT]),
    "set_size_hint": ("_ZN11QTermWidget19setTerminalSizeHintEb", None, [_P, _BOOL]),
    "set_margin": ("_ZN11QTermWidget9setMarginEi", None, [_P, _INT]),
    "save_history": ("_ZN11QTermWidget11saveHistoryEP9QIODevice", None, [_P, _P]),
    "send_text": ("_ZN11QTermWidget8sendTextERK7QString", None, [_P, _P]),
    "copy": ("_ZN11QTermWidget13copyClipboardEv", None, [_P]),
    "select_from": ("_ZN11QTermWidget17setSelectionStartEii", None, [_P, _INT, _INT]),
    "select_to": ("_ZN11QTermWidget15setSelectionEndEii", None, [_P, _INT, _INT]),
    "selected_from": ("_ZN11QTermWidget17getSelectionStartERiS0_", None, [_P, _INT_AT, _INT_AT]),
    "selected_to": ("_ZN11QTermWidget15getSelectionEndERiS0_", None, [_P, _INT_AT, _INT_AT]),
    "history_lines": ("_ZN11QTermWidget17historyLinesCountEv", _INT, [_P]),
    "columns": ("_ZN11QTermWidget18screenColumnsCountEv", _INT, [_P]),
    "lines": ("_ZN11QTermWidget16screenLinesCountEv", _INT, [_P]),
    "hot_spot_at": ("_ZNK11QTermWidget12getHotSpotAtERK6QPoint", _P, [_P, _P]),
}
"""What Horda calls: its name here, its symbol, what it returns and takes, `this` first. Each
is a member, never static, as qtermwidget.h declares it: a symbol doesn't say which a method is,
and a static one would take no `this`. qtermwidget 2.3.0, Ubuntu 26.04's, has them all."""

_LINKS_OF_PROGRAMS = ("_ZN11QTermWidget24setOsc8HyperlinksEnabledEb", None, [_P, _BOOL])
"""The switch for the links that programs set, OSC 8: qtermwidget 2.5.0 has it, and the links;
2.3.0 neither (R_qtermwidget)."""

_KNOWS_LINKS_OF_PROGRAMS = "_ZN7Konsole15HyperlinkFilter16staticMetaObjectE"
"""What a qtermwidget that draws the links that programs set has."""

_HOT_SPOTS: dict[str, tuple[str, Any, list[Any]]] = {
    "line": ("_ZNK7Konsole6Filter7HotSpot9startLineEv", _INT, [_P]),
    "column": ("_ZNK7Konsole6Filter7HotSpot11startColumnEv", _INT, [_P]),
    "end_line": ("_ZNK7Konsole6Filter7HotSpot7endLineEv", _INT, [_P]),
    "end_column": ("_ZNK7Konsole6Filter7HotSpot9endColumnEv", _INT, [_P]),
}
"""What says where the hot spot that `getHotSpotAt` gave is (R_qtermwidget)."""

_KINDS = {
    "_ZTIN7Konsole15HyperlinkFilter7HotSpotE": "link",
    "_ZTIN7Konsole9UrlFilter7HotSpotE": "address",
}
"""A hot spot's class, by its type info, as Horda calls its kind: a link that a program set, OSC 8,
or an address that the text shows."""


_FREE = "_ZN10QArrayData10deallocateEPS_xx"
"""What frees the text of a QString that Qt handed out, once nothing else holds it: Qt 6's own, as a
QString's destructor is in no library."""


@dataclass(frozen=True)
class HotSpot:
    """Where qtermwidget found something to click, and what, `kind`: `link`, one that a program
    set, or `address`, one that the text shows. From its first cell, `line` and `column`, to its
    last, `end_line` and `end_column`, the columns as qtermwidget counts them, one past the text
    (R_qtermwidget)."""

    kind: str
    line: int
    column: int
    end_line: int
    end_column: int


Width = Callable[[str], int]
"""How many cells a character takes, as `wcwidth` says: 0 for a mark that joins the one before,
less than 0 for one that can't be printed."""


def screen_rows(text: str, columns: int, lines: int, width: Width) -> list[list[str]] | None:
    """What the screen shows, line by line, each cell's text as horda.links.Row has it, from what
    `QTermWidget.text` gives: the screen's lines and one more that qtermwidget keeps below them,
    each as far as anything was drawn on it, ended by a line feed but one that wrapped, which goes
    on in the next, and the last, which has one only where it doesn't fill its line; a wide
    character once, for its cells; a mark that joins the character before it after it. The cells
    are laid out again with the widths that qtermwidget gave the characters, `width`
    (R_qtermwidget).

    None where the cells can't be told for sure: a line that wrapped is seen only where it holds
    more than a line's cells, and one that wrapped onto a line of spaces alone isn't, so the lines
    laid out must be as many as there are."""
    rows: list[list[str]] = []
    for joined in text.split("\n"):
        cells: list[str] = []
        for character in joined:
            taken = width(character)
            if taken == 0 and cells:
                cells[-1] += character
                continue
            if taken > 1 and len(cells) // columns != (len(cells) + taken - 1) // columns:
                return None  # a wide character across a line's end, which never is
            cells += [character] + [""] * (max(taken, 1) - 1)
        rows += [cells[at : at + columns] for at in range(0, max(len(cells), 1), columns)]
    # The line below the screen, and after a line feed that ends it, an empty one.
    if len(rows) != lines + 1 + text.endswith("\n"):
        return None
    return [row + [" "] * (columns - len(row)) for row in rows[:lines]]


_PRIVATE_USE = 29
"""utf8proc's `UTF8PROC_CATEGORY_CO`."""


@functools.cache
def _width() -> Width | None:
    """How qtermwidget measures a character's cells, its `konsole_wcwidth`: with utf8proc where it
    was built with that, as Ubuntu's is, and a private-use character as one cell; else with glibc's
    `wcwidth`, in the locale that it measures them in, this process's (R_qtermwidget). None where
    there is neither."""
    try:
        # Finds what qtermwidget itself is linked to, so utf8proc only if it measures with that.
        library = ctypes.CDLL(LIBRARY)
        if hasattr(library, "utf8proc_charwidth"):
            charwidth, category = library.utf8proc_charwidth, library.utf8proc_category
            for function in (charwidth, category):
                function.restype, function.argtypes = _INT, [ctypes.c_int32]
            return lambda character: (
                1 if category(ord(character)) == _PRIVATE_USE else int(charwidth(ord(character)))
            )
        wcwidth = ctypes.CDLL(None).wcwidth
    except (OSError, AttributeError) as e:
        logging.getLogger(__name__).info("no way to lay qtermwidget's text out: %s", e)
        return None
    wcwidth.restype, wcwidth.argtypes = _INT, [ctypes.c_wchar]
    return lambda character: int(wcwidth(character))


class _QString(ctypes.Structure):
    """Qt 6's QString, as `QString::fromRawData` makes one: no data of Qt's own (`d` null), the
    UTF-16 text at `ptr`, `size` units long. A copy that Qt keeps points at the same text, so the
    text is kept for as long as Qt may read it: for the call, or for as long as Horda runs, see
    `_MADE`."""

    _fields_ = (("d", ctypes.c_void_p), ("ptr", ctypes.c_void_p), ("size", ctypes.c_ssize_t))


class _QPoint(ctypes.Structure):
    """Qt 6's QPoint: x, then y."""

    _fields_ = (("x", ctypes.c_int), ("y", ctypes.c_int))


_SELECTED_TEXT = "_ZN11QTermWidget12selectedTextEb"
"""It returns a QString, which the C++ ABI hands out as it does any struct of this size."""


_Made = tuple[ctypes.Array[ctypes.c_char], _QString]

_MADE: dict[str, _Made] = {}
"""The QStrings that qtermwidget keeps, with their text, by the text: the paths of the colour
schemes, made once each."""


def _made(text: str) -> _Made:
    data = text.encode("utf-16-le")
    buffer = ctypes.create_string_buffer(data + b"\0\0", len(data) + 2)
    return buffer, _QString(None, ctypes.addressof(buffer), len(data) // 2)


def _pointer(made: _Made) -> ctypes.c_void_p:
    return ctypes.c_void_p(ctypes.addressof(made[1]))


class _Library:
    def __init__(self) -> None:
        library = ctypes.CDLL(LIBRARY)
        self.calls: dict[str, Callable[..., Any]] = {}
        for name, (symbol, returned, taken) in _SIGNATURES.items():
            function = getattr(library, symbol)
            function.restype, function.argtypes = returned, taken
            self.calls[name] = function
        self.selected_text = getattr(library, _SELECTED_TEXT)
        self.selected_text.restype, self.selected_text.argtypes = _QString, [_P, _BOOL]
        self.free = getattr(library, _FREE)  # found in what qtermwidget is linked to
        self.free.restype, self.free.argtypes = None, [_P, ctypes.c_ssize_t, ctypes.c_ssize_t]
        symbol, returned, taken = _LINKS_OF_PROGRAMS
        self.links_off: Callable[..., Any] | None = None
        if hasattr(library, symbol):
            function = getattr(library, symbol)
            function.restype, function.argtypes = returned, taken
            self.links_off = function
        elif hasattr(library, _KNOWS_LINKS_OF_PROGRAMS):
            raise AttributeError("it opens the links that programs set, and can't be told not to")
        self.hot_spots: dict[str, Callable[..., Any]] = {}
        self.kinds: dict[int, str] = {}
        if all(hasattr(library, s) for s, _, _ in _HOT_SPOTS.values()) and all(
            hasattr(library, s) for s in _KINDS
        ):
            for name, (symbol, returned, taken) in _HOT_SPOTS.items():
                function = getattr(library, symbol)
                function.restype, function.argtypes = returned, taken
                self.hot_spots[name] = function
            for symbol, kind in _KINDS.items():
                self.kinds[ctypes.addressof(ctypes.c_char.in_dll(library, symbol))] = kind


_W = TypeVar("_W", bound=QWidget)

_loaded: "_Library | str | None" = None


def _library() -> "_Library | str":
    global _loaded
    if _loaded is None:
        try:
            _loaded = _Library()
        except (OSError, AttributeError) as e:
            _loaded = str(e)
    return _loaded


def qstring(text: str) -> ctypes.c_void_p:
    """A QString for qtermwidget to keep, kept for as long as Horda runs."""
    if text not in _MADE:
        _MADE[text] = _made(text)
    return _pointer(_MADE[text])


def _whole(part: int) -> int:
    """The object that `part`, a base class's part of it, belongs to, as `dynamic_cast<void*>`
    finds it: the C++ ABI of Linux, Itanium's, keeps the distance at the start of the part's
    vtable, two pointers before where the part points ("offset to top")."""
    vtable = ctypes.c_void_p.from_address(part).value
    assert vtable is not None
    return part + ctypes.c_ssize_t.from_address(vtable - 2 * ctypes.sizeof(_P)).value


def _wrapped(address: int, kind: type[_W]) -> _W:
    """PySide's object for a widget that qtermwidget made just now. PySide may still keep one for
    another that was there before and is gone, and would give that: so what it gives first is let
    go, whichever it was. See U_pyside_leftover_wrapper."""
    shiboken6.invalidate(shiboken6.wrapInstance(address, kind))
    widget = shiboken6.wrapInstance(address, kind)
    assert isinstance(widget, kind)
    return widget


class QTermWidget:
    """A QTermWidget, as `widget`, the QWidget that PySide knows it as, which a layout then
    takes, and Qt deletes with its parent; its signals are Qt's, connected by name. Its pty runs
    no program: its other side, `slave_fd`, is Horda's, where what the program prints goes in,
    and the keys that it sends the program come out. Once Qt deleted it, `gone` says so, and its
    methods do nothing. Raises RuntimeError if qtermwidget can't draw here, saying why as the user
    reads it."""

    def __init__(self) -> None:
        loaded = _library()
        if isinstance(loaded, str):
            raise RuntimeError(f"{LIBRARY} doesn't load: {loaded}")
        self._calls = loaded.calls
        self._links_off = loaded.links_off
        self._hot_spots = loaded.hot_spots
        self._kinds = loaded.kinds
        # `createWidget` is `new QTermWidget(startnow)`: it reads nothing of the widget it is
        # called on, and none is there yet. It gives the QTermWidgetInterface part of the new one.
        this = _whole(self._calls["create"](None, 0))
        self._this = this
        widget = _wrapped(this, QWidget)
        self.widget = widget
        self.gone = False
        """Whether Qt deleted it, and its pty, `slave_fd` too."""
        widget.destroyed.connect(self._forget)
        display = widget.focusProxy()  # as every qtermwidget since 2.3.0 sets it
        if display is None:
            shiboken6.delete(widget)
            raise RuntimeError("qtermwidget has no widget that draws the terminal")
        self.display = _wrapped(shiboken6.getCppPointer(display)[0], QWidget)
        """qtermwidget's own widget that paints, takes the keys and the mouse, and the drops."""
        bar = self.display.findChild(QScrollBar)
        if bar is None:
            shiboken6.delete(widget)
            raise RuntimeError("qtermwidget has nothing that scrolls the terminal")
        self._bar = _wrapped(shiboken6.getCppPointer(bar)[0], QScrollBar)
        """Hidden, it says which line of the history the display shows first, and scrolls it."""
        self._selected_text = loaded.selected_text
        self._free = loaded.free
        self.slave_fd: int = self._calls["slave_fd"](this)

    def set_font(self, font: QFont) -> None:
        self._call("set_font", shiboken6.getCppPointer(font)[0])

    def set_colour_scheme(self, path: Path) -> None:
        """From a Konsole `.colorscheme` file; qtermwidget keeps it by the file's name, so a
        changed scheme needs a new name."""
        self._call("set_colour_scheme", qstring(str(path)))

    def set_history_size(self, lines: int) -> None:
        self._call("set_history_size", lines)

    def turn_off_links_of_programs(self) -> None:
        """The links that programs set, OSC 8, off, as a qtermwidget needs them where it can't say
        which hot spot is one, `knows_hot_spots`: a click on one would pass for a click on the
        address that its text may not say. A qtermwidget without the switch has no such links."""
        if self._links_off is not None and not self.gone:
            self._links_off(self._this, False)

    @property
    def knows_hot_spots(self) -> bool:
        """Whether `hot_spot_at` can tell: qtermwidget 2.5.0 exports what it takes."""
        return bool(self._hot_spots)

    def hot_spot_there(self, x: int, y: int) -> bool:
        """Whether a press of the left button at this point of `display` would hand on what it
        found there to `urlActivated`: an address that the text shows, or a link that a program
        set, which `hot_spot_at` tells apart where it can (R_qtermwidget)."""
        point = _QPoint(x, y)
        return bool(self._call("hot_spot_at", ctypes.byref(point)))

    def hot_spot_at(self, x: int, y: int) -> HotSpot | None:
        """The hot spot at this point of `display`, if any, and if it is a link or an address.

        qtermwidget's `getHotSpotAt` gives a `Filter::HotSpot*`, and the hot spot's class is in
        the type info that its vtable points at, a pointer before where the object's vtable pointer
        points, as the C++ ABI of Linux, Itanium's, lays it out (R_qtermwidget). The hot spot is
        qtermwidget's, kept until it looks at the screen again: read here at once, never kept."""
        if not self._hot_spots or self.gone:
            return None
        point = _QPoint(x, y)
        spot = self._call("hot_spot_at", ctypes.byref(point))
        if not spot:
            return None
        vtable = ctypes.c_void_p.from_address(spot).value
        if vtable is None:
            return None
        kind = self._kinds.get(ctypes.c_void_p.from_address(vtable - ctypes.sizeof(_P)).value or 0)
        if kind is None:
            return None
        at = {name: self._hot_spots[name](spot) for name in _HOT_SPOTS}
        return HotSpot(kind, at["line"], at["column"], at["end_line"], at["end_column"])

    def set_size_hint(self, on: bool) -> None:
        """Whether the columns and lines show over the terminal while it is resized."""
        self._call("set_size_hint", on)

    def set_margin(self, pixels: int) -> None:
        self._call("set_margin", pixels)

    def text(self) -> str:
        """What the screen shows, and the history before it, a line each."""
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        self._call("save_history", shiboken6.getCppPointer(buffer)[0])
        return bytes(buffer.data().data()).decode("utf-8", "replace")

    @property
    def top(self) -> int:
        """The line that the display shows first, counted from the history's first."""
        return 0 if self.gone else self._bar.value()

    def scroll(self, lines: int) -> None:
        """Back by so many lines into the history, or on if below 0. Scrolled back, the display
        stays where it is while the program prints, until a key is typed (R_qtermwidget)."""
        if not self.gone:
            self._bar.setValue(self._bar.value() - lines)

    def rows(self, rectangle: bool = False) -> list[list[str]] | None:
        """What the display shows, cell by cell, see `cells`."""
        top, (_, lines) = self.top, self.screen_size()
        return self.cells(top, top + lines - 1, rectangle)

    def cells(self, first: int, last: int, rectangle: bool = False) -> list[list[str]] | None:
        """The cells of these lines, counted from the history's first. None where that can't be told
        for sure, and for lines that aren't there: as a program empties the history, `top` says for
        a moment where the display was, and qtermwidget crashes when asked for such a line.

        Where nothing is kept in the history, from the text of the screen, see `screen_rows`. With a
        history, that can't tell its lines apart; there each line is selected, read, and what was
        selected put back, all before anything is drawn (R_qtermwidget). That can put back a
        `rectangle`, if that is what is selected, but no selection of running text: then None."""
        width = _width()
        columns, lines = self.screen_size()
        history = self._call("history_lines") or 0
        if width is None or not 0 <= first <= last < history + lines:
            return None
        if not history:
            rows = screen_rows(self.text(), columns, lines, width)
            return None if rows is None else rows[first : last + 1]
        selected = self.selected() if self._text_selected() else None
        if self._text_selected() and (selected is None or not rectangle):
            return None
        try:
            return [self._line(line, columns, width) for line in range(first, last + 1)]
        finally:
            if selected is None:
                self.let_go()
            else:
                (top, left), (bottom, right) = selected
                self._call("select_from", top, left)
                self._call("select_to", bottom, right)

    def _line(self, line: int, columns: int, width: Width) -> list[str]:
        self._call("select_from", line, 0)
        self._call("select_to", line, columns - 1)
        cells: list[str] = []
        for character in self._text_selected().rstrip("\n"):
            taken = width(character)
            if taken == 0 and cells:
                cells[-1] += character
            else:
                cells += [character] + [""] * (max(taken, 1) - 1)
        return cells[:columns] + [" "] * (columns - len(cells))

    def _text_selected(self) -> str:
        """Some text wherever something is selected, be it a line feed alone."""
        if self.gone:
            return ""
        made = self._selected_text(self._this, True)
        text = ctypes.string_at(made.ptr, made.size * 2) if made.size else b""
        if made.d:
            self._free(made.d, 2, 8)
        return text.decode("utf-16-le", "replace")

    def let_go(self) -> None:
        """Nothing is selected any more; drawn so once the display is drawn again."""
        self._call("select_from", 0, -1)  # as qtermwidget's clearSelection leaves it

    def screen_size(self) -> tuple[int, int]:
        """Its screen's columns and lines, as its emulation has them; none once Qt deleted it."""
        return self._call("columns") or 0, self._call("lines") or 0

    def select_all(self) -> None:
        """All that the display shows."""
        columns, lines = self.screen_size()
        if lines:
            self._call("select_from", self.top, 0)
            self._call("select_to", self.top + lines - 1, columns)

    def selected(self) -> tuple[tuple[int, int], tuple[int, int]] | None:
        """The first cell selected and the last, (line, column) each, as `cells` counts them: of a
        rectangle, its top left corner and its bottom right one, whichever way it was dragged.
        None where no more than a cell is selected: where nothing is, both are the cursor's cell
        (R_qtermwidget)."""
        if self.gone:
            return None
        corners = []
        for name in ("selected_from", "selected_to"):
            line, column = ctypes.c_int(), ctypes.c_int()
            self._call(name, ctypes.byref(line), ctypes.byref(column))
            corners.append((line.value, column.value))
        first, last = corners
        return None if first == last else (first, last)

    def send(self, text: str) -> None:
        """Types `text` to the program as qtermwidget types a key, after the keys before it. It
        reads the text before it returns, and keeps none of it (R_qtermwidget)."""
        made = _made(text)
        self._call("send_text", _pointer(made))
        del made  # only now

    def copy(self) -> None:
        """What is selected, to the clipboard."""
        self._call("copy")

    def _call(self, name: str, *arguments: Any) -> Any:
        """Calls a method of the widget, `this` first; nothing once Qt deleted it."""
        if self.gone:
            return None
        return self._calls[name](self._this, *arguments)

    def _forget(self) -> None:
        self.gone = True
