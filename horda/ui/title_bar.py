"""The window's title bar, which holds the tabs."""

from collections.abc import Callable
from functools import cache

from gi.repository import Adw, Gdk, GObject, Gtk, Pango

TAB_HEIGHT = 34
"""As tall as a button in a header bar."""

CSS = f"""
.horda-tab {{ min-height: {TAB_HEIGHT}px; padding: 0 2px 0 8px; border-radius: 9px; }}
.horda-tab.pinned {{ padding: 0 9px; }}
.horda-tab:hover {{ background-color: alpha(currentColor, 0.07); }}
.horda-tab.shown {{ background-color: alpha(currentColor, 0.12); }}
.horda-tab > button {{ min-width: 24px; min-height: 24px; padding: 0; }}
"""
"""A tab looks like a flat button in a header bar, and the one that is shown like a pressed one."""


class TitleBar(Gtk.WindowHandle):
    """Horda's name, a tab for each page of the view, what `pack_end` adds, and the window's
    buttons. The tabs take what width their titles need, and wrap onto more rows when they don't
    fit. See D_title_bar.

    A click shows a tab's page, its close button or the middle button closes it, and dragging
    it onto another tab moves it to that one's place. The rest of the bar moves the window, as a
    title bar does.
    """

    def __init__(self, view: Adw.TabView) -> None:
        super().__init__()
        _style(self.get_display())
        self._view = view
        self._tabs: dict[Adw.TabPage, _Tab] = {}
        self._strip = Adw.WrapBox(
            child_spacing=3,
            line_spacing=3,
            hexpand=True,
            valign=Gtk.Align.CENTER,
            accessible_role=Gtk.AccessibleRole.TAB_LIST,
        )
        # The rest stays beside the first row of tabs, so that the window's buttons don't move
        # when the tabs wrap.
        self._end = Gtk.Box(spacing=6, valign=Gtk.Align.START)
        name = Gtk.Label(
            label="Horda",
            css_classes=["heading"],
            margin_start=6,
            margin_end=6,
            valign=Gtk.Align.START,
            height_request=TAB_HEIGHT,
        )
        start, end = _controls(Gtk.PackType.START), _controls(Gtk.PackType.END)
        bar = Gtk.Box(spacing=6, css_classes=["toolbar"])
        for part in (start, name, self._strip, self._end, end):
            bar.append(part)
        self.set_child(bar)
        # Held: the view keeps only a weak reference, and the list would go with its signals.
        self._pages = view.get_pages()
        self._pages.connect("items-changed", lambda *_: self._list())
        self._pages.connect("selection-changed", lambda *_: self._show())
        self._list()

    def pack_end(self, widget: Gtk.Widget) -> None:
        """Puts it after the tabs, before what is there already, as Adw.HeaderBar does."""
        self._end.prepend(widget)

    def _list(self) -> None:
        """A tab for each page, in the view's order; a tab keeps its widget when it moves."""
        pages = [self._view.get_nth_page(i) for i in range(self._view.get_n_pages())]
        for page in [page for page in self._tabs if page not in pages]:
            self._strip.remove(self._tabs.pop(page))
        before = None
        for page in pages:
            tab = self._tabs.get(page)
            if tab is None:
                tab = self._tabs[page] = _Tab(self._view, page, self._move)
                self._strip.insert_child_after(tab, before)
            else:
                self._strip.reorder_child_after(tab, before)
            before = tab
        self._show()

    def _show(self) -> None:
        shown = self._view.get_selected_page()
        for page, tab in self._tabs.items():
            tab.mark_shown(page == shown)

    def _move(self, page: Adw.TabPage, onto: Adw.TabPage) -> bool:
        """Puts the page in the place of another one, but never before a pinned one; and only a
        page of this view, should a tab of another window be dropped here."""
        if page not in self._tabs or page == onto:
            return False
        position = self._view.get_page_position(onto)
        self._view.reorder_page(page, max(position, self._view.get_n_pinned_pages()))
        return True


class _Tab(Gtk.Box):
    """A page's icon and title, and a button to close it. A pinned page has only its icon, and it
    can be neither closed nor dragged. Whether it is pinned is read once, as Horda pins only
    Projects, and at once."""

    def __init__(
        self,
        view: Adw.TabView,
        page: Adw.TabPage,
        move: Callable[[Adw.TabPage, Adw.TabPage], bool],
    ) -> None:
        super().__init__(
            spacing=6, css_classes=["horda-tab"], accessible_role=Gtk.AccessibleRole.TAB
        )
        self._view = view
        self._page = page
        icon = Gtk.Image()
        page.bind_property("icon", icon, "gicon", GObject.BindingFlags.SYNC_CREATE)
        page.bind_property(
            "icon",
            icon,
            "visible",
            GObject.BindingFlags.SYNC_CREATE,
            lambda _, gicon: gicon is not None,
        )
        self.append(icon)
        # Shown, not used as markup: a title names a folder in the VM. The page's tooltip is
        # markup, which the window escapes.
        if page.get_pinned():
            self.add_css_class("pinned")
            page.bind_property("title", self, "tooltip-text", GObject.BindingFlags.SYNC_CREATE)
        else:
            title = Gtk.Label(ellipsize=Pango.EllipsizeMode.START)
            page.bind_property("title", title, "label", GObject.BindingFlags.SYNC_CREATE)
            page.bind_property("tooltip", self, "tooltip-markup", GObject.BindingFlags.SYNC_CREATE)
            close = Gtk.Button(
                icon_name="window-close-symbolic",
                tooltip_text="Close Tab",
                focusable=False,
                valign=Gtk.Align.CENTER,
                css_classes=["flat", "circular"],
            )
            close.connect("clicked", lambda _: view.close_page(page))
            self.append(title)
            self.append(close)

        # The tab claims the press, so that the window neither moves nor maximizes; the drag is in
        # the click's group, so that the claim leaves it be. See R_gtk_drag.
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", lambda gesture, _, x, y: self._pressed(gesture, x, y))
        self.add_controller(click)
        if not page.get_pinned():
            drag = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
            drag.connect("prepare", lambda _, x, y: self._dragged(drag, x, y))
            self.add_controller(drag)
            click.group(drag)
        drop = Gtk.DropTarget.new(Adw.TabPage, Gdk.DragAction.MOVE)
        drop.connect("drop", lambda _, dragged, *__: move(dragged, page))
        self.add_controller(drop)

    def mark_shown(self, shown: bool) -> None:
        """Whether this is the tab whose page is shown."""
        if shown:
            self.add_css_class("shown")
        else:
            self.remove_css_class("shown")

    def _pressed(self, gesture: Gtk.GestureClick, x: float, y: float) -> None:
        button = gesture.get_current_button()
        on = self.pick(x, y, Gtk.PickFlags.DEFAULT)
        if button == Gdk.BUTTON_PRIMARY and on is not None and on.get_ancestor(Gtk.Button):
            return  # the close button's, which a claim here would cancel
        if button == Gdk.BUTTON_PRIMARY:
            self._view.set_selected_page(self._page)
        elif button == Gdk.BUTTON_MIDDLE and not self._page.get_pinned():
            self._view.close_page(self._page)
        else:
            return  # the window's menu, from the title bar
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def _dragged(self, drag: Gtk.DragSource, x: float, y: float) -> Gdk.ContentProvider:
        """The page, and a picture of the tab under the pointer where it was taken."""
        drag.set_icon(Gtk.WidgetPaintable(widget=self), int(x), int(y))
        return Gdk.ContentProvider.new_for_value(GObject.Value(Adw.TabPage, self._page))


def _controls(side: Gtk.PackType) -> Gtk.WindowControls:
    """The window's buttons that the desktop puts on this side, if any."""
    controls = Gtk.WindowControls(side=side, valign=Gtk.Align.START, height_request=TAB_HEIGHT)
    controls.bind_property(
        "empty",
        controls,
        "visible",
        GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.INVERT_BOOLEAN,
    )
    return controls


@cache
def _style(display: Gdk.Display) -> None:
    """Once for each display, as every window adds it."""
    css = Gtk.CssProvider()
    css.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
