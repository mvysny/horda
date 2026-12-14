"""What a test sees in the window, and how it gets to a folder."""

from collections.abc import Iterator
from pathlib import Path

from horda.ui.window import Window
from tests.desktop import Desktop, wait_until

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Vte, WebKit  # isort: skip - after horda.ui, which picks the versions


def widgets(parent: Gtk.Widget) -> Iterator[Gtk.Widget]:
    """Everything visible below a widget, top to bottom."""
    child = parent.get_first_child()
    while child is not None:
        if child.get_mapped():
            yield child
            yield from widgets(child)
        child = child.get_next_sibling()


def rows(window: Window) -> dict[str, str]:
    """The VMs or the folders, whichever are shown, with what is said about each."""
    shown = (w for w in widgets(window) if isinstance(w, Adw.ActionRow))
    return {row.get_title(): row.get_subtitle() for row in shown}


def labels(window: Window) -> str:
    return "\n".join(w.get_label() for w in widgets(window) if isinstance(w, Gtk.Label))


def meters(window: Window) -> str:
    return " ".join(w.get_text() for w in widgets(window) if isinstance(w, Gtk.ProgressBar))


def searched(window: Window) -> str:
    """What is in the search."""
    return next(w.get_text() for w in widgets(window) if isinstance(w, Gtk.SearchEntry))


def row(window: Window, title: str) -> Adw.ActionRow:
    """The VM or the folder of this name."""
    return next(
        w for w in widgets(window) if isinstance(w, Adw.ActionRow) and w.get_title() == title
    )


def button(window: Window, name: str) -> Gtk.Button | Gtk.MenuButton:
    """A visible button with this label or tooltip."""
    buttons = (w for w in widgets(window) if isinstance(w, Gtk.Button | Gtk.MenuButton))
    return next(b for b in buttons if name in (b.get_label() or b.get_tooltip_text() or ""))


def tabs(window: Window) -> list[tuple[str, str | None]]:
    """The tabs of folders and terminals in their order: the title, and the colour of the dot."""
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    pages = [view.get_nth_page(i) for i in range(view.get_n_pages())]
    return [(page.get_title(), colour(page.get_icon())) for page in pages if not page.get_pinned()]


def drag_tab(
    window: Window, desktop: Desktop, title: str, onto: str | None = None, down: float = 0
) -> None:
    """Drags the tab of this title with the pointer onto the place of another one, or this far
    down, and drops it."""
    start = _tab(window, title).compute_bounds(window)[1].get_center()
    end = start if onto is None else _tab(window, onto).compute_bounds(window)[1].get_center()
    _point_at(window, desktop, start.x, start.y)
    desktop.button(True)
    desktop.move(end.x - start.x, down, 10)
    desktop.button(False)


def click(window: Window, desktop: Desktop, widget: Gtk.Widget) -> None:
    """Clicks the middle of the widget with the pointer."""
    middle = widget.compute_bounds(window)[1].get_center()
    _point_at(window, desktop, middle.x, middle.y)
    desktop.button(True)
    desktop.button(False)


def _point_at(window: Window, desktop: Desktop, x: float, y: float) -> None:
    """Moves the pointer there in the window."""
    # Where the pointer is in the window, as the test can't know where the window is on the screen.
    seen: list[tuple[float, float]] = []
    pointer = Gtk.EventControllerMotion(propagation_phase=Gtk.PropagationPhase.CAPTURE)
    pointer.connect("motion", lambda _, x, y: seen.append((x, y)))
    window.add_controller(pointer)
    desktop.point()
    window.remove_controller(pointer)
    desktop.move(x - seen[-1][0], y - seen[-1][1], 1)


def _tab(window: Window, title: str) -> Gtk.Widget:
    """The tab of this title in the tab bar."""
    bar = next(w for w in widgets(window) if isinstance(w, Adw.TabBar))
    label = next(w for w in widgets(bar) if isinstance(w, Gtk.Label) and w.get_label() == title)
    tab = label
    while GObject.type_name(tab.__gtype__) != "AdwTab":
        tab = tab.get_parent()
    return tab


def dots(window: Window) -> dict[str, str | None]:
    """The VMs by name, with the colour of each one's dot."""
    shown = (w for w in widgets(window) if isinstance(w, Adw.ActionRow))
    return {
        row.get_title(): colour(menu.get_child().get_paintable())
        for row in shown
        for menu in widgets(row)
        if isinstance(menu, Gtk.MenuButton)
    }


def colour(dot: object) -> str | None:
    """`#rrggbb` in the middle of a dot; None if there is nothing there, as in a ring."""
    if not isinstance(dot, Gdk.Texture):
        return None
    downloader = Gdk.TextureDownloader.new(dot)
    downloader.set_format(Gdk.MemoryFormat.R8G8B8A8)
    pixels, stride = downloader.download_bytes()
    middle = dot.get_height() // 2 * stride + dot.get_width() // 2 * 4
    red, green, blue, alpha = pixels.get_data()[middle : middle + 4]
    return f"#{red:02x}{green:02x}{blue:02x}" if alpha else None


def pick_colour(window: Window, desktop: Desktop, vm: str, item: str) -> None:
    """Picks an item of the VM's colour menu, with the keys."""
    wait_until(window.is_active)  # takes the keys again after a dialog
    menu = button(window, f"The colour of {vm}'s tabs")
    menu.grab_focus()
    desktop.press("Enter")

    def focused() -> str:
        focus = window.get_focus()
        return focus.get_property("text") if focus.get_ancestor(Gtk.PopoverMenu) else ""

    wait_until(focused)
    for _ in range(3):
        if focused() == item:
            desktop.press("Enter")
            wait_until(lambda: not menu.get_popover().get_visible())
            # Until the compositor has heard that the menu is gone, the next key would go there.
            window.get_display().sync()
            return
        before = focused()
        desktop.press("Down")
        wait_until(lambda before=before: focused() != before)
    raise AssertionError(f"no {item} in the menu")


def colour_dialog() -> Gtk.ColorChooserDialog:
    """The one that is open."""
    shown: list[Gtk.ColorChooserDialog] = []

    def find() -> bool:
        windows = Gtk.Window.list_toplevels()
        shown[:] = [w for w in windows if isinstance(w, Gtk.ColorChooserDialog) and w.is_active()]
        return bool(shown)

    wait_until(find)
    return shown[0]


def page(window: Window) -> str:
    """The title of the web page that is shown."""
    return next((w.get_title() for w in widgets(window) if isinstance(w, WebKit.WebView)), "")


def zoom(window: Window) -> float:
    """How far the page that is shown is zoomed, as the page itself sees it: it is narrower."""
    web = next(w for w in widgets(window) if isinstance(w, WebKit.WebView))
    width = int(_ask_pages(window, "return innerWidth")[0])
    return round(web.get_width() / width, 2) if width else 0  # 0 until the page is laid out


def terminal(window: Window) -> str:
    """What the terminal that is shown shows."""
    shown = (w for w in widgets(window) if isinstance(w, Vte.Terminal))
    return "\n".join(w.get_text_format(Vte.Format.TEXT) for w in shown)


def prompted(window: Window) -> bool:
    """Whether bash, as the stand-in for ssh starts it, waits for a command; `#` if root runs it."""
    return terminal(window).rstrip().endswith(("$", "#"))


def tab_order(window: Window) -> list[str]:
    """The titles of the tabs in their order, the one that is shown in brackets."""
    view = next(w for w in widgets(window) if isinstance(w, Adw.TabView))
    shown = view.get_selected_page()
    pages = (view.get_nth_page(i) for i in range(view.get_n_pages()))
    return [f"[{p.get_title()}]" if p == shown else p.get_title() for p in pages]


def open_folder(window: Window, desktop: Desktop, name: str) -> None:
    """Types its name and Enter at once, also before the VMs have answered."""
    desktop.type(name)
    desktop.press("Enter")


def text(window: Window) -> str:
    """Everything there is to read, in the web page and the terminal too."""
    words = "return document.title + '\\n' + (document.body?.innerText ?? '')"
    return "\n".join([labels(window), meters(window), *_ask_pages(window, words), terminal(window)])


def save_png(window: Window, path: Path) -> None:
    """A picture of the window as it is now."""
    # code-server's text is there a second or two before it can be seen.
    drawn = "for (let i = 0; i < 2; i++) await new Promise(requestAnimationFrame)"
    _ask_pages(window, drawn)
    # The window itself is also a moment late, and a new tab slides in.
    settled = []
    GLib.timeout_add(500, lambda: settled.append(True))
    wait_until(lambda: settled)
    snapshot = Gtk.Snapshot()
    paintable = Gtk.WidgetPaintable(widget=window)
    paintable.snapshot(snapshot, window.get_width(), window.get_height())
    texture = window.get_renderer().render_texture(snapshot.to_node(), None)
    assert texture.save_to_png(str(path)), f"can't write {path}"


def _ask_pages(window: Window, script: str) -> list[str]:
    """What the body of a JavaScript function returns in the page that is shown, if one is."""
    pages = [w for w in widgets(window) if isinstance(w, WebKit.WebView)]
    answers = []

    def answered(web: WebKit.WebView, result: Gio.AsyncResult) -> None:
        try:
            answers.append(web.call_async_javascript_function_finish(result).to_string())
        except GLib.Error as e:
            answers.append(f"the page doesn't answer: {e.message}")

    for web in pages:
        web.call_async_javascript_function(script, -1, None, None, None, None, answered)
    wait_until(lambda: len(answers) == len(pages), 10)
    return answers
