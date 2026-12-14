"""The button that picks the terminals' colours."""

from collections.abc import Callable
from pathlib import Path

from gi.repository import Gdk, GLib, Graphene, Gtk

from horda import state, themes
from horda.state import StateError
from horda.themes import Theme


class ThemePicker(Gtk.MenuButton):
    """The terminals' theme, picked from a list of every theme, each with a swatch of its colours.

    The theme that is chosen in the list is picked at once, also with the arrow keys, so the
    terminals show it while the list is open; typing searches, and picks the first match. Enter,
    Escape or a click elsewhere closes the list, and the focus goes back to where it was, as to a
    terminal.

    `on_pick` gets the theme. The state file keeps it, and if it can't, the list says why. A theme
    that an update took away is the default one again. Raises StateError if the file is unusable.
    """

    def __init__(self, state_path: Path, on_pick: Callable[[Theme], None]) -> None:
        super().__init__(
            icon_name="preferences-desktop-appearance-symbolic",
            tooltip_text="Terminal colours",
            focus_on_click=False,
        )
        self._path = state_path
        self._on_pick = on_pick
        saved = state.theme(state_path)
        self.theme = themes.read(saved if saved in themes.ids() else themes.DEFAULT)
        """The terminals' theme now."""
        self._list = Gtk.ListBox(activate_on_single_click=False, css_classes=["navigation-sidebar"])
        self._search = Gtk.SearchEntry(placeholder_text="Search themes")
        self._problem = Gtk.Label(wrap=True, max_width_chars=36, visible=False, xalign=0)
        self._focus_before: Gtk.Widget | None = None
        self.set_create_popup_func(lambda _: self._opening())

    def _opening(self) -> None:
        """Remembers where the focus is; and the first time, makes the list, which reads every
        theme."""
        root = self.get_root()
        self._focus_before = None if root is None else root.get_focus()
        if self.get_popover() is None:
            self._build()

    def _build(self) -> None:
        for theme_id in themes.ids():
            theme = self.theme if theme_id == self.theme.id else themes.read(theme_id)
            self._list.append(_Row(theme))
            if theme is self.theme:
                self._list.select_row(self._list.get_last_child())
        self._list.set_filter_func(lambda row: _matches(row.theme, self._search.get_text()))
        self._list.connect("row-selected", lambda _, row: self._chosen(row))
        self._list.connect("row-activated", lambda *_: self.popdown())
        self._search.connect("search-changed", lambda _: self._searched())
        self._search.connect("activate", lambda _: self.popdown())
        self._search.connect("stop-search", lambda _: self.popdown())
        scrolled = Gtk.ScrolledWindow(
            child=self._list,
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            propagate_natural_width=True,
            propagate_natural_height=True,
            max_content_height=440,
        )
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for child in (self._search, scrolled, self._problem):
            box.append(child)
        # The focus stays in the list, so the arrows go on from the theme; letters go to the search.
        self._search.set_key_capture_widget(box)
        popover = Gtk.Popover(child=box)
        popover.connect("map", lambda _: self._focus_chosen())
        popover.connect("closed", lambda _: self._closed())
        self._problem.add_css_class("error")
        self.set_popover(popover)

    def _closed(self) -> None:
        """Gives the focus back once GTK has given it to the button, after this. See R_gtk_keys."""
        before, self._focus_before = self._focus_before, None

        def back() -> bool:
            if before is not None and before.get_mapped() and before.get_root() is self.get_root():
                before.grab_focus()
            return False

        GLib.idle_add(back)

    def _searched(self) -> None:
        """Picks the first match, so the terminals show it at once."""
        self._list.invalidate_filter()
        if self._search.get_text():
            first = next((row for row in _rows(self._list) if row.get_child_visible()), None)
            if first is not None:
                self._list.select_row(first)
        self._focus_chosen()

    def _focus_chosen(self) -> None:
        """And scrolls it to the middle of the list, once the list is drawn: until then, as when
        it opens or after a search, the rows have no place yet, or the old one. See R_gtk_keys."""
        chosen = self._list.get_selected_row()
        popover = self.get_popover()
        if chosen is None or not chosen.get_child_visible() or popover is None:
            return
        chosen.grab_focus()
        clock = popover.get_frame_clock()
        if clock is None:
            return

        def drawn(*_: object) -> None:
            clock.disconnect(waiting)
            found, bounds = chosen.compute_bounds(self._list)
            if found:
                scrolled = self._list.get_parent().get_vadjustment()
                middle = (scrolled.get_page_size() - bounds.get_height()) / 2
                scrolled.set_value(bounds.get_y() - middle)

        waiting = clock.connect("after-paint", drawn)
        popover.queue_draw()

    def _chosen(self, row: "_Row | None") -> None:
        if row is not None:
            self._pick(row.theme)

    def _pick(self, theme: Theme) -> None:
        if theme == self.theme:
            return
        self.theme = theme
        self._on_pick(theme)
        try:
            state.save_theme(self._path, theme.id)
            self._problem.set_visible(False)
        except (StateError, OSError) as e:
            self._problem.set_label(f"These colours are gone once Horda ends: {e}")
            self._problem.set_visible(True)


def rgba(colour: str | None) -> Gdk.RGBA | None:
    """`#rrggbb` as GTK takes it; None stays None."""
    if colour is None:
        return None
    parsed = Gdk.RGBA()
    parsed.parse(colour)
    return parsed


class _Row(Gtk.ListBoxRow):
    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self.theme = theme
        box = Gtk.Box(spacing=10)
        box.append(_Swatch(theme))
        box.append(Gtk.Label(label=theme.name, xalign=0, hexpand=True))
        self.set_child(box)


class _Swatch(Gtk.Widget):
    """A theme at a glance: its background, a line of text in its foreground, and its red, green,
    yellow, blue, magenta and cyan, in a frame that shows on any background."""

    WIDTH, HEIGHT = 56, 20

    def __init__(self, theme: Theme) -> None:
        super().__init__(width_request=self.WIDTH, height_request=self.HEIGHT)
        self._theme = theme

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.WIDTH, self.HEIGHT
        theme = self._theme
        marks = [(theme.background, 0, 0, width, height), (theme.foreground, 5, 8, 14, 4)]
        marks += [(colour, 24 + i * 5, 5, 4, 10) for i, colour in enumerate(theme.palette[1:7])]
        frame = Gdk.RGBA(red=0.5, green=0.5, blue=0.5, alpha=0.4)
        for colour, x, y, w, h in marks:
            snapshot.append_color(rgba(colour), Graphene.Rect().init(x, y, w, h))
        for x, y, w, h in ((0, 0, width, 1), (0, height - 1, width, 1)):
            snapshot.append_color(frame, Graphene.Rect().init(x, y, w, h))
        for x in (0, width - 1):
            snapshot.append_color(frame, Graphene.Rect().init(x, 1, 1, height - 2))


def _rows(listed: Gtk.ListBox) -> list[_Row]:
    rows = []
    row = listed.get_first_child()
    while row is not None:
        rows.append(row)
        row = row.get_next_sibling()
    return rows


def _matches(theme: Theme, searched: str) -> bool:
    """Every word searched is in the name, case ignored."""
    name = theme.name.casefold()
    return all(word in name for word in searched.casefold().split())
