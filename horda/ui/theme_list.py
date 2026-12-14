"""The list that picks the terminals' colours."""

from collections.abc import Callable

from gi.repository import Adw, Gdk, Graphene, Gtk, Vte

from horda import themes
from horda.themes import Theme


class ThemeList(Gtk.Box):
    """Every theme, each with a swatch of its colours, under a search.

    The theme that is chosen in the list is picked at once, also with the arrow keys, so the
    terminals show it; typing searches, and picks the first match. The list opens at `theme`, in
    its middle, with the focus. Enter closes the dialog it is in, and so does Escape.

    `on_pick` gets the theme.
    """

    def __init__(self, theme: Theme, on_pick: Callable[[Theme], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self._on_pick = on_pick
        self._list = Gtk.ListBox(activate_on_single_click=False, css_classes=["boxed-list"])
        self._search = Gtk.SearchEntry(placeholder_text="Search themes")
        for theme_id in themes.ids():
            shown = theme if theme_id == theme.id else themes.read(theme_id)
            self._list.append(_Row(shown))
            if shown is theme:
                self._list.select_row(self._list.get_last_child())
        self._list.set_filter_func(lambda row: _matches(row.theme, self._search.get_text()))
        self._list.connect("row-selected", lambda _, row: row and self._on_pick(row.theme))
        self._list.connect("row-activated", lambda *_: self._close())
        self._search.connect("search-changed", lambda _: self._searched())
        self._search.connect("activate", lambda _: self._close())
        self._search.connect("stop-search", lambda _: self._close())
        scrolled = Gtk.ScrolledWindow(
            child=self._list,
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            propagate_natural_height=True,
            max_content_height=300,
        )
        self.append(self._search)
        self.append(scrolled)
        # The focus stays in the list, so the arrows go on from the theme; letters go to the search.
        self._search.set_key_capture_widget(self)
        self.connect("map", lambda _: self._focus_chosen())

    def _close(self) -> None:
        dialog = self.get_ancestor(Adw.Dialog)
        if dialog is not None:
            dialog.close()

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
        clock = self.get_frame_clock()
        if chosen is None or not chosen.get_child_visible() or clock is None:
            return
        chosen.grab_focus()

        def drawn(*_: object) -> None:
            clock.disconnect(waiting)
            found, bounds = chosen.compute_bounds(self._list)
            if found:
                scrolled = self._list.get_parent().get_vadjustment()
                middle = (scrolled.get_page_size() - bounds.get_height()) / 2
                scrolled.set_value(bounds.get_y() - middle)

        waiting = clock.connect("after-paint", drawn)
        self.queue_draw()


def rgba(colour: str | None) -> Gdk.RGBA | None:
    """`#rrggbb` as GTK takes it; None stays None."""
    if colour is None:
        return None
    parsed = Gdk.RGBA()
    parsed.parse(colour)
    return parsed


def paint(terminal: Vte.Terminal, theme: Theme) -> None:
    """Paints the terminal in the theme's colours."""
    palette = [rgba(colour) for colour in theme.palette]
    terminal.set_colors(rgba(theme.foreground), rgba(theme.background), palette)
    terminal.set_color_cursor(rgba(theme.cursor))
    terminal.set_color_cursor_foreground(rgba(theme.cursor_text))
    terminal.set_color_highlight(rgba(theme.selection))
    terminal.set_color_highlight_foreground(rgba(theme.selection_text))


class _Row(Gtk.ListBoxRow):
    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self.theme = theme
        box = Gtk.Box(spacing=12, margin_top=8, margin_bottom=8, margin_start=12, margin_end=12)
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
